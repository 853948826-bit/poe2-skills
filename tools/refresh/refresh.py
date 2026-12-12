#!/usr/bin/env python3
"""Refresh the skills' game data after a game update, step by step: every step checks its result and nothing in the
skills changes before a person has read the report and confirmed.

  python3 tools/refresh/refresh.py status                  what the sources have now vs what the skills hold, plus manual items
  python3 tools/refresh/refresh.py fetch repoe [--yes]     list RePoE's PoE2 files (size, date); download only with --yes
  python3 tools/refresh/refresh.py fetch neversink [--yes] same for NeverSink's seven PoE2 filters
  python3 tools/refresh/refresh.py build --game-version V  convert the newest downloads into tools/refresh/staging/
  python3 tools/refresh/refresh.py check                   validate staging, diff it against the skills -> staging/REPORT.md
  python3 tools/refresh/refresh.py apply --yes             back up, then copy staging into the skills (after reading REPORT.md)
  python3 tools/refresh/refresh.py verify                  run every acceptance test -> staging/VERIFY.md
  python3 tools/refresh/refresh.py rollback --yes          put back the files saved by the last apply
Then tools/sync_skills.sh and tools/package.py. Sources: RePoE (repoe-fork.github.io/poe2, data exported from the game
files by the RePoE project; no license stated, so derived files are for own use until that is cleared), NeverSink's
filter (MIT), Path of Building (MIT, updated with git), poe2db for Chinese text and the resistance penalty table.
"""
import argparse, collections, datetime, email.utils, hashlib, importlib.util, json, os, re, shutil, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tools/refresh"
CACHE, STAGE, MANUAL = HERE / "cache", HERE / "staging", HERE / "manual"
MANIFEST = HERE / "manifest.json"
UA = {"User-Agent": "poe2-skills-refresh (https://github.com/; data refresh for local skills)"}
POB = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser()
TARGETS = {  # staged file -> skill file
    "waystone_mods.json": ROOT / "skills/poe2-map-mods/data/waystone_mods.json",
    "atlas_tree.json": ROOT / "skills/poe2-atlas-tree/data/atlas_tree.json",
    "poe2_filter_names.json": ROOT / "skills/poe2-loot-filter/scripts/poe2_filter_names.json",
}
REPOE = "https://repoe-fork.github.io/poe2/"
REPOE_FILES = ["mods.min.json", "passive_skill_trees/Atlas.min.json", "world_areas.min.json",
               "stat_translations/map_stat_descriptions.min.json", "stat_translations/endgame_map_stat_descriptions.min.json",
               "stat_translations/atlas_stat_descriptions.min.json"]
NEVERSINK = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main/"
NS_FILES = [f"NeverSink's filter 2 - {s}.filter" for s in
            ("0-SOFT", "1-REGULAR", "2-SEMI-STRICT", "3-STRICT", "4-VERY-STRICT", "5-UBER-STRICT", "6-UBER-PLUS-STRICT")]
MANUAL_ITEMS = [  # data no export provides: a person checks these after each game update
    ("Currency Exchange gold cost per unit", "skills/poe2-hideout-flip/scripts/flip.py GOLD", "poe2wiki 'Currency exchange market', or in game"),
    ("Crafting rules (mods per side, what each orb does)", "skills/poe2-hideout-flip/scripts/flip.py OPS/LIMIT", "patch notes, poe2wiki"),
    ("Resistance penalty by area level", "tools/refresh/manual/resist_penalty.json (copied to map-mods and campaign)", "poe2db Waystones 'Level Resist Penalty' tab"),
    ("Chinese text of new or changed waystone mods", "tools/refresh/manual/waystone_zh.json", "poe2db.tw/cn/Waystones, or the player's client (Ctrl+C)"),
    ("Total Atlas points", "tools/refresh/manual/atlas_points.json", "poe2db Atlas tree page, or in game"),
    ("Graphics settings keys and values", "skills/poe2-graphics/scripts/graphics.py KNOWN", "a real settings file from the new version"),
    ("Experience rules for map mods PoB cannot model", "skills/poe2-map-mods/scripts/map_mods.py EXPERIENCE", "check reports 'unrated families'"),
]


