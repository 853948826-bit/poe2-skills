#!/usr/bin/env python3
"""Links to the doryani PoE2 1.0 skill-tree planner, and a check of what the planner will keep.

The planner (https://doryani-s-institute.github.io/poe2-skilltree-planner/) reads a build from the URL after '#':
'POE2_10_' + base64url(JSON {v, name, c, a, n, w1, w2[, w3], r, at, j, b}). Node ids are GGG's passive ids, the same ones
Path of Building uses. On opening, the planner drops every point that is not connected the way the game allows, so a tree
planned on an older tree version (PoB without the 1.0 tree) can lose most of its points there. check() repeats the
planner's own rules (its reconcileAllocation) on the 1.0 graph in skilltree_1_0_0.json and says what would be dropped.

  python3 poe2planner.py link --build <PoB code, link or file> [--name N] [--lang zh] [--out F]   (needs Path of Building)
  python3 poe2planner.py check <code or URL> [--lang zh]                                         (Python only)
Library: link(class_name, asc_name, nodes, w1, w2, ...) and from_pob(tree_state, character, ...).
"""
import argparse, base64, json, re, sys
from pathlib import Path

PLANNER_URL = "https://doryani-s-institute.github.io/poe2-skilltree-planner/"
PREFIX = "POE2_10_"
VERSION = 1  # the planner's snapshot format "v"
TREE = "1.0.0"
ORACLE, UNSEEN_PATH, MANIFOLD_MASTER = "Druid1", "5571", "50042"  # planner constants
LANG = "en"


def L(en, zh):
    return zh if LANG == "zh" else en


def load_tree(tag=TREE):
    p = Path(__file__).resolve().parent / f"skilltree_{tag.replace('.', '_')}.json"
    if not p.is_file():
        raise SystemExit(f"poe2planner: {p.name} is missing next to this script (build it with tools/gen_skilltree.py)")
    d = json.loads(p.read_text(encoding="utf-8"))
    adj = {k: set() for k in d["nodes"]}
    for a, b in d["edges"]:
        adj[str(a)].add(str(b)); adj[str(b)].add(str(a))
    d["adj"] = adj
    return d


