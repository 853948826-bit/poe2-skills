#!/usr/bin/env python3
"""PoE2 gear system planning on PoB's engine: try uniques slot by slot, then plan a whole set.

explore (default): for each slot, swap in candidate uniques (popular ones from a poe2-meta-builds report
                   via --meta-report, or every unique PoB knows for the slot via --all-uniques) and report
                   the change in DPS / EHP / max hit / life / ES / mana / speed plus the NEW gaps it opens
                   (uncapped resistances, unmet attributes, Spirit over-reserved).
combine (--chosen "Slot=Unique Name[#variant]" ...): equip the player's chosen set together and list
                   what the remaining rare slots must make up (resistances, attributes, Spirit).
"""
import argparse, asyncio, collections, hashlib, json, re, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402

try:
    import poe2kb as kb
except ImportError:
    kb = None

FIELDS = ["Life", "EnergyShield", "Mana", "TotalEHP", "CombinedDPS", "TotalDPS", "Minion.CombinedDPS",
          "MissingFireResist", "MissingColdResist", "MissingLightningResist", "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
          "Spirit", "SpiritUnreserved", "ManaPerSecondCost", "ManaRegenRecovery", "ManaLeechGainRate", "ManaOnHitRate",
          "ManaRecovery", "EffectiveMovementSpeedMod"] + [d + "MaximumHitTaken" for d in P.DT]
POB_BLIND = re.compile(r"Flask|Charm|Movement Speed|Rarity|Quantity|Light Radius|Legacy|Experience|Sprint|Dodge Roll", re.I)
SKIP = ("Swap", "Jewel", "Charm", "Arm ", "Leg ", "Flask")  # slots this version does not plan
LANG = "en"
ZH = {"Fire": "火抗", "Cold": "冰抗", "Lightning": "电抗", "Str": "力量", "Dex": "敏捷", "Int": "智力", "Spirit": "精魂"}


def L(en, zh):
    return zh if LANG == "zh" else en


def summary(st):
    return {"dps": round(P.dps(st)), "ehp": round(P.num(st, "TotalEHP")), "max_hit": round(P.min_hit(st)),
            "life": P.num(st, "Life"), "es": P.num(st, "EnergyShield"),
            "mana_sustain": None if P.mana_sustain(st) is None else round(P.mana_sustain(st), 3),
            "move_speed": round(P.num(st, "EffectiveMovementSpeedMod"), 3), "chaos_res": P.num(st, "ChaosResist")}


def gaps(st):
    """What is missing right now: resistance below cap, attribute below requirement, Spirit over-reserved."""
    g = {}
    for r in ("Fire", "Cold", "Lightning"):
        if P.num(st, "Missing" + r + "Resist") > 0:
            g[r] = P.num(st, "Missing" + r + "Resist")
    for a in ("Str", "Dex", "Int"):
        if P.num(st, "Req" + a) > P.num(st, a):
            g[a] = P.num(st, "Req" + a) - P.num(st, a)
    if P.num(st, "SpiritUnreserved") < 0:
        g["Spirit"] = -P.num(st, "SpiritUnreserved")
    return g


def gap_text(g):
    return ", ".join(f"{L(k, ZH[k])} +{v:.0f}{'%' if k in ('Fire', 'Cold', 'Lightning') else ''}" for k, v in g.items()) or L("none", "无")


def delta(new, base):
    out = {}
    for k in ("dps", "ehp", "max_hit"):
        out[k + "_pct"] = round((new[k] / base[k] - 1) * 100, 1) if base[k] else None
    for k in ("life", "es", "chaos_res", "move_speed", "mana_sustain"):
        if new[k] is not None and base[k] is not None:
            out[k] = round(new[k] - base[k], 3)
    return out


META = re.compile(r"^(Rarity|Unique ID|Item Level|Quality|Sockets|LevelReq|Implicits|Prefix|Suffix|Crafted|Requires|ModRange|"
                  r"Catalyst|Corrupted|Radius|Limited|Selected|Has |Variant|League|Armour|Evasion|Energy Shield|Ward|Spirit:|Rune:|<)")


def item_mods(xml, item_id, base=None):
    """Readable mod lines of an equipped item, from the build XML (name and base type lines dropped)."""
    m = re.search(rf'<Item id="{item_id}"[^>]*>(.*?)</Item>', xml, re.S)
    lines = [l.strip() for l in (m.group(1).splitlines() if m else []) if l.strip()]
    return [re.sub(r"^(\{[^}]*\})+", "", l) for l in lines[2:] if not META.match(l) and l != base]


