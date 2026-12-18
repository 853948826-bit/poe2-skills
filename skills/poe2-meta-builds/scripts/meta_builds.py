#!/usr/bin/env python3
"""PoE2 meta build analysis: aggregate reference builds (poe.ninja characters, PoB codes) on PoB's engine.

Usage: python3 meta_builds.py --peers FILE [--compare <player build>] [--label "Pathfinder Comet"] [--brief]
FILE: one build per line (poe.ninja PoB link, pob2:// link, PoB code, URL); lines starting with # are ignored.
Reports what the archetype has in common (core >= 60%, flex 30-60%): keystones, notables, supports,
uniques and bases per slot, and the spread of DPS / EHP / max hit / mana sustain / movement speed.
With --compare, also where the player's build differs from the archetype.
"""
import argparse, asyncio, collections, hashlib, json, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402

try:
    import poe2kb as kb
except ImportError:
    kb = None

FIELDS = ["Life", "EnergyShield", "Mana", "TotalEHP", "CombinedDPS", "TotalDPS", "Minion.CombinedDPS",
          "MissingFireResist", "MissingColdResist", "MissingLightningResist", "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Spirit", "SpiritUnreserved",
          "ManaPerSecondCost", "ManaRegenRecovery", "ManaLeechGainRate", "ManaOnHitRate", "ManaRecovery",
          "EffectiveMovementSpeedMod", "Str", "Dex", "Int"] + [d + "MaximumHitTaken" for d in P.DT]
LANG = "en"
TXT = {"core": ("core (>=60%)", "核心（≥60%）"), "flex": ("flex (30-60%)", "常见可选（30–60%）"),
       "missing": ("missing core", "缺少的核心项"), "rare": ("your uncommon picks (<15%)", "你的少见选择（<15%）"),
       "elsewhere": ("you have it in another skill group", "你在其他技能组里有")}
UNIQUE = ("UNIQUE", "RELIC")  # a Relic is a unique item too (e.g. Rarity: RELIC Rite of Passage)


def tr(k):
    return TXT[k][LANG == "zh"]


async def extract(b, src, info):
    from poe2pob import load_build
    await load_build(b, P.normalize_source(src), "meta")
    ch = await b.call("get_character")
    st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
    ids = (await b.call("get_tree_state"))["allocatedNodes"]
    slots = (await b.call("list_slots"))["slots"]
    sk = (await b.call("get_skills"))["socketGroups"]
    main = next((g for g in sk if g.get("isMainSkill")), None)
    main_name = next((m["name"] for m in (await b.call("list_main_skills"))["skills"] if m["isMain"]), None)
    supports = [g["nameSpec"] for g in (main or {}).get("gems", []) if g.get("nameSpec") and str(g.get("skillId", "")).startswith("Support")]
    nodes = [info[i] for i in ids if i in info]
    return {
        "src": hashlib.sha256(src.encode()).hexdigest()[:12], "class": ch.get("className"), "ascendancy": ch.get("ascendClassName"), "level": ch.get("level"),
        "main_skill": main_name, "supports": supports,
        "all_skills": sorted({g.get("nameSpec") for grp in sk for g in grp.get("gems", []) if g.get("nameSpec")}),
        "keystones": sorted(n["name"] for n in nodes if n["type"] == "Keystone"),
        "notables": sorted(n["name"] for n in nodes if n["type"] == "Notable" and not n["ascendancyName"]),
        "ascendancy_notables": sorted(n["name"] for n in nodes if n["ascendancyName"] and n["type"] == "Notable"),
        "gear": gear_groups(slots),
        "stats": {"dps": P.dps(st), "ehp": P.num(st, "TotalEHP"), "life": P.num(st, "Life"), "es": P.num(st, "EnergyShield"),
                  "max_hit": P.min_hit(st), "mana_sustain": P.mana_sustain(st), "move_speed": P.num(st, "EffectiveMovementSpeedMod"),
                  "spirit_free": P.num(st, "SpiritUnreserved"), "chaos_res": P.num(st, "ChaosResist"),
                  "res_capped": all(P.num(st, "Missing" + r) == 0 for r in ("FireResist", "ColdResist", "LightningResist"))},
    }


def gear_groups(slots):
    """Slot -> items; all jewels pooled as 'Jewels' and all charms as 'Charms' (socket ids mean nothing to players)."""
    g = collections.defaultdict(list)
    for s in slots:
        if not s.get("itemId") or "Swap" in s["slot"]:
            continue
        slot = "Jewels" if s["slot"].startswith("Jewel") else "Charms" if s["slot"].startswith("Charm") else s["slot"]
        g[slot].append({"rarity": s.get("rarity"), "base": s.get("baseName"), "title": s.get("title")})
    return dict(g)