def encode(obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode(code):
    code = str(code).strip()
    code = code.split("#", 1)[1] if "#" in code else code
    if not code.startswith(PREFIX):
        raise ValueError(L("not a planner code (it starts with POE2_10_)", "不是这个网站的构筑代码（应以 POE2_10_ 开头）"))
    b64 = code[len(PREFIX):]
    return json.loads(base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8"))


def find_class(tree, class_name, asc_name=None):
    """(class id, ascendancy id) for names as PoB gives them, e.g. ('Ranger', 'Pathfinder') -> ('ranger', 'Ranger3')."""
    cid = str(class_name or "").strip().lower()
    if cid not in tree["classes"]:
        raise ValueError(L(f"class {class_name!r} is not in the {tree['tag']} tree", f"{tree['tag']} 天赋树里没有职业 {class_name!r}"))
    if not asc_name or str(asc_name).lower() in ("none", "nil", ""):
        return cid, ""
    for name, a in tree["classes"][cid]["asc"].items():
        if name.lower() == str(asc_name).strip().lower() or a["id"].lower() == str(asc_name).strip().lower():
            return cid, a["id"]
    raise ValueError(L(f"ascendancy {asc_name!r} is not playable for {class_name} in the {tree['tag']} tree",
                       f"{tree['tag']} 天赋树里 {class_name} 没有升华 {asc_name!r}"))


def check(tree, cid, aid, n, w1=(), w2=(), w3=()):
    """What the planner keeps: the same steps as its reconcileAllocation (jewel 'remote' points are not modelled)."""
    nodes, adj, cls = tree["nodes"], tree["adj"], tree["classes"][cid]
    asc = next((a for a in cls["asc"].values() if a["id"] == aid), None)
    alloc = [str(x) for x in n]
    unsupported = sorted(x for x in alloc if x in tree.get("unsupported", {}))  # in the game tree, not in the planner
    unknown = [x for x in alloc if x not in nodes and x not in tree.get("unsupported", {})]
    asc_alloc = {x for x in alloc if x in nodes and nodes[x][1]}
    main_alloc = {x for x in alloc if x in nodes and not nodes[x][1] and nodes[x][0] not in "ca"}

    asc_ok = set()
    if asc:
        q, seen = [asc["start"]], {asc["start"]}
        while q:
            for nb in adj.get(q.pop(), ()):
                if nb in asc_alloc and nodes[nb][1] == asc["base"] and nb not in seen:
                    seen.add(nb); q.append(nb); asc_ok.add(nb)

    def unlocked(x):
        return nodes[x][3] != ORACLE or (aid == ORACLE and UNSEEN_PATH in asc_ok)

    main_ok, q = set(), [x for x in cls["entry"] if x in main_alloc and unlocked(x)]
    main_ok.update(q)
    while q:
        for nb in adj.get(q.pop(), ()):
            if nb in main_alloc and nb not in main_ok and unlocked(nb):
                main_ok.add(nb); q.append(nb)

    sets = {"w1": w1, "w2": w2}
    if aid == "Duelist1" and MANIFOLD_MASTER in asc_ok:
        sets["w3"] = w3
    ws = {}
    for mode, pts in sets.items():
        pts = {str(x) for x in pts} - main_ok - asc_ok
        valid = {x for x in pts if x in nodes and not nodes[x][1] and nodes[x][0] in "sn" and unlocked(x)}
        reached, q = set(), [x for x in cls["entry"] if x in valid]
        for x in main_ok:
            q += [nb for nb in adj[x] if nb in valid]
        reached.update(q)
        while q:
            for nb in adj.get(q.pop(), ()):
                if nb in valid and nb not in reached:
                    reached.add(nb); q.append(nb)
        ws[mode] = {"total": len(pts), "kept": len(reached), "dropped": sorted(pts - reached, key=int)}
    dropped_w3 = [str(x) for x in w3] if w3 and "w3" not in sets else []

    part = lambda total, kept: {"total": len(total), "kept": len(kept), "dropped": sorted(set(total) - set(kept), key=int)}
    out = {"tree": tree["tag"], "main": part(main_alloc, main_ok), "ascendancy": part(asc_alloc, asc_ok), **ws,
           "not_in_tree": sorted(unknown, key=lambda x: int(x) if x.isdigit() else 0),
           "not_shown": [{"id": x, "name": tree["unsupported"][x]} for x in unsupported]}
    if dropped_w3:
        out["w3"] = {"total": len(dropped_w3), "kept": 0, "dropped": dropped_w3}
    out["ok"] = not unknown and all(not v["dropped"] for k, v in out.items() if isinstance(v, dict))
    return out


def link(class_name, asc_name, nodes, w1=(), w2=(), w3=(), name="", attrs=None, tree=None):
    """Planner URL, code and check for a build. nodes = main tree + ascendancy points (weapon-set points go in w1/w2/w3)."""
    tree = tree or load_tree()
    cid, aid = find_class(tree, class_name, asc_name)
    ws = {str(x) for x in list(w1) + list(w2) + list(w3)}
    n = [str(x) for x in nodes if str(x) not in ws]
    obj = {"v": VERSION, "name": name or "", "c": cid, "a": aid, "n": n, "w1": [str(x) for x in w1], "w2": [str(x) for x in w2]}
    if w3:
        obj["w3"] = [str(x) for x in w3]
    obj.update({"r": [], "at": dict(attrs or {}), "j": [], "b": 0})
    code = encode(obj)
    url = PLANNER_URL + "#" + code
    return {"url": url, "code": code, "chars": len(url), "class": cid, "ascendancy": aid,
            "check": check(tree, cid, aid, n, w1, w2, w3), "attributes_from_pob": bool(attrs)}


def from_pob(tree_state, character, name="", tree=None):
    """link() from pob-mcp's get_tree_state and get_character."""
    return link(character.get("className"), character.get("ascendClassName"), tree_state.get("allocatedNodes") or [],
                tree_state.get("weaponSet1Nodes") or [], tree_state.get("weaponSet2Nodes") or [], tree_state.get("weaponSet3Nodes") or [], name=name, tree=tree)


def for_report(tree_state, character, name="", w1=None, w2=None):
    """What a skill report carries: the link only when every point survives on the planner; never raises (a missing graph or
    an unknown class just leaves the link out). w1/w2 override the weapon sets (e.g. clear set and boss set)."""
    try:
        ts = dict(tree_state)
        if w1 is not None:
            ts["weaponSet1Nodes"] = w1
        if w2 is not None:
            ts["weaponSet2Nodes"] = w2
        ws = {str(x) for x in (ts.get("weaponSet1Nodes") or []) + (ts.get("weaponSet2Nodes") or []) + (tree_state.get("weaponSetNodes") or [])}
        ts["allocatedNodes"] = [x for x in (tree_state.get("allocatedNodes") or []) if str(x) not in ws]
        r = from_pob(ts, character, name=name)
    except (SystemExit, ValueError, KeyError, TypeError) as e:
        return {"ok": False, "error": str(e)[:160]}
    c = r["check"]
    lost = sum(len(v["dropped"]) for v in c.values() if isinstance(v, dict)) + len(c["not_in_tree"])
    return {"ok": c["ok"], "url": r["url"] if c["ok"] else None, "chars": r["chars"], "points_lost": lost,
            "not_shown": [x["name"] for x in c["not_shown"]], "tree": c["tree"]}


def brief(r):
    c = r["check"]
    parts = [f"{L('main tree', '主树')} {c['main']['kept']}/{c['main']['total']}", f"{L('ascendancy', '升华')} {c['ascendancy']['kept']}/{c['ascendancy']['total']}"]
    parts += [f"{L('weapon set', '武器组')} {k[1]} {c[k]['kept']}/{c[k]['total']}" for k in ("w1", "w2", "w3") if k in c and c[k]["total"]]
    out = [L(f"planner link ({r['chars']:,} characters): ", f"网站链接（{r['chars']:,} 字符）：") + r["url"],
           L(f"on the {c['tree']} tree the planner keeps: ", f"在 {c['tree']} 天赋树上网站会保留：") + "; ".join(parts)]
    if c.get("not_shown"):
        out.append(L(f"{len(c['not_shown'])} special sockets are not shown (the planner has no Sinister sockets): ",
                     f"有 {len(c['not_shown'])} 个特殊珠宝槽网站不显示（它没有邪恶珠宝槽这一类）：") + ", ".join(x["name"] for x in c["not_shown"]))
    if c["ok"]:
        out.append(L("every point is connected: the link shows this tree as it is", "所有点都连得通：链接里显示的就是这棵树"))
    else:
        lost = sum(len(v["dropped"]) for v in c.values() if isinstance(v, dict)) + len(c["not_in_tree"])
        out.append(L(f"{lost} points are not connected or no longer exist on the {c['tree']} tree, and the planner drops them. "
                     "Usual cause: the build was planned on an older tree (PoB without the 1.0 tree). Do not hand this link "
                     "to the player as the plan; give the PoB code instead.",
                     f"有 {lost} 点在 {c['tree']} 天赋树上连不通或已不存在，网站会丢掉这些点。常见原因：这个 BD 是在旧版天赋树上算的"
                     "（PoB 还没有 1.0 天赋树）。不要把这个链接当成方案给玩家，改给 PoB 分享码。"))
    if not r.get("attributes_from_pob"):
        out.append(L("attribute nodes show the class's main attribute (the choice is not carried over)",
                     "属性点在网站上按职业主属性显示（力量/敏捷/智力的选择没有带过去）"))
    return "\n".join(out)


async def _pob_link(src, name):
    import poe2pob as P
    from poe2pob import load_build
    pool = P.Pool(1)
    b = pool.ws[0]
    await b.start()
    try:
        await load_build(b, P.normalize_source(src), "planner")
        return from_pob(await b.call("get_tree_state"), await b.call("get_character"), name=name)
    finally:
        await pool.close()


def main(argv=None):
    global LANG
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("link", help="planner link for a PoB build (needs Path of Building)")
    p1.add_argument("--build", required=True)
    p1.add_argument("--name", default="")
    p2 = sub.add_parser("check", help="what the planner keeps from a code or URL")
    p2.add_argument("code")
    for p in (p1, p2):
        p.add_argument("--lang", default="en", choices=["en", "zh"])
        p.add_argument("--out")
    a = ap.parse_args(argv)
    LANG = a.lang
    if a.cmd == "link":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import asyncio
        import poe2pob as P
        P.ensure_runtime(__file__)
        try:
            r = asyncio.run(_pob_link(a.build, a.name))
        except Exception as e:  # noqa: BLE001
            if type(e).__name__ != "BridgeError":
                raise
            sys.exit(f"poe2planner: PoB did not answer ({e}). If it timed out, the computer is busy: close heavy programs and run again.")
    else:
        try:
            obj = decode(a.code)
        except ValueError as e:
            sys.exit(f"poe2planner: {e}")
        tree = load_tree()
        c = check(tree, obj.get("c"), obj.get("a", ""), obj.get("n", []), obj.get("w1", []), obj.get("w2", []), obj.get("w3", []))
        url = PLANNER_URL + "#" + encode(obj)
        r = {"url": url, "code": encode(obj), "chars": len(url), "class": obj.get("c"), "ascendancy": obj.get("a"),
             "check": c, "attributes_from_pob": bool(obj.get("at"))}
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(brief(r))


if __name__ == "__main__":
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