# ---------------------------------------------------------------- helpers
def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def http_head(url):
    req = urllib.request.Request(url, headers=UA, method="HEAD")
    with urllib.request.urlopen(req, timeout=30) as r:
        lm = r.headers.get("Last-Modified")
        return int(r.headers.get("Content-Length") or 0), (email.utils.parsedate_to_datetime(lm).date().isoformat() if lm else "?")


def http_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode())


def newest(prefix):
    dirs = sorted(d for d in CACHE.glob(prefix + "-*") if d.is_dir() and (d / "CACHE.json").exists())
    return dirs[-1] if dirs else None


def load_module(path, name):
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def write_manifest():
    out = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}  # keep entries other tools registered
    for name, p in TARGETS.items():
        d = json.loads(p.read_text(encoding="utf-8"))
        out[str(p.relative_to(ROOT))] = {"sha256": sha(p), "source": d.get("source"), "read": d.get("read"),
                                          "game_version": d.get("game_version", "0.5.x"),
                                          "counts": {k: len(d[k]) for k in ("mods", "desecrated", "nodes", "bases") if isinstance(d.get(k), list)}}
    MANIFEST.write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return out


def ensure_manual():
    """Manual inputs start from what the skills hold now, so a refresh never loses a hand-checked value."""
    MANUAL.mkdir(parents=True, exist_ok=True)
    way = json.loads(TARGETS["waystone_mods.json"].read_text(encoding="utf-8"))
    f = MANUAL / "resist_penalty.json"
    if not f.exists():
        f.write_text(json.dumps({"source": "poe2db Waystones 'Level Resist Penalty' (game 0.5)", "by_area_level": way["resist_penalty_by_area_level"]}, indent=1))
    f = MANUAL / "waystone_zh.json"
    if not f.exists():
        f.write_text(json.dumps({"source": way.get("zh_source"), "lines": zh_templates(way)}, ensure_ascii=False, indent=1))
    f = MANUAL / "atlas_points.json"
    if not f.exists():
        f.write_text(json.dumps({"source": "poe2db Atlas tree (game 0.5)", **json.loads(TARGETS["atlas_tree.json"].read_text())["points"]}, indent=1))


# ---------------------------------------------------------------- text
NUMTOK = re.compile(r"\(-?\d+—-?\d+\)|-?\d+(?:\.\d+)?")


def template(line):
    return NUMTOK.sub("#", line)


def zh_templates(way):
    """English line template -> Chinese line template, from the current table (numbers in the same order)."""
    out = {}
    for en_lines, zh_lines in zip((m[1] for m in way["mods"]), way["mods_zh"]):
        for en, zh in zip([l for l in en_lines if "[" not in l], zh_lines):
            if len(NUMTOK.findall(en)) == len(NUMTOK.findall(zh)):
                out.setdefault(template(en), template(zh))
    return out


def fill(tpl, line):
    nums = iter(NUMTOK.findall(line))
    return re.sub("#", lambda _: next(nums), tpl)


def repoe_text(t):
    def rng(mo):
        a, b = int(mo.group(2)), int(mo.group(3))
        if mo.group(1):
            a, b = -a, -b
        lo, hi = sorted((a, b)); return f"({lo}—{hi})"
    t = re.sub(r"\[([^\]|]*)\|([^\]]*)\]", r"\2", t); t = re.sub(r"\[([^\]]*)\]", r"\1", t)
    t = re.sub(r"(-?)\((-?\d+)-(-?\d+)\)", rng, t)
    return [l.strip() for l in t.split("\n") if l.strip()]


