#!/usr/bin/env python3
"""PoE2 coach: the entry point that finds the right poe2 skill for the player's problem.

skills                               the poe2 skills installed next to this one (name and what each is for)
checkup --build B [--lang zh]        one Path of Building run: main skill, DPS, EHP, max hit per damage type, resistances,
                                     attributes, Spirit, mana sustain, movement speed; then the gaps ranked, each with the
                                     installed skill that handles it
"""
import argparse, asyncio, json, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
LANG = "en"
FIELDS = ["CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "TotalEHP", "Life", "EnergyShield", "Mana", "Str", "Dex", "Int",
          "ReqStr", "ReqDex", "ReqInt", "Spirit", "SpiritUnreserved", "FireResist", "ColdResist", "LightningResist", "ChaosResist",
          "ManaPerSecondCost", "ManaRegenRecovery", "ManaLeechGainRate", "ManaOnHitRate", "ManaRecovery", "EffectiveMovementSpeedMod"]

try:
    import poe2planner as PL  # links to the online 1.0 tree planner
except ImportError:
    PL = None


def L(en, zh):
    return zh if LANG == "zh" else en


def installed():
    """poe2 skills in the same skills folder as this one (the lite package has fewer)."""
    out = {}
    for md in sorted(HERE.parent.parent.glob("poe2-*/SKILL.md")):
        m = re.search(r"^description: (.*)$", md.read_text(encoding="utf-8"), re.M)
        if m and md.parent.name != "poe2-coach":
            out[md.parent.name] = m.group(1).split(" Use for")[0][:220]
    return out


# gap -> (why it matters, the skill that handles it, in order of preference)
ROUTES = {
    "main_skill": (("the build's main skill deals almost no damage in PoB: confirm the real main skill first, every damage answer depends on it",
                    "PoB 里设的主技能几乎没有伤害：先和玩家确认真正的主技能，所有伤害结论都取决于它"), ["poe2-passive-optimize", "poe2-skill-gems"]),
    "resist": (("uncapped elemental resistance: every hit of that element does more", "元素抗性没满：该元素的每一下都更疼"),
               ["poe2-gear-system", "poe2-item-check", "poe2-budget-upgrade"]),
    "chaos": (("low chaos resistance", "混沌抗性低"), ["poe2-gear-system", "poe2-item-check", "poe2-budget-upgrade"]),
    "attribute": (("attribute requirement not met: gems or gear may not work", "属性不够：宝石或装备可能用不了"),
                  ["poe2-gear-system", "poe2-passive-optimize", "poe2-item-check"]),
    "spirit": (("Spirit over-reserved: a buff or aura is off", "精魂超额：有光环或增益开不了"), ["poe2-skill-gems", "poe2-gear-system"]),
    "maxhit": (("one damage type hits far harder than the rest: likely one-shots", "某一类伤害远比别的疼：容易被秒"),
               ["poe2-map-mods", "poe2-passive-optimize", "poe2-gear-system"]),
    "mana": (("mana runs out", "蓝不够用"), ["poe2-passive-optimize", "poe2-skill-gems"]),
    "speed": (("slow movement", "移动速度慢"), ["poe2-gear-system", "poe2-passive-optimize"]),
    "damage": (("compare damage with similar players", "和同类玩家比伤害"), ["poe2-meta-builds", "poe2-skill-gems", "poe2-passive-optimize"]),
    "old_tree": (("the build's passive tree is from an older game version: PoB keeps it until converted, and old trees mostly do not connect "
                  "in the current game. Re-import the character or convert the tree in PoB before changing passives",
                  "这个 BD 的天赋树是旧版本的：PoB 会一直保留旧树，旧树的路线在新版游戏里大多连不通。先重新导入角色或在 PoB 里转换天赋树，再改天赋"),
                 ["poe2-passive-optimize"]),
}


def route(key, have):
    why, skills = ROUTES[key]
    use = [s for s in skills if s in have]
    return {"issue": key, "why": L(*why), "use": use[:2] or [L("(no installed skill handles this)", "（本机没有处理这项的 skill）")]}


