#!/usr/bin/env python3
"""PoE2 skill gem setup on PoB's engine: for every skill group, what each current support is worth, which supports can go
there, and the swaps that gain the most.

analyse --build B [--groups 5 6] [--focus dps|ehp|balanced] [--max-swaps 2] [--min-gain 1.0] [--lang zh] --brief --out F

Roles: a group whose skill deals damage is scored on its own DPS (the main skill on the build's DPS); a buff, aura or other
persistent group on the main skill's DPS and the character's EHP. Supports a group can take come from PoB's own check
(list_valid_supports). Rules kept: a lineage support once per character; no gem twice in one group, no two tiers of one
support family in one group; Spirit must stay reserved within the total; attribute requirements are reported.
"""
import argparse, asyncio, hashlib, json, os, re, sys, time
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402
try:
    import poe2kb as kb
except ImportError:
    kb = None

LANG = "en"
FIELDS = ["CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "TotalEHP", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
          "SpiritUnreserved", "ManaPerSecondCost", "ManaRegenRecovery", "ManaLeechGainRate", "ManaOnHitRate", "ManaRecovery"]
WEIGHTS = {"dps": (1.0, 0.0), "ehp": (0.0, 1.0), "balanced": (0.5, 0.5)}


def L(en, zh):
    return zh if LANG == "zh" else en


@lru_cache(maxsize=1)
def gem_meta():
    """gemId -> name, family, tier, lineage, attribute requirements, from PoB's Data/Gems.lua."""
    src = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser() / "src/Data/Gems.lua"
    out = {}
    for m in re.finditer(r'^\t\["([^"]+)"\] = \{(.*?)^\t\},', src.read_text(encoding="utf-8"), re.M | re.S):
        body = m.group(2)
        g = lambda k, d=None: (re.search(rf'\b{k} = "?([^",\n]+)"?,', body) or [None, d])[1]
        tags = re.findall(r"(\w+) = true", (re.search(r"tags = \{(.*?)\}", body, re.S) or [None, ""])[1])
        out[m.group(1)] = {"name": g("name"), "family": g("gemFamily"), "tier": int(g("Tier", 0) or 0), "lineage": "lineage" in tags,
                           "req": {a: int(g("req" + a, 0) or 0) for a in ("Str", "Dex", "Int")}, "support": "support" in tags}
    return out


def score(st, base, w):
    d = (P.dps(st) / base["dps"] - 1) * 100 if base["dps"] else 0.0
    e = (P.num(st, "TotalEHP") / base["ehp"] - 1) * 100 if base["ehp"] else 0.0
    return round(w[0] * d + w[1] * e, 3), round(d, 2), round(e, 2)


def gaps(st):
    g = {a: round(P.num(st, "Req" + a) - P.num(st, a)) for a in ("Str", "Dex", "Int") if P.num(st, "Req" + a) > P.num(st, a)}
    if P.num(st, "SpiritUnreserved") < 0:
        g["Spirit"] = round(-P.num(st, "SpiritUnreserved"))
    return g


async def stats(b):
    return (await b.call("get_stats", {"fields": FIELDS}))["stats"]


async def apply_swap(b, gi, remove_index, add_gem_id):
    if remove_index:
        await b.call("remove_gem", {"groupIndex": gi, "gemIndex": remove_index})
    if add_gem_id:
        await b.call("add_gem", {"groupIndex": gi, "gemId": add_gem_id, "level": 1})