# ---------------------------------------------------------------- status
def cmd_status(a):
    ensure_manual()
    man = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else write_manifest()
    print("Skills hold:")
    for f, v in man.items():
        ok = "ok" if (ROOT / f).exists() and sha(ROOT / f) == v["sha256"] else "CHANGED since manifest"
        print(f"  {f}: game {v['game_version']}, read {v['read']} ({ok})")
    print("Sources now:")
    for label, fn in (("RePoE mods.min.json", lambda: "updated %s, %.1f MB" % (http_head(REPOE + "mods.min.json")[1], http_head(REPOE + "mods.min.json")[0] / 1e6)),
                      ("GGG PoE2 passive tree export", lambda: "latest release " + http_json("https://api.github.com/repos/grindinggear/poe2-skilltree-export/releases/latest")["tag_name"]),
                      ("NeverSink PoE2 filter", lambda: "last commit " + http_json("https://api.github.com/repos/NeverSinkDev/NeverSink-Filter-for-PoE2/commits?per_page=1")[0]["commit"]["committer"]["date"][:10]),
                      ("Path of Building (local)", lambda: subprocess.run(["git", "-C", str(POB), "log", "-1", "--format=%cs %h"], capture_output=True, text=True).stdout.strip()),
                      ("Path of Building (remote dev)", lambda: subprocess.run(["git", "-C", str(POB), "ls-remote", "origin", "dev"], capture_output=True, text=True, timeout=60).stdout[:7] or "?")):
        try:
            print(f"  {label}: {fn()}")
        except Exception as e:  # noqa: BLE001 (network or git missing: report and go on)
            print(f"  {label}: unavailable ({str(e)[:60]})")
    print("Downloaded:", ", ".join(d.name for d in sorted(CACHE.glob("*-*")) if (d / "CACHE.json").exists()) or "none")
    print("Manual items (no export has them; a person checks each after an update):")
    for what, where, how in MANUAL_ITEMS:
        print(f"  - {what}: {where}  <- {how}")
    print("Path of Building updates with: git -C", POB, "pull   (then re-run every acceptance test)")


# ---------------------------------------------------------------- fetch
def cmd_fetch(a):
    base, files, prefix = (REPOE, REPOE_FILES, "repoe") if a.source == "repoe" else (NEVERSINK, NS_FILES, "neversink")
    rows = []
    for f in files:
        url = base + urllib.parse.quote(f)
        size, date = http_head(url)
        rows.append((f, url, size, date))
        print(f"  {f:60s} {size / 1e6:6.2f} MB  {date}")
    print(f"  total {sum(r[2] for r in rows) / 1e6:.1f} MB from {base}")
    if not a.yes:
        print("Nothing downloaded. Re-run with --yes to download these files.")
        return
    stamp = max(r[3] for r in rows).replace("-", "")
    out = CACHE / f"{prefix}-{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    meta = {"source": base, "files": {}}
    for f, url, size, date in rows:
        dst = out / f; dst.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
            dst.write_bytes(r.read())
        if f.endswith(".json"):
            json.loads(dst.read_text(encoding="utf-8"))  # must parse; data only, never executed
        meta["files"][f] = {"bytes": dst.stat().st_size, "sha256": sha(dst), "last_modified": date}
    (out / "CACHE.json").write_text(json.dumps(meta, indent=1))
    print("saved to", out)


# ---------------------------------------------------------------- build
def build_waystones(rp, version):
    cur = json.loads(TARGETS["waystone_mods.json"].read_text(encoding="utf-8"))
    mods = json.loads((rp / "mods.min.json").read_text(encoding="utf-8"))
    zh = json.loads((MANUAL / "waystone_zh.json").read_text(encoding="utf-8"))["lines"]
    rows = []
    for k, v in mods.items():
        lines = repoe_text(v.get("text", ""))
        tags = [w["tag"] for w in v.get("spawn_weights", []) if w["weight"] > 0]
        if v.get("domain") == "area" and v.get("generation_type") in ("prefix", "suffix") and tags and any("Waystones found in Area" in l for l in lines):
            rows.append((v["generation_type"].capitalize(), lines, k, tags))
    rows.sort(key=lambda r: (r[0], r[2]))
    seen, out_mods, out_zh, meta, missing = set(), [], [], [], []
    for typ, lines, k, tags in rows:
        key = (typ, tuple(sorted(lines)))
        if key in seen:  # same text on two tiers (e.g. tier 3 and 4): one row is enough for the skill
            meta[-1]["ids"].append(k) if meta and meta[-1]["key"] == key else None
            continue
        seen.add(key)
        z = [fill(zh[template(l)], l) if template(l) in zh else None for l in lines]
        missing += [l for l, t in zip(lines, z) if t is None]
        out_mods.append([typ, lines]); out_zh.append(z); meta.append({"key": key, "ids": [k], "tags": tags})
    pen = json.loads((MANUAL / "resist_penalty.json").read_text())
    return {"source": f"RePoE PoE2 export {REPOE}mods.min.json ({json.loads((rp / 'CACHE.json').read_text())['files']['mods.min.json']['last_modified']})",
            "read": datetime.date.today().isoformat(), "game_version": version,
            "mods": out_mods, "desecrated": cur["desecrated"], "desecrated_note": "carried over from the previous table: re-check",
            "resist_penalty_by_area_level": pen["by_area_level"], "resist_penalty_source": pen["source"],
            "mods_zh": out_zh, "zh_source": "tools/refresh/manual/waystone_zh.json (templates from " + str(cur.get("zh_source"))[:60] + ")",
            "mods_meta": [{"ids": m["ids"], "tags": m["tags"]} for m in meta]}, sorted(set(missing))


