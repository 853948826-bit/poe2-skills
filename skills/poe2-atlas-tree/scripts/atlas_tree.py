#!/usr/bin/env python3
"""PoE2 Atlas passive tree planning with the player (poe2db Atlas tree data; no PoB needed).

plan --points N [--mechanics breach delirium ...] [--avoid ritual ...] [--style speed|bossing|sustain]
     [--allocated "Node name" ...] [--stages 20 40 60] [--reference ref.txt]
    -> nodes to take in order (each with the points it costs), staged for future points, harder-monster nodes flagged for the
       map-mods skill, and a comparison with a reference tree when one is given.
show [--mechanic breach]   nodes per mechanic / category, with their text
Value of a node = type weight (keystone 3, notable 2, small 1) x relevance (liked mechanic 1, general reward weighted by
style, other mechanics 0.1, avoided 0). Route: repeatedly take the target with the best value per point of path from the
allocated tree (the whole path is taken). Greedy, not a proven optimum. Start nodes (Atlas...Start) are counted as free.
"""
import argparse, collections, json, re, sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data/atlas_tree.json"
LANG = "en"
MECHANICS = {
    "breach": r"breach|hive|wombgift|hiveblood|ailith|genesis tree|vruun|womb",
    "delirium": r"delirium|simulacrum|grand mirror|liquid emotion|fog|fracturing mirror|potent emotion|megalomaniac",
    "ritual": r"ritual|tribute|rite of the nameless|favour|audience with the king|wildwood",
    "expedition": r"expedition|logbook|runic|verisium|farrow|remnant",
    "abyss": r"abyss|depths|\bpits?\b|lichborn|desecrated",
    "temple": r"temple|destabili|room|vaal beacon|atziri|architect|medallion|restricted room",
    "essence": r"essence",
    "strongbox": r"strongbox",
    "shrine": r"shrine",
    "rogue_exile": r"rogue exile",
    "azmeri": r"azmeri|possess|spirit-influenced|sacred spirit",
    "summoning_circle": r"summoning circle|citadel boss",
    "biome": r"\b(forest|desert|swamp|mountain|water|grass|city|cities|ocean|island) (areas|biome|maps?)\b|biome",
    "tablets": r"tablet|precursor",
}
GENERAL = {"pack_size": r"pack size|monster packs|additional packs", "rarity": r"rarity of items|item rarity",
           "magic_rare": r"magic monsters|rare monsters|additional rare monster|magic pack", "waystones": r"waystones?",
           "bosses": r"map boss|unique monsters", "special_loot": r"exceptional items|lineage support|fracturing orb|sacrificial regalia|certain content type"}
STYLE = {"speed": {"pack_size": 1.0, "magic_rare": 0.7, "rarity": 0.6, "waystones": 0.5, "bosses": 0.2, "special_loot": 0.4},
         "bossing": {"bosses": 1.0, "rarity": 0.8, "magic_rare": 0.5, "pack_size": 0.3, "waystones": 0.4, "special_loot": 0.8},
         "sustain": {"waystones": 1.0, "pack_size": 0.5, "rarity": 0.4, "magic_rare": 0.4, "bosses": 0.5, "special_loot": 0.3}}
HARDER = (r"additional (?:map )?boss|chance of monster modifiers|maximum monster modifiers|effectiveness|at least \d+ monster modifiers|additional rare monster"
          r"|additional (?:\w+ )?modifiers?|extra \w+ modifiers?|empowered|manifest delirium demons|toughness of monsters")
TYPE_W = {"K": 3.0, "N": 2.0, "s": 1.0, "S": 0.0}


def L(en, zh):
    return zh if LANG == "zh" else en


def load():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    nodes = {}
    for nid, name, typ, text, conns in d["nodes"]:
        blob = f"{name} {text}".lower()
        mech = [m for m, rx in MECHANICS.items() if re.search(rx, blob)]
        gen = [g for g, rx in GENERAL.items() if re.search(rx, blob)]
        nodes[nid] = {"id": nid, "name": name, "type": typ, "text": text, "mech": mech, "gen": gen,
                      "harder": bool(re.search(HARDER, blob) and re.search(r"monster|boss|demon", blob)),  # items/strongboxes do not count
                      "start": typ == "S" or bool(re.fullmatch(r"Atlas\w*Start_?", name))}
    adj = collections.defaultdict(set)
    for nid, _, _, _, conns in d["nodes"]:
        for c in conns:
            if c in nodes:
                adj[nid].add(c); adj[c].add(nid)
    return d, nodes, adj