def pct_table(rows, key, n):
    c = collections.Counter(x for r in rows for x in set(r[key]))
    return [(k, round(100 * v / n)) for k, v in c.most_common()]


def quart(vals):
    v = sorted(x for x in vals if x is not None)
    if not v:
        return None
    q = lambda p: v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]
    return {"p25": round(q(0.25), 3), "median": round(q(0.5), 3), "p75": round(q(0.75), 3)}


def aggregate(ok):
    n = len(ok)
    split = lambda tbl: {"core": [f"{k} {p}%" for k, p in tbl if p >= 60], "flex": [f"{k} {p}%" for k, p in tbl if 30 <= p < 60]}
    gear = {}
    for slot in sorted({s for r in ok for s in r["gear"]}):
        per = [r["gear"].get(slot, []) for r in ok]
        uniq = collections.Counter(t for items in per for t in {i["title"] for i in items if i["rarity"] in UNIQUE})
        bases = collections.Counter(b for items in per for b in {i["base"] for i in items if i["rarity"] not in UNIQUE})
        gear[slot] = {"uniques": [f"{k} {round(100 * v / n)}%" for k, v in uniq.most_common(3)],
                      "rare_bases": [f"{k} {round(100 * v / n)}%" for k, v in bases.most_common(3)]}
    defence = collections.Counter("CI (life 1)" if r["stats"]["life"] <= 1 else "hybrid life+ES" if r["stats"]["es"] > r["stats"]["life"] * 0.3 else "life" for r in ok)
    return {
        "builds": n,
        "ascendancy": [f"{k} {round(100 * v / n)}%" for k, v in collections.Counter(r["ascendancy"] for r in ok).most_common()],
        "main_skill": [f"{k} {round(100 * v / n)}%" for k, v in collections.Counter(r["main_skill"] for r in ok).most_common(5)],
        "supports": split(pct_table(ok, "supports", n)), "keystones": split(pct_table(ok, "keystones", n)),
        "notables": split(pct_table(ok, "notables", n)), "ascendancy_notables": split(pct_table(ok, "ascendancy_notables", n)),
        "other_skills": split(pct_table(ok, "all_skills", n)), "gear": gear,
        "defence_type": {k: f"{round(100 * v / n)}%" for k, v in defence.items()},
        "stats": {k: quart([r["stats"][k] for r in ok]) for k in ("dps", "ehp", "life", "es", "max_hit", "mana_sustain", "move_speed", "spirit_free", "chaos_res")},
        "res_capped_pct": round(100 * sum(r["stats"]["res_capped"] for r in ok) / n),
        "_tables": {k: pct_table(ok, k, n) for k in ("supports", "keystones", "notables", "ascendancy_notables")},
    }


def compare(me, agg, ok):
    out = {"you": {k: me[k] for k in ("class", "ascendancy", "main_skill", "level")}}
    for key in ("keystones", "notables", "supports", "ascendancy_notables"):
        tbl = dict(agg["_tables"][key])
        # supports are read from the main skill group only; one the player socketed in another group is not missing
        out[key] = {tr("missing"): [f"{k} {p}%" + (f" ({tr('elsewhere')})" if key == "supports" and k in me["all_skills"] else "")
                                    for k, p in agg["_tables"][key] if p >= 60 and k not in me[key]],
                    tr("rare"): [f"{k} {tbl.get(k, 0)}%" for k in me[key] if tbl.get(k, 0) < 15]}
    gear = {}
    for slot, mine in me["gear"].items():
        uniq = collections.Counter(t for r in ok for t in {i["title"] for i in r["gear"].get(slot, []) if i["rarity"] in UNIQUE})
        top = [(k, round(100 * v / len(ok))) for k, v in uniq.most_common(3) if v / len(ok) >= 0.3]
        my_uniques = sorted({i["title"] for i in mine if i["rarity"] in UNIQUE})
        if my_uniques or top:
            gear[slot] = {"you": my_uniques or [f"{i['rarity'].lower()} {i['base']}" for i in mine][:2],
                          "peers_top": [f"{k} {p}%" for k, p in top]}
    out["gear"] = gear
    out["percentile"] = {k: round(100 * sum((r["stats"][k] or 0) < (me["stats"][k] or 0) for r in ok) / len(ok))
                         for k in ("dps", "ehp", "max_hit", "move_speed", "mana_sustain") if me["stats"][k] is not None}
    return out