def build_atlas(rp, version):
    a = json.loads((rp / "passive_skill_trees/Atlas.min.json").read_text(encoding="utf-8"))
    groups = a["groups"].values() if isinstance(a["groups"], dict) else a["groups"]
    adj = collections.defaultdict(set)
    for g in groups:
        for gp in g["passives"]:
            for c in gp.get("connections", []):
                t = str(c.get("id", c.get("hash")) if isinstance(c, dict) else c)
                adj[str(gp["hash"])].add(t); adj[t].add(str(gp["hash"]))
    def clean(t):
        t = re.sub(r"\[([^\]|]*)\|([^\]]*)\]", r"\2", t); return re.sub(r"\[([^\]]*)\]", r"\1", t).replace("\n", " ")
    nodes, keep = [], set()
    for v in a["passives"].values():
        root = bool(v.get("is_atlas_root"))
        name = v.get("id") if root else v.get("name", "")
        if not name:  # unnamed placeholder nodes (AtlasGenericMastery...) are not on the tree players see
            continue
        typ = "K" if v.get("is_keystone") else "N" if v.get("is_notable") else "s"
        keep.add(str(v["hash"]))
        nodes.append([str(v["hash"]), name, typ, " | ".join(clean(s) for s in v.get("stat_text", [])), []])
    for n in nodes:
        n[4] = sorted(c for c in adj.get(n[0], ()) if c in keep)
    nodes.append(["root", "", "S", "", sorted(str(r) for r in a.get("roots", []))])
    pts = json.loads((MANUAL / "atlas_points.json").read_text())
    return {"source": f"RePoE PoE2 export {REPOE}passive_skill_trees/Atlas.min.json", "read": datetime.date.today().isoformat(),
            "game_version": version, "points": {"totalPoints": pts["totalPoints"], "ascendancyPoints": pts.get("ascendancyPoints", 0)},
            "points_source": pts["source"], "nodes": nodes}