async def checkup(a):
    import poe2pob as P
    from poe2pob import load_build
    pool = P.Pool(1)
    try:
        b = pool.ws[0]
        await b.start()
        audit = await load_build(b, P.normalize_source(a.build), "coach")
        st = (await b.call("get_stats", {"fields": FIELDS + ["Missing" + x + "Resist" for x in ("Fire","Cold","Lightning")] + [d + "MaximumHitTaken" for d in P.DT]}))["stats"]
        char = await b.call("get_character")
        tree = await b.call("get_tree_state")
        main = next((m["name"] for m in (await b.call("list_main_skills"))["skills"] if m["isMain"]), None)
    finally:
        await pool.close()
    hits = {d: round(P.num(st, d + "MaximumHitTaken")) for d in P.DT if P.num(st, d + "MaximumHitTaken") > 0}
    res = {r: P.num(st, r + "Resist") for r in ("Fire", "Cold", "Lightning", "Chaos")}
    summary = {"import_check": audit, "class": char.get("className"), "ascendancy": char.get("ascendClassName"), "level": char.get("level"), "main_skill": main,
               "dps": round(P.dps(st)), "ehp": round(P.num(st, "TotalEHP")), "life": P.num(st, "Life"), "es": P.num(st, "EnergyShield"),
               "max_hit": hits, "resistances": res, "resistance_gaps": {r: P.num(st, "Missing" + r + "Resist") for r in ("Fire","Cold","Lightning")}, "spirit_free": P.num(st, "SpiritUnreserved"),
               "mana_sustain": None if P.mana_sustain(st) is None else round(P.mana_sustain(st), 2),
               "move_speed": round(P.num(st, "EffectiveMovementSpeedMod"), 3),
               "tree_version": tree.get("treeVersion"), "latest_tree_version": tree.get("latestTreeVersion")}
    summary["planner"] = PL.for_report(tree, char, name=f"{char.get('ascendClassName') or char.get('className')} {main or ''}".strip()) if PL else None
    have, issues = installed(), []
    if tree.get("treeVersion") and tree.get("latestTreeVersion") and tree["treeVersion"] != tree["latestTreeVersion"]:
        issues.append({**route("old_tree", have), "detail": f"{tree['treeVersion']} -> {tree['latestTreeVersion']}", "weight": 5})
    if P.dps(st) < 1000:
        issues.append({**route("main_skill", have), "detail": f"{main}: {P.dps(st):,.0f} DPS", "weight": 4})
    low = [r for r in ("Fire", "Cold", "Lightning") if P.num(st, "Missing" + r + "Resist") > 0]
    if low:
        issues.append({**route("resist", have), "detail": ", ".join(f"{r} {res[r]:.0f}%" for r in low), "weight": 3})
    if res["Chaos"] < 0:
        issues.append({**route("chaos", have), "detail": f"{res['Chaos']:.0f}%", "weight": 2})
    att = {x: round(P.num(st, "Req" + x) - P.num(st, x)) for x in ("Str", "Dex", "Int") if P.num(st, "Req" + x) > P.num(st, x)}
    if att:
        issues.append({**route("attribute", have), "detail": att, "weight": 3})
    if P.num(st, "SpiritUnreserved") < 0:
        issues.append({**route("spirit", have), "detail": f"{-P.num(st, 'SpiritUnreserved'):.0f}", "weight": 2})
    if hits:
        weak, strong = min(hits, key=hits.get), max(hits, key=hits.get)
        if hits[weak] < 0.5 * hits[strong]:
            issues.append({**route("maxhit", have), "detail": f"{weak} {hits[weak]:,} vs {strong} {hits[strong]:,}", "weight": 2})
    ms = P.mana_sustain(st)
    if ms is not None and ms < 1.0:
        issues.append({**route("mana", have), "detail": f"{ms:.2f}", "weight": 1})
    if P.num(st, "EffectiveMovementSpeedMod") and P.num(st, "EffectiveMovementSpeedMod") < 1.2:
        issues.append({**route("speed", have), "detail": f"{P.num(st, 'EffectiveMovementSpeedMod'):.2f}", "weight": 1})
    issues.sort(key=lambda x: -x["weight"])
    issues.append({**route("damage", have), "detail": L("no absolute bar for damage: compare with similar players", "伤害没有绝对标准：和同类玩家对比"), "weight": 0})
    return {"summary": summary, "issues": issues, "installed": sorted(have),
            "note": L("PoB-calculated with the build's own PoB settings (enemy setting included); what the player feels in play comes first",
                      "按 BD 自己的 PoB 设置计算（包括敌人设置）；玩家实际的体感优先")}


def brief(r):
    s = r["summary"]
    out = [f"{s['class']}/{s['ascendancy']} L{s['level']} — {s['main_skill']}: DPS {s['dps']:,} EHP {s['ehp']:,}",
           L("max hit: ", "最大受击：") + ", ".join(f"{k} {v:,}" for k, v in s["max_hit"].items()),
           L("resistances: ", "抗性：") + ", ".join(f"{k} {v:.0f}%" for k, v in s["resistances"].items())
           + f" | Spirit {s['spirit_free']:+.0f} | mana {s['mana_sustain']} | speed {s['move_speed']}"]
    if s.get("tree_version"):
        out.append(L("passive tree version: ", "天赋树版本：") + str(s["tree_version"]))
    pl = s.get("planner") or {}
    if pl.get("ok"):
        out.append(L("tree in the online planner: ", "在线天赋模拟器查看：") + pl["url"])
    for i in r["issues"]:
        out.append(f"- {i['why']} ({i['detail']}) -> {', '.join(i['use'])}")
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["skills", "checkup"])
    p.add_argument("--build")
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--brief", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    if a.cmd == "skills":
        r = {"installed": installed()}
        text = "\n".join(f"{k}: {v}" for k, v in r["installed"].items())
    else:
        if not a.build:
            sys.exit("checkup needs --build")
        import poe2pob as P
        P.ensure_runtime(__file__)
        t0 = time.time()
        r = asyncio.run(checkup(a))
        r["seconds"] = round(time.time() - t0, 1)
        text = brief(r)
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1))
    print(text if a.brief or a.cmd == "skills" else json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