def value(n, a):
    if n["start"] or n["type"] == "S":
        return 0.0
    if set(n["mech"]) & set(a.avoid or []):
        return 0.0
    rel = 0.0
    if set(n["mech"]) & set(a.mechanics or []):
        rel = 1.0
    elif not n["mech"] or n["mech"] == ["biome"]:
        rel = max([STYLE[a.style].get(g, 0) for g in n["gen"]] or [0.05])
        if n["mech"] == ["biome"]:
            rel *= 0.5  # only in some areas
    else:
        rel = 0.1  # another mechanic the player did not ask for
    return TYPE_W[n["type"]] * rel


def path_from(alloc, target, nodes, adj):
    """Shortest path (fewest paid nodes) from the allocated tree to target; start nodes are free."""
    if target in alloc:
        return []
    prev, seen = {}, set(alloc)
    dq = collections.deque(sorted(alloc))  # sorted: the same input always gives the same route (set order depends on the hash seed)
    while dq:
        u = dq.popleft()
        for v in sorted(adj[u]):
            if v in seen:
                continue
            seen.add(v); prev[v] = u
            if v == target:
                out = [v]
                while prev.get(out[-1]) not in alloc and prev.get(out[-1]) is not None:
                    out.append(prev[out[-1]])
                return list(reversed(out))
            dq.append(v)
    return None


def cost(path, nodes):
    return sum(0 if nodes[p]["start"] else 1 for p in path)


