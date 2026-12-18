#!/usr/bin/env python3
"""PoE2 campaign guide tailored to the player's target build (Path of Building data and engine).

rewards [--act N]                               permanent campaign rewards per act (PoB Data/QuestRewards.lua)
plan --build X [--focus survive|damage|balanced] [--level-now N] [--act-now N]
    gems: the character level each gem of the build first works at (tier -> level requirement) and lower-tier stand-ins;
    choice rewards: every option tried in PoB, best one for this build; ascendancy and notable order by value in PoB
    (removing each and measuring the loss); passive points by the end of each act against what the build uses;
    with --level-now / --act-now: the next steps only.
"""
import argparse, asyncio, hashlib, json, os, re, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402

try:
    import poe2kb as kb
except ImportError:
    kb = None

LANG = "en"
FIELDS = ["CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "TotalEHP", "Life", "EnergyShield", "FireResist", "ColdResist",
          "LightningResist", "ChaosResist", "Spirit", "SpiritUnreserved"] + [d + "MaximumHitTaken" for d in P.DT]
RESIST_PENALTY = [(1, 0), (16, -10), (33, -20), (45, -30), (54, -40), (60, -50), (65, -60)]  # by area level (poe2db)


def L(en, zh):
    return zh if LANG == "zh" else en


def src_dir():
    d = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser()
    return d if (d / "Data").is_dir() else d / "src"


# ---------------------------------------------------------------- PoB data files
def quest_rewards():
    t = (src_dir() / "Data/QuestRewards.lua").read_text(encoding="utf-8")
    out = []
    for b in re.findall(r"\{(.*?)\n\t\}", t, re.S):
        g = lambda k: (m.group(1) if (m := re.search(rf'\["{k}"\] = "?(.*?)"?,?\n', b)) else None)
        opts = re.findall(r'"((?:[^"\\]|\\.)*)"', re.search(r'\["Options"\] = \{(.*?)\}', b, re.S).group(1)) if '"Options"' in b else []
        q = {"act": int(g("Act")), "area": g("Area"), "quest": g("Info"), "area_level": int(g("AreaLevel") or 0),
             "reward": (g("Stat") or "").replace("\\n", " / ").replace("\\t", ""), "points": int(g("questPoints") or 0),
             "options": [o.replace("\\n", " / ").replace("\\t", "") for o in opts],
             "raw_options": [o.encode().decode("unicode_escape") for o in opts], "description": g("Description")}
        q["config_key"] = f"quest{q['description']}{q['area']}{q['quest']}"
        out.append(q)
    return sorted(out, key=lambda q: (q["act"], q["area_level"]))


def gem_table():
    t = (src_dir() / "Data/Gems.lua").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r'\["(Metadata/Items/Gems/[^"]+)"\] = \{(.*?)\n\t\}', t, re.S):
        b = m.group(2)
        g = lambda k: (x.group(1) if (x := re.search(rf'\b{k} = "?([^",\n]*)"?,', b)) else None)
        tags = set(re.findall(r"(\w+) = true", (re.search(r"tags = \{(.*?)\}", b, re.S) or [None, ""])[1] or ""))
        out[m.group(1)] = {"name": g("name"), "effect": g("grantedEffectId"), "tier": int(g("Tier") or 0), "type": g("gemType"),
                           "tags": tags, "attr": max((("str", int(g("reqStr") or 0)), ("dex", int(g("reqDex") or 0)), ("int", int(g("reqInt") or 0))), key=lambda x: x[1])[0]}
    return out


_LEVELS = {}


def level_requirements(effect):
    """levelRequirement per gem level of a granted effect, from Data/Skills/*.lua."""
    if not _LEVELS:
        for f in (src_dir() / "Data/Skills").glob("*.lua"):
            t = f.read_text(encoding="utf-8")
            for m in re.finditer(r'skills\["([^"]+)"\] = \{', t):
                start = m.end()
                nxt = t.find('\nskills["', start)
                body = t[start: nxt if nxt > 0 else len(t)]
                lv = {int(a): int(b) for a, b in re.findall(r"\[(\d+)\] = \{[^}\n]*?levelRequirement = (\d+)", body)}
                if lv:
                    _LEVELS[m.group(1)] = lv
    return _LEVELS.get(effect, {})