async def run(a):
    from poe2pob import load_build
    src = P.normalize_source(a.build)
    key = P.cache_key(a, src)
    if kb and not a.no_cache and (hit := kb.cache_get(key)):
        return {**hit, "cache": "hit"}, key, hit.get("build_id")
    meta, w = gem_meta(), WEIGHTS[a.focus]
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await load_build(b0, src, "gems")
        state0 = await b0.snapshot()
        build_id = hashlib.sha256(state0.encode()).hexdigest()[:12]
        st0 = await stats(b0)
        base_main = {"dps": P.dps(st0), "ehp": P.num(st0, "TotalEHP")}
        groups = (await b0.call("get_skills"))["socketGroups"]
        mains = (await b0.call("list_main_skills"))["skills"]
        main_group = next((g["index"] for g in groups if g["isMainSkill"]), None)
        main_active = next((m["activeSkill"] for m in mains if m["isMain"]), 1)
        lineage_used = {}
        for g in groups:
            for x in g["gems"]:
                mt = meta.get(x["gemId"] or "", {})
                if mt.get("lineage"):
                    lineage_used.setdefault(mt["name"], set()).add(g["index"])
        scope = [g for g in groups if g["enabled"] and any(str(x["skillId"]).startswith("Support") for x in g["gems"])
                 and (not a.groups or g["index"] in a.groups)]
        order = sorted(scope, key=lambda g: (g["index"] != main_group, g["index"]))
        report = {"build_id": build_id, "focus": a.focus, "baseline": {"dps": round(base_main["dps"]), "ehp": round(base_main["ehp"])},
                  "baseline_gaps": gaps(st0), "groups": [], "rules": L(
                      "lineage supports once per character; no gem twice and no two tiers of one family in a group; Spirit within the total",
                      "传承辅助宝石全角色只用一次；同一组里同一宝石不重复、同家族不放两个；精魂不超总量")}
        state = state0
        for g in order:
            gi = g["index"]
            await b0.restore(state)
            group_start = state  # the accepted build so far, with the build's main skill selected
            # role: does this group's own skill deal damage?
            acts = [m for m in mains if m["group"] == gi]
            own = None
            for m in acts:
                await b0.call("set_main_skill", {"index": gi, "activeSkill": m["activeSkill"]})
                d = P.dps(await stats(b0))
                if d > 0 and (own is None or d > own[1]):
                    own = (m, d)
            is_main = gi == main_group
            role = "damage" if own and (is_main or own[1] > 1000) else "support"
            if role == "damage":
                await b0.call("set_main_skill", {"index": gi, "activeSkill": main_active if is_main else own[0]["activeSkill"]})
            else:
                await b0.call("set_main_skill", {"index": main_group, "activeSkill": main_active})
            gstate = await b0.snapshot()
            gst = await stats(b0)
            gbase = {"dps": P.dps(gst), "ehp": P.num(gst, "TotalEHP")}
            gw = w if role == "support" or is_main else (1.0, 0.0)
            gaps0 = gaps(gst)
            cur = (await b0.call("get_skills"))["socketGroups"][gi - 1]["gems"]
            sups = [x for x in cur if str(x["skillId"]).startswith("Support")]
            valid = (await b0.call("list_valid_supports", {"groupIndex": gi}))["supports"]
            in_group = {meta.get(x["gemId"] or "", {}).get("name") for x in cur}

            def allowed(gem_id, replacing=None):
                mt = meta.get(gem_id, {})
                if not mt or mt["name"] in in_group:
                    return False
                fams = {meta.get(x["gemId"] or "", {}).get("family") for x in cur if x is not replacing}
                if mt.get("family") and mt["family"] in fams:
                    return False
                if mt.get("lineage") and lineage_used.get(mt["name"], set()) - {gi}:
                    return False
                return True

            async def evaluate(b, job):
                rem, add = job
                await b.restore(gstate)
                await apply_swap(b, gi, rem, add)
                st = await stats(b)
                s, d, e = score(st, gbase, gw)
                # Spirit stays within the total; a build already over it may not go further over (was: anything goes once over)
                ok = P.num(st, "SpiritUnreserved") >= min(0.0, P.num(gst, "SpiritUnreserved"))
                new_gaps = {k: v for k, v in gaps(st).items() if v > gaps0.get(k, 0)}  # only gaps this change opens
                return {"score": s if ok else -999.0, "dps_pct": d, "ehp_pct": e, "gaps": new_gaps, "spirit_ok": ok}

            contrib = await pool.map_strict([(x["index"], None) for x in sups], evaluate)
            contributions = [{"gem": x["nameSpec"], "loss_if_removed": c["score"], "pob_blind": abs(c["score"]) < 0.1} for x, c in zip(sups, contrib)]
            blind = {x["nameSpec"] for x, c in zip(sups, contrib) if abs(c["score"]) < 0.1}  # PoB shows no effect: never swapped out unasked
            measurable = [(x, c) for x, c in zip(sups, contrib) if x["nameSpec"] not in blind or a.replace_blind]
            weakest = max(measurable, key=lambda t: t[1]["score"])[0] if measurable else None
            if weakest is None:  # every support here shows no effect in PoB: nothing to compare against
                report["groups"].append({"group": gi, "skills": [m["name"] for m in acts], "role": role, "pob_blind": True,
                                         "current": [x["nameSpec"] for x in sups], "contribution": contributions, "note": L(
                                             "PoB shows no effect for any support in this group (mana, remnants, utility): the player decides",
                                             "这组的辅助宝石在 PoB 里都算不出作用（法力、残响、功能类）：由玩家决定")})
                continue
            cands = [v for v in valid if allowed(v["gemId"], weakest)]
            p1 = await pool.map_strict([(weakest["index"], v["gemId"]) for v in cands], evaluate) if weakest else []
            ranked = sorted(zip(cands, p1), key=lambda t: -t[1]["score"])
            if ranked and max(abs(r[1]["score"]) for r in ranked) < 0.1 and all(abs(c["loss_if_removed"]) < 0.1 for c in contributions):
                report["groups"].append({"group": gi, "skills": [m["name"] for m in acts], "role": role, "pob_blind": True,
                                         "current": [x["nameSpec"] for x in sups], "note": L(
                                             "PoB sees no difference between supports here (movement or utility): the player decides",
                                             "PoB 看不出这组辅助宝石的差别（位移或功能型）：由玩家决定")})
                continue
            top = [r[0] for r in ranked[:8]]
            swaps, applied = [], []
            for _ in range(a.max_swaps):
                await b0.restore(gstate)  # b0 also works in the pool: always read from the accepted state
                cur = (await b0.call("get_skills"))["socketGroups"][gi - 1]["gems"]
                sups = [x for x in cur if str(x["skillId"]).startswith("Support")]
                in_group = {meta.get(x["gemId"] or "", {}).get("name") for x in cur}
                jobs = [(x["index"], v["gemId"]) for x in sups if x["nameSpec"] not in blind or a.replace_blind for v in top if allowed(v["gemId"], x)]
                res = await pool.map_strict(jobs, evaluate)
                best = max(zip(jobs, res), key=lambda t: t[1]["score"], default=None)
                if not best or best[1]["score"] < a.min_gain:
                    break
                (rem, add), r = best
                old = next(x for x in sups if x["index"] == rem)
                swaps.append({"remove": old["nameSpec"], "add": meta[add]["name"], "gain": r["score"], "dps_pct": r["dps_pct"],
                              "ehp_pct": r["ehp_pct"], "gaps_after": r["gaps"]})
                await b0.restore(gstate)
                await apply_swap(b0, gi, rem, add)
                gstate = await b0.snapshot()
                gbase_after = await stats(b0)
                applied.append((old["nameSpec"], meta[add]["name"]))
                top = [v for v in top if v["gemId"] != add]
                gw_base = {"dps": P.dps(gbase_after), "ehp": P.num(gbase_after, "TotalEHP")}
                gbase = gw_base
                if meta[add].get("lineage"):
                    lineage_used.setdefault(meta[add]["name"], set()).add(gi)
            extra = await pool.map_strict([(None, v["gemId"]) for v in top[:6] if allowed(v["gemId"])], evaluate)
            extra_best = max(zip([v for v in top[:6] if allowed(v["gemId"])], extra), key=lambda t: t[1]["score"], default=None)
            report["groups"].append({
                "group": gi, "skills": [m["name"] for m in acts], "role": role, "scored_on": L("its own DPS", "本组技能自身 DPS") if role == "damage" and not is_main
                else L("main skill DPS and EHP", "主技能 DPS 与 EHP"), "current": [c["gem"] for c in contributions],
                "contribution": contributions, "pob_blind_supports": sorted(blind), "valid_supports": len(valid), "tried": len(cands),
                "best_single_replacements": [{"add": meta[v["gemId"]]["name"], "replacing": weakest["nameSpec"], "gain": r["score"]}
                                             for v, r in ranked[:5]],
                "swaps": swaps, "extra_socket": None if not extra_best or extra_best[1]["score"] < a.min_gain else
                {"add": meta[extra_best[0]["gemId"]]["name"], "gain": extra_best[1]["score"]}})
            if applied:  # carry the accepted swaps into the next group, with the build's own main skill
                await b0.restore(gstate)
                await b0.call("set_main_skill", {"index": main_group, "activeSkill": main_active})
                state = await b0.snapshot()
                if role == "damage" and not is_main:
                    # a damage group is scored on its own DPS, but its supports can also feed the main skill (crits that
                    # trigger it, debuffs it uses): measure what this group's swaps do to the main skill
                    after = P.dps(await stats(b0))
                    await b0.restore(group_start)
                    await b0.call("set_main_skill", {"index": main_group, "activeSkill": main_active})  # restore alone does not recalculate
                    before = P.dps(await stats(b0))
                    await b0.restore(state)
                    report["groups"][-1]["main_skill_dps_pct"] = round((after / before - 1) * 100, 2) if before else None
        await b0.restore(state)
        await b0.call("set_main_skill", {"index": main_group, "activeSkill": main_active})
        stf = await stats(b0)
        report["combined"] = {"dps_pct": round((P.dps(stf) / base_main["dps"] - 1) * 100, 2) if base_main["dps"] else None,
                              "ehp_pct": round((P.num(stf, "TotalEHP") / base_main["ehp"] - 1) * 100, 2) if base_main["ehp"] else None,
                              "gaps_after": {k: v for k, v in gaps(stf).items() if v > report["baseline_gaps"].get(k, 0)}, "pob_code": (await b0.call("save_build_code")).get("code")}
        return report, key, build_id
    finally:
        await pool.close()