def plan(a, nodes, adj):
    by_name = collections.defaultdict(list)
    for n in nodes.values():
        by_name[n["name"].lower()].append(n["id"])
    alloc, unknown = {"root"}, []
    for nm in a.allocated or []:
        ids = by_name.get(nm.lower()) or ([nm] if nm in nodes else [])
        if not ids:
            unknown.append(nm); continue
        alloc |= set(ids[:1])
    targets = sorted(alloc - {"root"})
    alloc = {"root"}
    for nid in targets:
        path = path_from(alloc, nid, nodes, adj)
        if path is None:
            return {"error": L("Unreachable node", "无法连通节点") + " " + nid}
        alloc.update(path)
    used0 = cost(alloc - {"root"}, nodes)
    if used0 > a.points:
        return {"error": L("Insufficient points for this path", "当前连接路径点数不足"), "required": used0, "points": a.points}
    horizon = max([a.points] + list(a.stages or []))
    initial = alloc.copy()
    budget = horizon - used0
    order = []
    vals = {nid: value(n, a) for nid, n in nodes.items()}
    while budget > 0:
        best = None
        for nid, v in vals.items():
            if v <= 0 or nid in alloc:
                continue
            p = path_from(alloc, nid, nodes, adj)
            if not p:
                continue
            c = cost(p, nodes)
            if c == 0 or c > budget:
                continue
            gain = sum(vals[x] for x in p if x not in alloc)
            ratio = gain / c
            if best is None or ratio > best[0]:
                best = (ratio, nid, p, c)
        if not best:
            break
        _, nid, p, c = best
        for x in p:
            if x not in alloc:
                alloc.add(x)
                order.append(x)
        budget -= c
    spent = 0
    steps = []
    for x in order:
        spent += 0 if nodes[x]["start"] else 1
        n = nodes[x]
        steps.append({"points": used0 + spent, "id": x, "name": n["name"], "type": n["type"], "mechanics": n["mech"], "general": n["gen"],
                      "value": round(vals[x], 2), "harder": n["harder"], "text": n["text"]})
    stages = []
    for s in sorted(set(a.stages or [])):
        if s < used0 or s > used0 + spent:
            continue
        stages.append({"at_points": s, "future": s > a.points, "ids": [st["id"] for st in steps if st["points"] <= s], "take": [st["name"] for st in steps if st["points"] <= s and st["type"] in ("N", "K")]})
    steps = [step for step in steps if step["points"] <= a.points]
    alloc = initial | {step["id"] for step in steps}
    spent = cost(alloc - {"root"}, nodes) - used0
    report = {"points": a.points, "already_used": used0, "unknown_allocated": unknown, "mechanics": a.mechanics or [], "avoid": a.avoid or [],
              "style": a.style, "steps": steps, "points_used": used0 + spent, "stages": stages,
              "harder_nodes": [s["name"] for s in steps if s["harder"]],
              "total_value": round(sum(s["value"] for s in steps), 2),
              "allocated": sorted(alloc - {"root"})}
    if a.reference:
        ref = [l.strip() for l in Path(a.reference).read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
        ref_ids = {by_name[r.lower()][0] if by_name.get(r.lower()) else r for r in ref}
        known = {r for r in ref_ids if r in nodes}
        report["reference"] = {"nodes": len(known), "unknown": sorted(ref_ids - known), "overlap": sorted(nodes[x]["name"] for x in known & alloc),
                               "in_reference_not_plan": sorted(nodes[x]["name"] for x in known - alloc if nodes[x]["type"] in ("N", "K")),
                               "in_plan_not_reference": sorted(nodes[x]["name"] for x in (alloc - known - {"root"}) if nodes[x]["type"] in ("N", "K"))}
    seen, queue = {"root"}, ["root"]
    for u in queue:
        for v in sorted((adj[u] & alloc) - seen):
            seen.add(v)
            queue.append(v)
    if seen != alloc or cost(alloc - {"root"}, nodes) > a.points:
        return {"error": L("Invalid path or budget", "路线断开或超预算")}
    version = json.loads(DATA.read_text(encoding="utf-8"))["game_version"]
    report["note"] = f"Atlas {version} (poe2db) " + L("Start nodes are free. Check separate point pools.",
                                                     "起始节点免费，请核对各机制独立点数池。")
    return report


def brief(r):
    out = [f"{L('points', '点数')} {r['points_used']}/{r['points']} ({L('already used', '已用')} {r['already_used']}) | {L('mechanics', '机制')} {r['mechanics']} | "
           f"{L('avoid', '避开')} {r['avoid']} | {L('style', '风格')} {r['style']}"]
    if r["unknown_allocated"]:
        out.append(L("unknown node names: ", "无法识别的节点名: ") + ", ".join(r["unknown_allocated"]))
    for s in r["steps"]:
        if s["type"] != "S" and not s["name"].endswith(("Start","Start_")):
            tag = "/".join(s["mechanics"] or s["general"]) or "-"
            out.append(f"  @{s['points']:>3} {'[K]' if s['type'] == 'K' else '[N]'} {s['name']} ({tag}){' !' if s['harder'] else ''}: {s['text'][:90]}")
    for st in r["stages"]:
        marker = L("future ", "后续 ") if st["future"] else ""
        out.append(f"{marker}{L('by', '到')} {st['at_points']} {L('points', '点')}: {', '.join(st['take'][-6:])}")
    if r["harder_nodes"]:
        out.append(L("! harder monsters (check with poe2-map-mods): ", "! 会让怪物更强的节点（用 poe2-map-mods 评估能否扛住）: ") + ", ".join(r["harder_nodes"]))
    if "reference" in r:
        f = r["reference"]
        out.append(f"{L('reference', '参考树')}: {L('overlap', '重合')} {len(f['overlap'])} | {L('in reference only', '仅参考树有')}: {', '.join(f['in_reference_not_plan'][:8])}")
    out.append(r["note"])
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["plan", "show"])
    p.add_argument("--points", type=int, default=0); p.add_argument("--mechanics", nargs="*", choices=list(MECHANICS))
    p.add_argument("--avoid", nargs="*", choices=list(MECHANICS)); p.add_argument("--style", default="speed", choices=list(STYLE))
    p.add_argument("--allocated", nargs="*"); p.add_argument("--stages", nargs="*", type=int); p.add_argument("--reference")
    p.add_argument("--mechanic", choices=list(MECHANICS) + list(GENERAL))
    p.add_argument("--lang", default="en", choices=["en", "zh"]); p.add_argument("--brief", action="store_true"); p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    d, nodes, adj = load()
    if a.cmd == "show":
        sel = [n for n in nodes.values() if n["type"] in ("N", "K") and (not a.mechanic or a.mechanic in n["mech"] + n["gen"])]
        r = {"total_points": d["points"]["totalPoints"], "nodes": [{k: n[k] for k in ("id", "name", "type", "mech", "gen", "harder", "text")} for n in sel]}
        text = "\n".join(f"[{n['type']}] {n['name']} ({'/'.join(n['mech'] + n['gen'])}): {n['text'][:100]}" for n in r["nodes"])
    else:
        if a.points <= 0:
            sys.exit(L("give --points: Atlas points the player has (ask them)", "请用 --points 给出玩家已有的异界天赋点数（问玩家）"))
        r = plan(a, nodes, adj)
        if "error" in r:
            sys.exit(json.dumps(r, ensure_ascii=False))
        text = brief(r)
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1))
    print(text if a.brief or a.cmd == "show" else json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