def variants(raw):
    """Selectable base variants as (index, name); outdated 'Pre x.y' versions are skipped when a current one exists."""
    vs = [(i + 1, l.split(":", 1)[1].strip()) for i, l in enumerate(x for x in raw.splitlines() if x.startswith("Variant:"))]
    cur = [v for v in vs if not v[1].startswith("Pre ") and "(Pre " not in v[1]]
    return cur or vs


def with_variant(raw, idx):
    return re.sub(r"^Selected Variant: \d+", f"Selected Variant: {idx}", raw, count=1, flags=re.M) if idx else raw


async def evaluate(b, state, slot, raw):
    await b.restore(state)
    await b.call("equip_item_raw", {"text": raw, "slot": slot})
    return (await b.call("get_stats", {"fields": FIELDS}))["stats"]


async def run(a):
    src = P.normalize_source(a.build)
    key = P.cache_key(a, src, P.user_path(a.meta_report).read_text() if a.meta_report else "")
    if kb and not a.no_cache and (hit := kb.cache_get(key)):
        return {**hit, "cache": "hit"}, key, hit.get("build_id")
    from poe2pob import load_build
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await load_build(b0, src, "gear")
        state = await b0.snapshot()
        build_id = hashlib.sha256(state.encode()).hexdigest()[:12]
        base_st = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
        base, base_gaps = summary(base_st), gaps(base_st)
        slots = [s for s in (await b0.call("list_slots"))["slots"] if not any(x in s["slot"] for x in SKIP)]
        current = {s["slot"]: (s.get("title") if s.get("rarity") in ("UNIQUE", "RELIC") else f"{(s.get('rarity') or '').lower()} {s.get('baseName') or ''}".strip()) or "-" for s in slots}
        report = {"build_id": build_id, "baseline": base, "baseline_gaps": base_gaps, "current_gear": current,
                  "current_mods": {s["slot"]: item_mods(state, s["itemId"], s.get("baseName")) for s in slots if s.get("itemId")}}

        if a.chosen:  # combine mode: equip the whole chosen set at once
            for spec in a.chosen:
                slot, _, name = spec.partition("=")
                name, _, var = name.partition("#")
                items = (await b0.call("list_uniques_for_slot", {"slot": slot.strip(), "limit": 500}))["items"]
                it = next((i for i in items if i["name"].split(",")[0].strip().lower() == name.strip().lower()), None)
                if not it:
                    return {"error": L(f"unique '{name}' not found for slot {slot}", f"部位 {slot} 找不到暗金 '{name}'")}, None, build_id
                await b0.call("equip_item_raw", {"text": with_variant(it["raw"], int(var) if var else None), "slot": slot.strip()})
            st = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
            new = summary(st)
            report["combined"] = {"chosen": a.chosen, "after": new, "change": delta(new, base), "gaps_after": gaps(st),
                                  "rare_slots_must_cover": gap_text(gaps(st)),
                                  "rare_slots": [s for s in current if not any(c.split("=")[0].strip() == s for c in a.chosen)],
                                  "pob_code": (await b0.call("save_build_code")).get("code")}
            return report, key, build_id

        # explore mode: candidates per slot
        popular = {}
        if a.meta_report:
            gear = json.loads(P.user_path(a.meta_report).read_text())["aggregate"]["gear"]
            for slot, g in gear.items():
                popular[slot] = [(u.rsplit(" ", 1)[0], u.rsplit(" ", 1)[1]) for u in g["uniques"]]
        jobs = []
        for s in slots:
            slot = s["slot"]
            if a.slots and slot not in a.slots:
                continue
            items = (await b0.call("list_uniques_for_slot", {"slot": slot, "limit": 500}))["items"]
            by_name = {i["name"].split(",")[0].strip(): i for i in items}
            names = [n for n, _ in popular.get(slot, []) if n in by_name] if not a.all_uniques else list(by_name)
            for n in names:
                if n == current.get(slot):
                    continue
                raw = by_name[n]["raw"]
                vs = variants(raw)[: a.max_variants] or [(None, None)]
                for idx, vname in vs:
                    jobs.append({"slot": slot, "unique": n, "variant": vname, "variant_idx": idx, "raw": with_variant(raw, idx),
                                 "peer_pct": dict(popular.get(slot, [])).get(n)})

        async def job(b, j):
            st = await evaluate(b, state, j["slot"], j["raw"])
            new, g = summary(st), gaps(st)
            return {"slot": j["slot"], "unique": j["unique"], "variant": j["variant"], "variant_idx": j["variant_idx"],
                    "peer_pct": j["peer_pct"], "change": delta(new, base),
                    "new_gaps": {k: v for k, v in g.items() if v > base_gaps.get(k, 0) + 0.5},
                    "check_with_player": sorted({l.strip() for l in j["raw"].splitlines() if POB_BLIND.search(l) and not l.startswith(("Variant:", "Has ", "Selected", "Allow"))})[:4]}
        res = [r for r in await pool.map_strict(jobs, job) if "error" not in r]
    finally:
        await pool.close()
    by_slot = collections.defaultdict(list)
    for r in res:
        by_slot[r["slot"]].append(r)
    score = lambda r: (r["change"]["dps_pct"] or 0) * a.dps_weight + (r["change"]["ehp_pct"] or 0) * (1 - a.dps_weight)
    for s, v in by_slot.items():  # one entry per unique when its variants give identical numbers
        merged = {}
        for r in sorted(v, key=score, reverse=True):
            k = (r["unique"], json.dumps(r["change"], sort_keys=True))
            if k in merged:
                merged[k]["variant"] = f"{merged[k]['variant']} / {r['variant']}"
            else:
                merged[k] = r
        by_slot[s] = list(merged.values())
    report["slots"] = {s: sorted(v, key=score, reverse=True)[: a.top] for s, v in by_slot.items()}
    report["evaluated"] = len(res)
    return report, key, build_id