def build_atlas_poe2db(path, version):
    """The Atlas tree from poe2db's planner data (data/atlas-skill-tree/<ver>/data_us.json), used while RePoE has no export
    for a new version. Same rules as the 0.5 table: named nodes, masteries left out, connections both ways, root = start."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    def clean(t):
        t = re.sub(r"\[([^\]|]*)\|([^\]]*)\]", r"\2", t); return re.sub(r"\[([^\]]*)\]", r"\1", t).replace("\n", " ")
    keep, nodes, adj = set(), [], collections.defaultdict(set)
    for k, v in d["nodes"].items():
        for t in [*(v.get("out") or []), *(v.get("in") or []), *(c["id"] for c in v.get("connections") or [])]:
            adj[str(k)].add(str(t)); adj[str(t)].add(str(k))
        if k == "root" or not v.get("name") or v.get("isMastery"):
            continue
        keep.add(str(k))
        nodes.append([str(k), v["name"], "K" if v.get("isKeystone") else "N" if v.get("isNotable") else "s",
                      " | ".join(clean(x) for x in v.get("stats") or []), []])
    for n in nodes:
        n[4] = sorted(c for c in adj.get(n[0], ()) if c in keep)
    r = d["nodes"].get("root") or {}
    nodes.append(["root", "", "S", "", sorted({str(x) for x in (r.get("out") or []) + (r.get("in") or [])})])
    pts = d.get("points") or json.loads((MANUAL / "atlas_points.json").read_text())
    return {"source": f"poe2db.tw Atlas tree planner data ({Path(path).name}, game {version})", "read": datetime.date.today().isoformat(),
            "game_version": version, "points": {"totalPoints": pts["totalPoints"], "ascendancyPoints": pts.get("ascendancyPoints", 0)},
            "points_source": "poe2db Atlas tree data (points)" if d.get("points") else "manual atlas_points.json", "nodes": nodes}


def cmd_build(a):
    ensure_manual()
    want = set(a.only or ("waystones", "atlas", "filter"))  # a source with no new data is left out, not relabelled
    rp = newest("repoe")
    if not rp and ("waystones" in want or ("atlas" in want and not a.atlas_poe2db)):
        sys.exit("No RePoE download yet: run 'fetch repoe --yes' first.")
    STAGE.mkdir(parents=True, exist_ok=True)
    for f in STAGE.iterdir():
        f.unlink() if f.is_file() else shutil.rmtree(f)
    way, missing = ({"mods": []}, [])
    if "waystones" in want:
        way, missing = build_waystones(rp, a.game_version)
        (STAGE / "waystone_mods.json").write_text(json.dumps(way, ensure_ascii=False, indent=0), encoding="utf-8")
    if "atlas" in want:
        atlas = build_atlas_poe2db(a.atlas_poe2db, a.game_version) if a.atlas_poe2db else build_atlas(rp, a.game_version)
        (STAGE / "atlas_tree.json").write_text(json.dumps(atlas, ensure_ascii=False), encoding="utf-8")
    ns = newest("neversink") if "filter" in want else None
    if ns:
        subprocess.run([sys.executable, str(ROOT / "tools/gen_filter_names.py"), "--neversink-dir", str(ns), "--out", str(STAGE / "poe2_filter_names.json")], check=True)
        fn = STAGE / "poe2_filter_names.json"; d = json.loads(fn.read_text(encoding="utf-8"))
        d.update(game_version=a.game_version, read=datetime.date.today().isoformat())  # the manifest reads these
        fn.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    (STAGE / "BUILD.json").write_text(json.dumps({"from": ([str(rp.name)] if rp and ("waystones" in want or ("atlas" in want and not a.atlas_poe2db)) else []) + ([str(a.atlas_poe2db)] if a.atlas_poe2db and "atlas" in want else []) + ([ns.name] if ns else []),
                                                   "only": sorted(want), "game_version": a.game_version,
                                                   "built": datetime.datetime.now().isoformat(timespec="seconds"), "zh_missing": missing}, ensure_ascii=False, indent=1))
    print(f"staged in {STAGE}: waystone mods {len(way['mods'])}, zh missing for {len(missing)} lines" + ("" if ns else "; filter names not rebuilt (no NeverSink download)"))


# ---------------------------------------------------------------- check
def check_waystones(new, cur, rep, block):
    mm = load_module(ROOT / "skills/poe2-map-mods/scripts/map_mods.py", "map_mods_refresh")
    tmp = STAGE / ".way_check.json"; tmp.write_text(json.dumps(new, ensure_ascii=False))
    mm.DATA = tmp
    table, _ = mm.load_table()
    fam = collections.defaultdict(list)
    for m in table:
        fam[m["group"]].append(m)
    rep.append(f"## Waystone mods\n\n{len(new['mods'])} mods in {len(fam)} families (previous: {len(cur['mods'])} mods).\n")
    old_t = {(t, tuple(sorted(template(l) for l in ls if '[' not in l))) for t, ls in cur["mods"]}
    new_t = {(t, tuple(sorted(template(l) for l in ls))) for t, ls in new["mods"]}
    rep.append(f"- families or reward lines added: {len(new_t - old_t)}, gone: {len(old_t - new_t)}")
    rep += [f"  - added: {t} {' / '.join(ls)}" for t, ls in sorted(new_t - old_t)]
    rep += [f"  - gone: {t} {' / '.join(ls)}" for t, ls in sorted(old_t - new_t)]
    miss = [l for m in new["mods"] for l, z in zip(m[1], new["mods_zh"][new["mods"].index(m)]) if z is None]
    if miss:
        block.append(f"{len(miss)} waystone lines have no Chinese text (add them to tools/refresh/manual/waystone_zh.json)")
        rep += ["- **no Chinese text:**"] + [f"  - {l}" for l in sorted(set(miss))]
    for lang in ("en", "zh"):
        bad = []
        for g, ms in fam.items():
            tl = [l for m in ms for l in ((m["zh"][:len(m["danger"])]) if lang == "zh" else m["danger"])]
            if not tl or any(x is None for x in tl):
                continue
            ol = [l for m in table if m["group"] != g for l in ((m["zh"] or []) if lang == "zh" else m["lines"]) if l]
            try:
                mm.shortest_keys(sorted({mm.template(l) for l in tl}), sorted({mm.template(l) for l in ol}))
            except SystemExit:
                bad.append(g)
        rep.append(f"- regex: every family has text no other family shares ({lang}): {'yes' if not bad else 'NO: ' + ', '.join(bad)}")
        if bad:
            block.append(f"{lang} regex cannot single out: {', '.join(bad)}")
    unrated = []
    for g, ms in fam.items():
        lines = ms[0]["danger"]
        if not mm.effects(lines) and not any(re.search(r[0], " ".join(lines)) for r in mm.EXPERIENCE):
            unrated.append(g)
    rep.append(f"- families neither PoB nor an experience rule rates: {len(unrated)}" + "".join(f"\n  - {g}" for g in unrated))
    reward_like = [l for m in table for l in m["danger"] if re.search(r"found in (this )?Area|Pack size|Rare Monsters|Effectiveness", l)]
    if reward_like:
        block.append("reward lines the map-mods script does not recognise (would count as danger): " + "; ".join(sorted(set(reward_like))[:5]))
    tmp.unlink()


def check_atlas(new, cur, rep, block):
    at = load_module(ROOT / "skills/poe2-atlas-tree/scripts/atlas_tree.py", "atlas_refresh")
    tmp = STAGE / ".atlas_check.json"; tmp.write_text(json.dumps(new, ensure_ascii=False)); at.DATA = tmp
    _, nodes, adj = at.load()
    seen, dq = {"root"}, collections.deque(["root"])
    while dq:
        u = dq.popleft()
        for v in adj[u] - seen:
            seen.add(v); dq.append(v)
    named = [n for n in nodes.values() if n["type"] in ("N", "K", "s")]
    unreach = [n["name"] for n in named if n["id"] not in seen]
    rep.append(f"\n## Atlas tree\n\n{len(nodes)} nodes ({collections.Counter(n['type'] for n in nodes.values())}); previous {len(cur['nodes'])}.")
    rep.append(f"- reachable from the start: {len(named) - len(unreach)}/{len(named)}" + (f" (unreachable: {', '.join(unreach[:10])})" if unreach else ""))
    if len(unreach) > len(named) * 0.05:
        block.append(f"{len(unreach)} Atlas nodes cannot be reached from the start")
    on = {n[0]: n for n in cur["nodes"]}; nn = {n[0]: n for n in new["nodes"]}
    add, gone = set(nn) - set(on), set(on) - set(nn)
    ren = [(on[i][1], nn[i][1]) for i in set(on) & set(nn) if on[i][1] != nn[i][1]]
    txt = [nn[i][1] for i in set(on) & set(nn) if on[i][3].replace(" | ", " ") != nn[i][3].replace(" | ", " ")]
    rep.append(f"- nodes added {len(add)}, gone {len(gone)}, renamed {len(ren)}, text changed {len(txt)}")
    rep += [f"  - added: {nn[i][1]} ({nn[i][2]})" for i in sorted(add) if nn[i][2] in "NK"][:40]
    rep += [f"  - renamed: {a} -> {b}" for a, b in ren[:20]]
    nomech = [n["name"] for n in nodes.values() if n["type"] in ("N", "K") and not n["mech"] and not n["gen"]]
    rep.append(f"- notables/keystones no mechanic or general pattern recognises: {len(nomech)} (new mechanic names belong in MECHANICS)")
    rep += [f"  - {x}" for x in sorted(nomech)[:40]]
    rep.append(f"- nodes that make monsters stronger: {sorted(n['name'] for n in nodes.values() if n['harder'] and n['type'] in 'NK')}")
    tmp.unlink()


def check_penalty(new_way, rep, block):
    camp = (ROOT / "skills/poe2-campaign/scripts/campaign.py").read_text()
    m = re.search(r"^RESIST_PENALTY = (\[.*?\])", camp, re.M)
    cp = [list(x) for x in json.loads(m.group(1).replace("(", "[").replace(")", "]"))] if m else None
    wp = new_way["resist_penalty_by_area_level"]
    rep.append(f"\n## Resistance penalty\n\n- manual table: {wp}\n- campaign uses: {cp} -> {'same' if cp == wp else 'DIFFERENT: apply copies the manual table into campaign.py'}")


def cmd_check(a):
    if not (STAGE / "BUILD.json").exists():
        sys.exit("Nothing staged: run 'build' first.")
    build = json.loads((STAGE / "BUILD.json").read_text())
    rep, block = [f"# Refresh report\n\nBuilt {build['built']} from {', '.join(build['from'])}; game version {build['game_version']}.\n"], []
    if (STAGE / "waystone_mods.json").exists():
        new_way = json.loads((STAGE / "waystone_mods.json").read_text(encoding="utf-8"))
        check_waystones(new_way, json.loads(TARGETS["waystone_mods.json"].read_text(encoding="utf-8")), rep, block)
        check_penalty(new_way, rep, block)
    if (STAGE / "atlas_tree.json").exists():
        check_atlas(json.loads((STAGE / "atlas_tree.json").read_text(encoding="utf-8")), json.loads(TARGETS["atlas_tree.json"].read_text(encoding="utf-8")), rep, block)
    if (STAGE / "poe2_filter_names.json").exists():
        n, o = (json.loads(p.read_text())["counts"] for p in (STAGE / "poe2_filter_names.json", TARGETS["poe2_filter_names.json"]))
        rep.append(f"\n## Loot filter names\n\n- counts now {n}, before {o}")
    rep.append("\n## Manual items to confirm before apply\n")
    rep += [f"- [ ] {w}: {where} ({how})" for w, where, how in MANUAL_ITEMS]
    rep.append("\n## Blocking\n\n" + ("\n".join(f"- {b}" for b in block) if block else "- none"))
    (STAGE / "REPORT.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    (STAGE / "CHECK.json").write_text(json.dumps({"blocking": block, "staged_sha": {f: sha(STAGE / f) for f in TARGETS if (STAGE / f).exists()}}, indent=1))
    print("\n".join(rep[:2]))
    print(f"report: {STAGE / 'REPORT.md'}  blocking: {len(block)}")
    for b in block:
        print("  BLOCK", b)


# ---------------------------------------------------------------- apply / verify
def cmd_apply(a):
    chk = STAGE / "CHECK.json"
    if not chk.exists():
        sys.exit("Run 'check' and read staging/REPORT.md first.")
    c = json.loads(chk.read_text())
    if any(sha(STAGE / f) != h for f, h in c["staged_sha"].items()):
        sys.exit("Staging changed after 'check': run 'check' again.")
    if c["blocking"] and not a.force:
        sys.exit("Blocking items in REPORT.md: fix them (or --force if a person decided to accept them).")
    if not a.yes:
        sys.exit("Read staging/REPORT.md, then re-run with --yes.")
    bak = HERE / "backup" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak.mkdir(parents=True)
    for f in c["staged_sha"]:
        dst = TARGETS[f]
        shutil.copy2(dst, bak / f); shutil.copy2(STAGE / f, dst)
        print(f"  {f} -> {dst.relative_to(ROOT)}")
    camp = ROOT / "skills/poe2-campaign/scripts/campaign.py"
    shutil.copy2(camp, bak / "campaign.py")
    pen = json.loads((MANUAL / "resist_penalty.json").read_text())["by_area_level"]
    s = camp.read_text()
    s = re.sub(r"^RESIST_PENALTY = \[.*?\]", "RESIST_PENALTY = [" + ", ".join(f"({l}, {p})" for l, p in pen) + "]", s, count=1, flags=re.M)
    camp.write_text(s)
    write_manifest()
    print(f"backup in {bak}; manifest updated. Next: refresh.py verify, then tools/sync_skills.sh and tools/package.py")


def cmd_verify(a):
    lines, bad = ["# Acceptance after refresh\n"], 0
    for t in sorted((ROOT / "tests").glob("acceptance_*.py")):
        venv = Path(os.environ.get("POB_MCP_DIR", "~/dev/pob-mcp")).expanduser() / ".venv/bin/python"
        py = str(venv) if re.search(r"^\s*(from|import) pob_mcp", t.read_text(), re.M) and venv.exists() else sys.executable
        env = dict(os.environ, POB_MCP_SOURCE_DIR=os.environ.get("POB_MCP_SOURCE_DIR", str(POB)))
        env.setdefault("LUA_INIT", f"@{ROOT / 'shared/lua_init.lua'}")
        p = subprocess.run([py, str(t)], capture_output=True, text=True, cwd=str(ROOT), timeout=3600, env=env)
        res = next((l for l in p.stdout.splitlines() if l.startswith("RESULT")), f"no RESULT (exit {p.returncode})")
        fails = [l for l in p.stdout.splitlines() if "| FAIL |" in l]
        bad += bool(fails) or p.returncode != 0
        lines.append(f"- {t.name}: {res}" + "".join(f"\n  - {f.strip()}" for f in fails))
        print(lines[-1], flush=True)
    lines.append("\nA failing number is not automatically wrong: compare it with the game and PoB, then update the test's expected value with a note.")
    STAGE.mkdir(exist_ok=True)
    (STAGE / "VERIFY.md").write_text("\n".join(lines) + "\n")
    sys.exit(1 if bad else 0)


def cmd_rollback(a):
    baks = sorted((HERE / "backup").glob("*"))
    if not baks:
        sys.exit("No backup to roll back to.")
    bak = baks[-1]
    if not a.yes:
        sys.exit(f"Would restore {', '.join(f.name for f in bak.iterdir())} from {bak}. Re-run with --yes.")
    for f in bak.iterdir():
        dst = ROOT / "skills/poe2-campaign/scripts/campaign.py" if f.name == "campaign.py" else TARGETS[f.name]
        shutil.copy2(f, dst); print(f"  restored {dst.relative_to(ROOT)}")
    write_manifest()
    print(f"rolled back to {bak.name}; manifest updated")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("status")
    f = sp.add_parser("fetch"); f.add_argument("source", choices=["repoe", "neversink"]); f.add_argument("--yes", action="store_true")
    b = sp.add_parser("build"); b.add_argument("--game-version", required=True)
    b.add_argument("--only", nargs="+", choices=["waystones", "atlas", "filter"], help="only these (a source without new data stays as it is)")
    b.add_argument("--atlas-poe2db", help="poe2db's Atlas planner data_us.json, for a game version RePoE has not exported yet")
    sp.add_parser("check")
    p = sp.add_parser("apply"); p.add_argument("--yes", action="store_true"); p.add_argument("--force", action="store_true")
    sp.add_parser("verify")
    sp.add_parser("init-manifest")
    r = sp.add_parser("rollback"); r.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    {"status": cmd_status, "fetch": cmd_fetch, "build": cmd_build, "check": cmd_check, "apply": cmd_apply, "verify": cmd_verify, "rollback": cmd_rollback,
     "init-manifest": lambda _: print(json.dumps(write_manifest(), indent=1))}[a.cmd](a)


if __name__ == "__main__":
    main()