def act_at_level(level, quests):
    """The act whose areas match a character level (area levels from the reward table)."""
    best = 1
    for q in quests:
        if q["area_level"] and q["area_level"] <= level + 2:
            best = max(best, q["act"])
    return best


def penalty_at(area_level):
    return next(p for lvl, p in reversed(RESIST_PENALTY) if area_level >= lvl)


# ---------------------------------------------------------------- plan
def score(st, base, focus):
    d = (P.dps(st) / P.dps(base) - 1) if P.dps(base) else 0
    e = (P.num(st, "TotalEHP") / P.num(base, "TotalEHP") - 1) if P.num(base, "TotalEHP") else 0
    h = (P.min_hit(st) / P.min_hit(base) - 1) if P.min_hit(base) else 0
    w = {"survive": (0.2, 0.4, 0.4), "damage": (0.8, 0.1, 0.1), "balanced": (0.5, 0.25, 0.25)}[focus]
    return w[0] * d + w[1] * e + w[2] * h, {"dps_pct": round(d * 100, 2), "ehp_pct": round(e * 100, 2), "max_hit_pct": round(h * 100, 2)}


async def run_plan(a):
    from poe2pob import load_build
    quests = quest_rewards()
    gems = gem_table()
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await load_build(b0, P.normalize_source(a.build), "campaign")
        state = await b0.snapshot()
        build_id = hashlib.sha256(state.encode()).hexdigest()[:12]
        base = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
        char = await b0.call("get_character")
        skills = (await b0.call("get_skills"))["socketGroups"]
        tree = await b0.call("get_tree_state")
        alloc = [int(i) for i in tree.get("allocatedNodes", [])]
        weapon_set = {int(i) for i in tree.get("weaponSetNodes", [])}
        main_group = (await b0.call("get_skills")).get("mainSocketGroup")
        main_name = next((c["name"] for c in (await b0.call("list_main_skills"))["skills"] if c.get("isMain")), None)
        infos = {i: await b0.call("node_info", {"id": i}) for i in alloc}
        loaded = {id(b0)}

        async def ready(b):
            if id(b) not in loaded:
                await load_build(b, P.normalize_source(a.build), "campaign"); loaded.add(id(b))

        # choice rewards: every option in PoB
        async def try_option(b, job):
            await ready(b)
            q, opt = job
            await b.restore(state)
            await b.call("set_config", {"var": q["config_key"], "value": opt})
            st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
            return {"quest": q["quest"], "option": opt, "score": score(st, base, a.focus)}
        jobs = [(q, o) for q in quests if q["raw_options"] for o in q["raw_options"]]
        tried = [r for r in await pool.map_strict(jobs, try_option) if "error" not in r]

        # ascendancy and notable value: remove each (with the branch PoB removes with it)
        keyn = [i for i in alloc if infos[i].get("ascendancyName") or infos[i].get("type") in ("Notable", "Keystone")]
        keyn = [i for i in keyn if not (infos[i].get("type") or "").startswith("AscendClassStart")]

        async def drop(b, nid):
            await ready(b)
            await b.restore(state)
            await b.call("dealloc_node", {"id": nid})
            st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
            s, ch = score(st, base, a.focus)
            return {"id": nid, "name": infos[nid]["name"], "type": infos[nid]["type"], "ascendancy": infos[nid].get("ascendancyName"),
                    "loss": round(-s * 100, 2), "change_if_missing": ch}
        values = [r for r in await pool.map_strict(keyn, drop) if "error" not in r]
    finally:
        await pool.close()

    # gems
    gem_rows = []
    for g in skills:
        for gm in g.get("gems", []):
            info = gems.get(gm.get("gemId") or "")
            if not info or not gm.get("enabled", True):
                continue
            req = level_requirements(info["effect"]) if info["effect"] else {}
            first = max(1, req.get(info["tier"], 0)) if info["tier"] else None
            gem_rows.append({"gem": info["name"], "type": info["type"], "tier": info["tier"], "first_usable_level": first,
                             "act": act_at_level(first, quests) if first else None, "group": g.get("label") or g.get("slot"),
                             "main": info["name"] == main_name, "source": "uncut gem" if info["tier"] else "item or other source"})
    stand_ins = {}
    top = next((r for r in gem_rows if r["main"] and r["type"] not in (None, "Support") and r["tier"]), None)
    if top and top["first_usable_level"] > 10:
        info = next(v for v in gems.values() if v["name"] == top["gem"])
        elements = info["tags"] & {"fire", "cold", "lightning", "chaos", "physical"}
        noise = {"grants_active_skill", "intelligence", "strength", "dexterity"}
        cands = []
        for v in gems.values():
            if (v["type"] == info["type"] and v["tier"] and v["tier"] < info["tier"] and v["attr"] == info["attr"]
                    and v["tags"] & elements and not v["tags"] & ({"buff", "persistent", "aura", "minion", "curse", "mark", "herald", "warcry"} - info["tags"])):
                cands.append({"gem": v["name"], "tier": v["tier"], "shared_tags": len((v["tags"] & info["tags"]) - noise)})
        stand_ins = {"for": top["gem"], "available_from_level": top["first_usable_level"],
                     "candidates": sorted(cands, key=lambda x: (-x["shared_tags"], -x["tier"]))[:6],
                     "label": "PoB data (same element and type); which one levels best is experience"}

    # rewards per act with the best choice
    by_q = {}
    for t in tried:
        by_q.setdefault(t["quest"], []).append(t)
    acts = {}
    for q in quests:
        row = {"area": q["area"], "quest": q["quest"], "area_level": q["area_level"], "reward": q["reward"], "points": q["points"]}
        if q["options"]:
            opts = sorted(by_q.get(q["quest"], []), key=lambda t: -t["score"][0])
            row["choice"] = [{"option": t["option"].replace("\n", " / ").replace("\t", ""), **t["score"][1]} for t in opts]
            tie = len(opts) > 1 and abs(opts[0]["score"][0] - opts[1]["score"][0]) < 1e-3  # under 0.1%: no real difference
            row["best"] = None if tie or not opts else row["choice"][0]["option"]
            row["pob_difference"] = not tie
        acts.setdefault(q["act"], []).append(row)
    points = []
    total_q, top_level = 0, 0
    for act in sorted(acts):
        total_q += sum(r["points"] for r in acts[act])
        top_level = max(top_level, max(r["area_level"] for r in acts[act]))
        points.append({"act": act, "end_area_level": top_level, "level_points": max(0, top_level - 1), "quest_points": total_q,
                       "resist_penalty": penalty_at(top_level)})
    for v in values:
        v["measurable"] = abs(v["loss"]) >= 0.01
    asc = sorted((v for v in values if v["ascendancy"]), key=lambda v: (not v["measurable"], -v["loss"]))
    nots = sorted((v for v in values if not v["ascendancy"]), key=lambda v: -v["loss"])
    report = {"build_id": build_id, "class": char.get("className"), "ascendancy": char.get("ascendClassName"), "focus": a.focus,
              "level": char.get("level"), "data": "PoB PathOfBuilding-PoE2 data files (quest rewards, gems)", "acts": acts,
              "passive_points": points, "tree_nodes_used": len([i for i in alloc if not infos[i].get("ascendancyName") and i not in weapon_set]),
              "weapon_set_nodes_used": len(weapon_set),
              "gems": gem_rows, "stand_ins": stand_ins, "ascendancy_order": asc, "notable_order": nots[:12],
              "note": L("PoE2 1.0 (2026-12-11) may change acts, rewards and gems: re-check after PoB updates",
                        "PoE2 1.0（2026-12-11）可能改动章节、奖励和宝石：PoB 更新后需复核")}
    if a.level_now or a.act_now or a.area_level or a.completed:
        lv = a.level_now
        act_now = a.act_now or (act_at_level(a.area_level or lv, quests) if a.area_level or lv else None)
        done = set(a.completed or [])
        report["unmatched_completed"] = sorted(done - {q["quest"] for q in quests})
        report["earlier_rewards_to_check"] = [r for act in sorted(acts) if act_now and act < act_now for r in acts[act] if r["quest"] not in done]
        report["next"] = {"level": lv, "act": act_now,
                          "rewards_left": [r for act in sorted(acts) if not act_now or act >= act_now for r in acts[act] if r["quest"] not in done][:8],
                          "gems_soon": [g for g in gem_rows if lv and g["first_usable_level"] and lv <= g["first_usable_level"] <= lv + 10],
                          "area_level": a.area_level, "resist_penalty_now": penalty_at(a.area_level) if a.area_level else None}
    return report