def brief(r, path=None):
    out = [f"build_id={r.get('build_id')} cache={r.get('cache', '-')} | baseline {r['baseline']} | {L('current gaps', '当前缺口')}: {gap_text(r['baseline_gaps'])}"]
    if "combined" in r:
        c = r["combined"]
        out.append(f"{L('set', '组合')}: {', '.join(c['chosen'])}")
        out.append(f"{L('change', '变化')}: {c['change']}")
        out.append(f"{L('rare slots must cover', '剩余稀有部位需要补')}: {c['rare_slots_must_cover']} ({L('slots', '部位')}: {', '.join(c['rare_slots'])})")
        out.append(f"pob_code: {len(c['pob_code'] or '')} chars, {L('see the full report', '见完整报告')}")
    for slot, cands in r.get("slots", {}).items():
        out.append(f"[{slot}] {L('now', '当前')}: {r['current_gear'].get(slot)}")
        for c in cands:
            v = f" ({c['variant']})" if c["variant"] else ""
            pp = f" {L('peers', '同类')} {c['peer_pct']}" if c["peer_pct"] else ""
            big_loss = min(c["change"].get("dps_pct") or 0, c["change"].get("ehp_pct") or 0) <= -20
            out.append(f"   {c['unique']}{v}{pp}: {c['change']} | {L('new gaps', '新缺口')}: {gap_text(c['new_gaps'])}"
                       + (f" | {L('loses current mods', '会失去当前词缀')}: {r['current_mods'].get(slot, [])[:6]}" if big_loss else "")
                       + (f" | {L('ASK PLAYER', '需确认')}: {c['check_with_player']}" if c["check_with_player"] else ""))
    if path:
        out.append(f"full report: {path}")
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--build", required=True, help="the player's build: PoB code, URL, pob2:// link, .xml, or file")
    p.add_argument("--meta-report", help="JSON from poe2-meta-builds --out; its popular uniques become the candidates")
    p.add_argument("--all-uniques", action="store_true", help="try every unique PoB knows for each slot")
    p.add_argument("--slots", nargs="*", help="only these slots, e.g. Belt 'Body Armour' 'Ring 1'")
    p.add_argument("--chosen", nargs="*", help="combine mode: 'Slot=Unique Name[#variant]' ...")
    p.add_argument("--top", type=int, default=5, help="candidates kept per slot")
    p.add_argument("--max-variants", type=int, default=20, help="variants tried per multi-variant unique")
    p.add_argument("--dps-weight", type=float, default=0.5, help="ranking weight of DPS vs EHP (0..1)")
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--brief", action="store_true")
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    if not (a.meta_report or a.all_uniques or a.chosen):
        sys.exit("give --meta-report, --all-uniques or --chosen")
    LANG = a.lang
    t0 = time.time()
    report, key, build_id = asyncio.run(run(a))
    report.setdefault("seconds", round(time.time() - t0, 1))
    if kb and key and "error" not in report and report.get("cache") != "hit":
        report["cache"] = "miss"
        kb.add("result", build_id, f"gear {'combine' if a.chosen else 'explore'}", brief(report), data=report, key=key)
    out = json.dumps(report, ensure_ascii=False, indent=1)
    path = P.user_path(a.out) if a.out else (Path(tempfile.gettempdir()) / f"poe2_gear_{int(time.time())}.json" if a.brief else None)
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