def brief(r, path=None):
    out = [L(f"baseline DPS {r['baseline']['dps']:,} EHP {r['baseline']['ehp']:,} (focus {r['focus']})",
             f"当前 DPS {r['baseline']['dps']:,} EHP {r['baseline']['ehp']:,}（目标 {r['focus']}）"),
           L("score = weighted DPS/EHP change, not a DPS %; read the DPS % in brackets", "评分 = DPS/EHP 加权变化，不是 DPS 百分比；DPS 变化看括号里的百分比")]
    for g in r["groups"]:
        head = f"[{g['group']}] {' / '.join(g['skills'][:2])}"
        if g.get("pob_blind"):
            out.append(f"{head}: {g['note']} ({', '.join(g['current'])})"); continue
        out.append(f"{head} — {L('scored on', '评分依据')} {g['scored_on']}; {L('valid supports', '可用辅助')} {g['valid_supports']}")
        out.append("  " + L("current (loss if removed): ", "现有（去掉会损失）：") + ", ".join(f"{c['gem']} {L('score', '评分')} {c['loss_if_removed']:+.1f}" for c in g["contribution"]))
        if g.get("pob_blind_supports"):
            out.append("  " + L("PoB shows no effect (trigger, energy, mana or utility?) - kept, ask the player: ", "PoB 算不出作用（触发、能量、法力或功能类？）——保留，先问玩家：")
                       + ", ".join(g["pob_blind_supports"]))
        for s in g["swaps"]:
            out.append(f"  {L('swap', '替换')} {s['remove']} -> {s['add']}: {L('score', '评分')} {s['gain']:+.1f} (DPS {s['dps_pct']:+.1f}% EHP {s['ehp_pct']:+.1f}%)"
                       + (f" {L('gaps', '缺口')} {s['gaps_after']}" if s["gaps_after"] else ""))
        if not g["swaps"]:
            out.append("  " + L("no swap gains enough; best single replacements: ", "没有足够提升的替换；单换前几名：")
                       + ", ".join(f"{x['add']} {L('score', '评分')} {x['gain']:+.1f}" for x in g["best_single_replacements"][:3]))
        side = g.get("main_skill_dps_pct")
        if side is not None and side <= -1:
            out.append("  " + L(f"WARNING: these swaps also lower the main skill's DPS by {side:+.1f}% (a support here feeds it, e.g. crits that "
                                "trigger it): ask the player before taking them", f"注意：这组替换会让主技能 DPS 变化 {side:+.1f}%（这组的辅助在给主技能出力，"
                                "比如靠暴击触发它）：先问玩家再换"))
        if g.get("extra_socket"):
            out.append(f"  {L('one more socket', '再多一个插槽')}: {g['extra_socket']['add']} {L('score', '评分')} {g['extra_socket']['gain']:+.1f}")
    c = r["combined"]
    out.append(L("all swaps together: ", "全部替换合计：") + f"DPS {c['dps_pct']:+}% EHP {c['ehp_pct']:+}%" + (f" {L('gaps', '缺口')} {c['gaps_after']}" if c["gaps_after"] else ""))
    if path:
        out.append(L("full report: ", "完整报告：") + str(path))
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["analyse"])
    p.add_argument("--build", required=True)
    p.add_argument("--groups", nargs="*", type=int, help="socket group numbers (default: every group with supports)")
    p.add_argument("--focus", default="balanced", choices=list(WEIGHTS))
    p.add_argument("--max-swaps", type=int, default=2)
    p.add_argument("--min-gain", type=float, default=1.0, help="smallest score gain worth a swap (percentage points)")
    p.add_argument("--replace-blind", action="store_true", help="also swap out supports PoB shows no effect for (only after asking the player)")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--brief", action="store_true")
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    P.ensure_runtime(__file__)
    t0 = time.time()
    try:
        report, key, build_id = asyncio.run(run(a))
    except P.PobCalcError as e:
        sys.exit(f"skill_gems: {e}")
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "BridgeError":
            raise
        sys.exit(f"skill_gems: PoB did not answer ({e}). If it timed out, the computer is busy: close heavy programs and run again.")
    report.setdefault("seconds", round(time.time() - t0, 1))
    if kb and key and report.get("cache") != "hit":
        report["cache"] = "miss"
        kb.add("result", build_id, "skill gems", brief(report), data=report, key=key)
    if a.out:
        Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(brief(report, a.out) if a.brief else json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