def brief(r, path=None):
    L = [f"meta: {r.get('label') or '-'} | builds {r['aggregate']['builds']} (failed {len(r['failures'])}) | cache={r.get('cache', '-')}"]
    a = r["aggregate"]
    L.append(f"input {r['sample_count']}, valid {r['valid_count']}, matched {r['matched_count']}")
    L.append("ascendancy: " + ", ".join(a["ascendancy"]) + " | main skill: " + ", ".join(a["main_skill"]))
    for k in ("keystones", "supports", "notables", "ascendancy_notables", "other_skills"):
        L.append(f"{'all gems' if k == 'other_skills' else k}: {tr('core')} {', '.join(a[k]['core'][:12]) or '-'} | {tr('flex')} {', '.join(a[k]['flex'][:10]) or '-'}")
    L.append("gear: " + " ; ".join(f"{s}: {', '.join(g['uniques'] + g['rare_bases'][:1])}" for s, g in a["gear"].items()))
    L.append(f"defence: {a['defence_type']} | resist capped {a['res_capped_pct']}%")
    L.append("stats (p25/median/p75): " + " ; ".join(f"{k} {v['p25']:,}/{v['median']:,}/{v['p75']:,}" for k, v in a["stats"].items() if v))
    c = r.get("compare")
    if c:
        L.append(f"YOU: {c['you']}")
        for k in ("keystones", "supports", "notables", "ascendancy_notables"):
            L.append(f" {k}: " + " | ".join(f"{h}: {', '.join(v[:8]) or '-'}" for h, v in c[k].items()))
        L.append(" gear: " + " ; ".join(f"{s}: you {', '.join(g['you'])} vs {', '.join(g['peers_top']) or '-'}" for s, g in c["gear"].items()))
        L.append(f" your percentile among them: {c['percentile']}")
    if path:
        L.append(f"full report: {path}")
    return "\n".join(L)


async def run(a):
    lines = [l.strip() for l in P.user_path(a.peers).read_text().splitlines() if l.strip() and not l.startswith("#")]
    key = None  # peer lists and live URLs may change independently
    if kb and not a.no_cache and (hit := kb.cache_get(key)):
        return {**hit, "cache": "hit"}, key
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await b0.call("new_build")
        info = {n["id"]: n for n in (await b0.call("search_tree", {"limit": 100000}))["nodes"]}
        res = await pool.map(lines, lambda b, s: extract(b, s, info))
        me = None
        if a.compare:
            me = (await pool.map([a.compare], lambda b, s: extract(b, s, info)))[0]
    finally:
        await pool.close()
    ok = [r for r in res if "error" not in r]
    valid = len(ok)
    if a.main_skill:
        ok = [r for r in ok if (r["main_skill"] or "").casefold() == a.main_skill.casefold()]
    if not ok:
        return {"error": "no compatible reference build matched", "sample_count": len(lines), "valid_count": valid,
                "failures": [r for r in res if "error" in r]}, None
    agg = aggregate(ok)
    report = {"label": a.label, "sample_count": len(lines), "valid_count": valid, "matched_count": len(ok), "aggregate": agg, "failures": [r for r in res if "error" in r]}
    if me and "error" not in me:
        report["compare"] = compare(me, agg, ok)
    elif me:
        report["compare_error"] = me["error"]
    agg.pop("_tables")
    return report, key


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--peers", required=True, help="file with one reference build per line")
    p.add_argument("--main-skill", help="exact active main skill to include")
    p.add_argument("--compare", help="the player's own build (code, URL, file) to compare against the archetype")
    p.add_argument("--label", help="archetype name for the report, e.g. 'Pathfinder Comet'")
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--brief", action="store_true")
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    t0 = time.time()
    report, key = asyncio.run(run(a))
    report.setdefault("seconds", round(time.time() - t0, 1))
    if kb and key and "error" not in report and report.get("cache") != "hit":
        report["cache"] = "miss"
        kb.add("result", "meta:" + (a.label or "-"), f"meta {a.label or ''} ({report['aggregate']['builds']} builds)",
               brief(report), data=report, key=key)
    out = json.dumps(report, ensure_ascii=False, indent=1)
    path = P.user_path(a.out) if a.out else (Path(tempfile.gettempdir()) / f"poe2_meta_{int(time.time())}.json" if a.brief else None)
    if path:
        path.write_text(out)
    print(brief(report, path) if a.brief and "error" not in report else out)


if __name__ == "__main__":
    P.ensure_runtime(__file__)
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