def brief_rewards(qs, act=None):
    out = []
    for q in qs:
        if act and q["act"] != act:
            continue
        rew = q["reward"] or (L("choose: ", "二选一/多选一: ") + " | ".join(q["options"]))
        out.append(f"{L('Act', '第')} {q['act']}{'' if LANG != 'zh' else ' 章'} | {q['area']} ({L('area level', '区域等级')} {q['area_level']}) | {q['quest']}: {rew}")
    return "\n".join(out)


def brief_plan(r):
    out = [f"{r['class']} / {r['ascendancy']} | {L('focus', '目标')} {r['focus']} | {L('tree nodes used', '天赋树节点')} {r['tree_nodes_used']}"
           f" + {L('weapon-set nodes', '武器配置节点')} {r['weapon_set_nodes_used']}"]
    if r["stand_ins"]:
        s = r["stand_ins"]
        out.append(f"{s['for']} {L('works from character level', '从角色等级')} {s['available_from_level']}{L('', ' 起可用')}; "
                   f"{L('before that try', '在那之前可用')}: {', '.join(c['gem'] + ' (T' + str(c['tier']) + ')' for c in s['candidates'])}")
    for g in r["gems"]:
        if g["type"] != "Support":
            when = (f"{L('level', '等级')} {g['first_usable_level']} ({L('act', '第')} {g['act']}{'' if LANG != 'zh' else ' 章'})" if g["tier"]
                    else L("not from uncut gems (item or other source)", "不是由未切割宝石获得（来自装备等）"))
            out.append(f"  {g['gem']}{' *' if g['main'] else ''}: T{g['tier']} -> {when}")
    for act, rows in sorted(r["acts"].items(), key=lambda kv: int(kv[0])):
        for row in rows:
            if row.get("choice"):
                c = row["choice"][0]
                if row["best"]:
                    cur = all(abs(c[k]) < 0.01 for k in ("dps_pct", "ehp_pct", "max_hit_pct"))
                    worst = min(min(x[k] for k in ("dps_pct", "ehp_pct", "max_hit_pct")) for x in row["choice"][1:])
                    tail = (L(f"= the choice already saved in this build; the others cost up to {worst}%", f"＝构筑里已选的就是它；换成其他选项最多损失 {worst}%") if cur
                            else f"(dps {c['dps_pct']}% ehp {c['ehp_pct']}% {L('max hit', '最大受击')} {c['max_hit_pct']}% {L('vs the saved choice', '相对已选')})")
                    out.append(f"  {L('Act', '第')} {act}{'' if LANG != 'zh' else ' 章'} {row['quest']}: {L('best for this build', '最适合这个 BD')} -> {c['option']} {tail}")
                else:
                    out.append(f"  {L('Act', '第')} {act}{'' if LANG != 'zh' else ' 章'} {row['quest']}: {L('no difference in PoB, choose by play', 'PoB 里各选项无差别，按实际玩法选')}: "
                               + " | ".join(x["option"] for x in row["choice"]))
    out.append(L("ascendancy order (largest loss if missing first):", "升华点顺序（缺了损失最大的先拿）:"))
    out += [f"  {v['name']}: " + (f"-{v['loss']}% {v['change_if_missing']}" if v.get("measurable") else
                                   L("PoB cannot measure it (points, movement or utility): decide with the player", "PoB 量化不了（给点数、移动或功能型）：与玩家商量"))
            for v in r["ascendancy_order"]]
    out.append(L("notables worth reaching early:", "值得优先点到的核心天赋:"))
    out += [f"  {v['name']}: -{v['loss']}% ({L('with the nodes that depend on it', '含依赖它的后续节点')})" for v in r["notable_order"][:8] if v.get("measurable")]
    for p in r["passive_points"]:
        out.append(f"  {L('end of act', '第')} {p['act']}{'' if LANG != 'zh' else ' 章末'}: ~{p['level_points']} {L('level points', '等级点')} + {p['quest_points']} {L('quest weapon-set points (PoB wording)', '任务武器配置天赋点（PoB 原文）')} | {L('resist penalty', '抗性惩罚')} {p['resist_penalty']}%")
    if "next" in r:
        n = r["next"]
        out.append(f"{L('next steps at level', '当前等级')} {n['level']} / {L('act', '第')} {n['act']}{'' if LANG != 'zh' else ' 章'}: "
                   + "; ".join(f"{x['quest']}: {x.get('best') or x['reward'] or L('choose one', '多选一') + ' (' + ' | '.join(c['option'] for c in x.get('choice', [])) + ')'}"
                               for x in n["rewards_left"][:5]))
        if n["area_level"]:
            out.append(f"Area {n['area_level']} | {n['resist_penalty_now']}%")
        else:
            out.append(L("Area level needed for the penalty", "请提供区域等级以确认抗性惩罚"))
        if r["earlier_rewards_to_check"]:
            out.append(L("Earlier rewards to verify", "前面章节待核对奖励") + f" {len(r['earlier_rewards_to_check'])}")
        if n["gems_soon"]:
            out.append("  " + L("gems unlocking soon: ", "即将可用的宝石: ") + ", ".join(f"{g['gem']} @{g['first_usable_level']}" for g in n["gems_soon"]))
    out.append(r["note"])
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["rewards", "plan"])
    p.add_argument("--act", type=int); p.add_argument("--build"); p.add_argument("--focus", default="balanced", choices=["survive", "damage", "balanced"])
    p.add_argument("--area-level", type=int, choices=range(1,101), metavar="N")
    p.add_argument("--completed", nargs="*", help="exact completed quest names from rewards")
    p.add_argument("--level-now", type=int); p.add_argument("--act-now", type=int); p.add_argument("--workers", type=int, default=6)
    p.add_argument("--lang", default="en", choices=["en", "zh"]); p.add_argument("--brief", action="store_true"); p.add_argument("--no-cache", action="store_true"); p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    if a.cmd == "rewards":
        qs = quest_rewards()
        r = {"rewards": qs}
        text = brief_rewards(qs, a.act)
    else:
        if not a.build:
            sys.exit("plan needs --build")
        a.build = P.normalize_source(a.build)
        key = P.cache_key(a, a.build)
        hit = kb.cache_get(key) if kb and not a.no_cache else None
        r = {**hit, "cache": "hit"} if hit else asyncio.run(run_plan(a))
        if kb and not hit:
            kb.add("result", r.get("build_id"), "campaign plan", brief_plan(r)[:2000], data=r, key=key)
        text = brief_plan(r)
    out = json.dumps(r, ensure_ascii=False, indent=1)
    path = P.user_path(a.out) if a.out else (Path(tempfile.gettempdir()) / f"poe2_campaign_{int(time.time())}.json" if a.brief else None)
    if path:
        path.write_text(out)
    print(text + (f"\nfull report: {path}" if path else "") if a.brief else out)


if __name__ == "__main__":
    if sys.argv[1:2] == ["plan"]:
        P.ensure_runtime(__file__)
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
