#!/usr/bin/env python3
"""PoE2 boss / clear loadouts with weapon-set passives, on PoB's engine.

The main tree stays as it is. The weapon-set passives of the active set are re-planned for a boss fight (PoB's enemy set
to a boss: Pinnacle by default) with the same number of points, so the player can keep the current allocation on one
weapon set for clearing and put the boss allocation on the other set (same weapons on both): swapping weapons in game
switches between them for free. Reported: what the boss allocation gains against a boss, and what it would cost if used
for clearing.

plan --build B [--boss Pinnacle|Boss|Uber] [--focus dps:0.6 maxhit:0.4] [--max-swaps 6] [--radius 4] [--lang zh] --brief --out F
"""
import argparse, asyncio, hashlib, json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402
try:  # links to the online 1.0 tree planner; optional
    import poe2planner as PL
except ImportError:
    PL = None
try:
    import poe2kb as kb
except ImportError:
    kb = None

LANG = "en"
FIELDS = ["CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "TotalEHP", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt",
          "SpiritUnreserved", "FireResist", "ColdResist", "LightningResist"] + [d + "MaximumHitTaken" for d in P.DT]
METRIC = {"dps": P.dps, "maxhit": P.min_hit, "ehp": lambda st: P.num(st, "TotalEHP")}


def L(en, zh):
    return zh if LANG == "zh" else en


def score(st, base, focus):
    return sum(w * ((METRIC[m](st) / METRIC[m](base) - 1) if METRIC[m](base) else 0.0) for m, w in focus.items())


def worse(st, base):
    """Hard limits: no new attribute shortfall, no resistance dropping under its cap, Spirit within the total."""
    v = [a for a in ("Str", "Dex", "Int") if max(0, P.num(st, "Req" + a) - P.num(st, a)) > max(0, P.num(base, "Req" + a) - P.num(base, a))]
    v += [r for r in ("FireResist", "ColdResist", "LightningResist") if P.num(st, r) < min(P.num(base, r), 75) - 0.5]
    if P.num(st, "SpiritUnreserved") < min(P.num(base, "SpiritUnreserved"), 0):
        v.append("Spirit")
    return v


async def run(a):
    from poe2pob import load_build
    src = P.normalize_source(a.build)
    focus = {k: float(w or 1) for k, _, w in (f.partition(":") for f in a.focus)}
    key = P.cache_key(a, src)
    if kb and not a.no_cache and (hit := kb.cache_get(key)):
        return {**hit, "cache": "hit"}, key, hit.get("build_id")
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await load_build(b0, src, "loadout")
        saved = ((await b0.call("get_config")).get("config") or {}).get("enemyIsBoss")
        await b0.call("set_config", {"var": "enemyIsBoss", "value": "None"})  # clearing: ordinary monsters (PoB's PoE2 default is Pinnacle)
        clear_state = await b0.snapshot()
        build_id = hashlib.sha256(clear_state.encode()).hexdigest()[:12]
        tree = await b0.call("get_tree_state")
        char = await b0.call("get_character")
        ws_set = tree["activeWeaponSet"]
        ws0 = set(tree["weaponSet2Nodes" if ws_set == 2 else "weaponSet1Nodes"])
        other_set = len(tree.get("weaponSet1Nodes" if ws_set == 2 else "weaponSet2Nodes") or [])
        budget = len(ws0)
        if not budget:
            return {"build_id": build_id, "error": L("this build has no weapon-set passives on the active set",
                                                     "这个 BD 当前武器配置没有分配武器切换天赋点")}, None, build_id
        clear0 = await b0.call("get_stats", {"fields": FIELDS})
        clear0 = clear0["stats"]
        await b0.call("set_config", {"var": "enemyIsBoss", "value": a.boss})
        boss_state = await b0.snapshot()
        boss0 = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
        nodes = {n["id"]: n for n in (await b0.call("search_tree", {"limit": 100000}))["nodes"]}
        allocated = set(tree["allocatedNodes"])
        cands = [i for i, n in nodes.items() if n["type"] == "Notable" and i not in allocated and not n.get("ascendancyName")]
        costs = await pool.map_strict(cands, lambda b, i: b.call("node_path_cost", {"id": i}))
        near = [i for i, c in zip(cands, costs) if isinstance(c, dict) and c.get("cost") and c["cost"] <= a.radius]

        async def ws_now(b):
            t = await b.call("get_tree_state")
            return set(t["weaponSet2Nodes" if ws_set == 2 else "weaponSet1Nodes"])

        state, cur_base, swaps = boss_state, boss0, []
        for _ in range(a.max_swaps):
            async def removal(b, i):
                await b.restore(state)
                before = await ws_now(b)
                if i not in before:
                    return None
                await b.call("dealloc_node", {"id": i})
                after = await ws_now(b)
                st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
                return {"id": i, "freed": len(before) - len(after), "loss": score(st, cur_base, focus), "gone": sorted(before - after)}

            async def addition(b, i):
                await b.restore(state)
                before = await ws_now(b)
                try:
                    await b.call("alloc_node", {"id": i, "weaponSet": ws_set})
                except Exception:  # noqa: BLE001 - unreachable for a weapon-set path
                    return None
                after = await ws_now(b)
                st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
                return {"id": i, "cost": len(after) - len(before), "gain": score(st, cur_base, focus)}

            await b0.restore(state)
            cur_ws = await ws_now(b0)
            rems = [r for r in await pool.map_strict(sorted(i for i in cur_ws if nodes.get(i, {}).get("type") == "Notable"), removal) if r]
            adds = [x for x in await pool.map_strict(near, addition) if x and x["cost"] > 0 and x["gain"] > 0]
            pairs = sorted(((x["gain"] + r["loss"], r, x) for r in rems for x in adds if x["cost"] <= r["freed"] + (budget - len(cur_ws))),
                           key=lambda t: -t[0])[: a.pairs]

            async def pair(b, job):
                _, r, x = job
                await b.restore(state)
                await b.call("dealloc_node", {"id": r["id"]})
                try:
                    await b.call("alloc_node", {"id": x["id"], "weaponSet": ws_set})
                except Exception:  # noqa: BLE001
                    return None
                after = await ws_now(b)
                st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
                if len(after) > budget or worse(st, boss0) or not (await b.call("get_tree_state"))["allocatedNodes"]:
                    return None
                return {"remove": r, "add": x, "score": score(st, cur_base, focus), "state": await b.snapshot(), "ws": sorted(after)}
            res = [p for p in await pool.map_strict(pairs, pair) if p]
            best = max(res, key=lambda p: p["score"], default=None)
            if not best or best["score"] < a.min_gain:
                break
            state = best["state"]
            await b0.restore(state)
            cur_base = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
            swaps.append({"remove": nodes[best["remove"]["id"]]["name"], "remove_also": [nodes[i]["name"] for i in best["remove"]["gone"]
                                                                                       if i != best["remove"]["id"] and i in nodes],
                          "add": nodes[best["add"]["id"]]["name"], "add_stats": nodes[best["add"]["id"]].get("stats", []), "gain": round(best["score"] * 100, 2)})
        # the boss allocation, measured against a boss and when clearing
        await b0.restore(state)
        boss1 = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
        boss_code = (await b0.call("save_build_code")).get("code")
        await b0.restore(clear_state)
        ws_clear = await ws_now(b0)
        await b0.restore(state)
        ws_boss = await ws_now(b0)
        actual = await b0.call("get_tree_state")
        other_key = "weaponSet1Nodes" if ws_set == 2 else "weaponSet2Nodes"
        main = lambda t: set(t["allocatedNodes"]) - set(t["weaponSetNodes"])
        if (ws_clear != ws0 or len(ws_boss) > budget or main(actual) != main(tree)
                or set(actual[other_key]) != set(tree[other_key]) or actual["activeWeaponSet"] != ws_set):
            raise P.PobCalcError("双配置复核发现非目标节点变化，已停止导出")
        # clearing with the boss allocation: same tree, the player's own enemy settings
        await b0.restore(clear_state)
        for i in sorted(ws_clear - ws_boss, reverse=True):
            if i in await ws_now(b0):
                await b0.call("dealloc_node", {"id": i})
        for i in sorted(ws_boss - ws_clear):
            if i not in await ws_now(b0):
                await b0.call("alloc_node", {"id": i, "weaponSet": ws_set})
        if await ws_now(b0) != ws_boss:
            raise P.PobCalcError("清图复算时配置不一致，已停止导出")
        clear1 = (await b0.call("get_stats", {"fields": FIELDS}))["stats"]
        pct = lambda f, s, b: round((f(s) / f(b) - 1) * 100, 2) if f(b) else None
        report = {"build_id": build_id, "boss_setting": a.boss, "saved_enemy_setting": saved, "weapon_set": ws_set, "weapon_set_points": budget, "focus": focus,
                  "baseline": {"clear": {"dps": round(P.dps(clear0)), "max_hit": round(P.min_hit(clear0)), "ehp": round(P.num(clear0, "TotalEHP"))},
                               "boss": {"dps": round(P.dps(boss0)), "max_hit": round(P.min_hit(boss0)), "ehp": round(P.num(boss0, "TotalEHP"))}},
                  "swaps": swaps,
                  "boss_loadout": {"vs_boss": {"dps_pct": pct(P.dps, boss1, boss0), "max_hit_pct": pct(P.min_hit, boss1, boss0)},
                                   "if_used_for_clearing": {"dps_pct": pct(P.dps, clear1, clear0), "max_hit_pct": pct(P.min_hit, clear1, clear0)},
                                   "nodes_out": sorted(nodes[i]["name"] for i in ws_clear - ws_boss if i in nodes),
                                   "nodes_in": sorted(nodes[i]["name"] for i in ws_boss - ws_clear if i in nodes),
                                   "node_ids_out": sorted(ws_clear - ws_boss), "node_ids_in": sorted(ws_boss - ws_clear),
                                   "pob_code": boss_code},
                  "candidates": {"notables_within_radius": len(near)},
                  "other_set_points": other_set,
                  "tree_version": tree.get("treeVersion"), "latest_tree_version": tree.get("latestTreeVersion"),
                  "planner": PL.for_report(tree, char, name=L("clear / boss loadout", "清图 / 打 Boss 两套"),
                                           **({"w1": sorted(ws_clear), "w2": sorted(ws_boss)} if ws_set == 1 else {"w1": sorted(ws_boss), "w2": sorted(ws_clear)}))
                  if PL else None,
                  "how": L(f"keep weapon set {ws_set} as it is for clearing; allocate the boss loadout on the other weapon set and put the same "
                           "weapons there; swap weapons before the boss", f"清图用武器配置 {ws_set} 保持不变；Boss 方案分配到另一套武器配置，并在那套装上同样的武器；"
                           "打 Boss 前切武器即可"),
                  "setup_cost": L(f"the other weapon set has {other_set} points allocated now: refunding them for the boss loadout is a one-time respec "
                                  "that costs gold; after that, swapping weapon sets is free" if other_set else
                                  "the other weapon set has no points allocated yet: setting it up needs no respec, and swapping is free",
                                  f"另一套武器配置现在已分配 {other_set} 点：第一次改成 Boss 方案要洗掉这些点，花一次金币；之后切换武器免费" if other_set else
                                  "另一套武器配置还没有分配点：直接点上 Boss 方案即可，不用洗点，之后切换免费")}
        return report, key, build_id
    finally:
        await pool.close()


def brief(r, path=None):
    if "error" in r:
        return r["error"]
    b, c = r["baseline"]["boss"], r["baseline"]["clear"]
    out = [L(f"weapon set {r['weapon_set']}: {r['weapon_set_points']} weapon-set points; enemy set to {r['boss_setting']} boss",
             f"武器配置 {r['weapon_set']}：{r['weapon_set_points']} 个武器切换天赋点；敌人设为 {r['boss_setting']} Boss"),
           L(f"now vs boss: DPS {b['dps']:,} max hit {b['max_hit']:,}; clearing: DPS {c['dps']:,} max hit {c['max_hit']:,}",
             f"现在打 Boss：DPS {b['dps']:,} 最大受击 {b['max_hit']:,}；清图：DPS {c['dps']:,} 最大受击 {c['max_hit']:,}")]
    for s in r["swaps"]:
        out.append(f"  {L('swap', '换')} {s['remove']}" + (f" (+{', '.join(s['remove_also'])})" if s["remove_also"] else "")
                   + f" -> {s['add']}: {s['gain']:+.2f}%")
    if not r["swaps"]:
        out.append(L("  no weapon-set swap gains enough against a boss: the current allocation already fits", "  没有能明显提升打 Boss 的换法：现在的分配已经合适"))
    else:
        v, w = r["boss_loadout"]["vs_boss"], r["boss_loadout"]["if_used_for_clearing"]
        out.append(L(f"boss loadout vs boss: DPS {v['dps_pct']:+}% max hit {v['max_hit_pct']:+}%; if kept for clearing: DPS {w['dps_pct']:+}% max hit {w['max_hit_pct']:+}%",
                     f"Boss 方案打 Boss：DPS {v['dps_pct']:+}% 最大受击 {v['max_hit_pct']:+}%；若拿去清图：DPS {w['dps_pct']:+}% 最大受击 {w['max_hit_pct']:+}%"))
        out.append(r["how"])
        if r.get("setup_cost"):
            out.append(r["setup_cost"])
    if r.get("tree_version") and r.get("latest_tree_version") and r["tree_version"] != r["latest_tree_version"]:
        out.append(L(f"note: the build's passive tree is version {r['tree_version']} (current {r['latest_tree_version']}): re-import or convert it before relying on this",
                     f"注意：这个 BD 的天赋树是 {r['tree_version']} 版（当前 {r['latest_tree_version']}），先重新导入或转换天赋树再用这个方案"))
    pl = r.get("planner") or {}
    if pl.get("ok"):
        out.append(L("both loadouts in the online planner (weapon set 1 / 2): ", "两套方案在线查看（武器组 1 / 2）：") + pl["url"])
    if path:
        out.append(L("full report: ", "完整报告：") + str(path))
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["plan"])
    p.add_argument("--build", required=True)
    p.add_argument("--boss", default="Pinnacle", choices=["Boss", "Pinnacle", "Uber"], help="PoB's enemy setting for the boss fight")
    p.add_argument("--focus", nargs="*", default=["dps:0.6", "maxhit:0.4"], help="metric:weight, metrics dps / maxhit / ehp")
    p.add_argument("--max-swaps", type=int, default=6)
    p.add_argument("--radius", type=int, default=4, help="max points a new notable may cost")
    p.add_argument("--pairs", type=int, default=24, help="remove/add pairs checked exactly per round")
    p.add_argument("--min-gain", type=float, default=0.003)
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
        r, key, build_id = asyncio.run(run(a))
    except P.PobCalcError as e:
        sys.exit(f"loadout: {e}")
    except Exception as e:  # noqa: BLE001
        if type(e).__name__ != "BridgeError":
            raise
        sys.exit(f"loadout: PoB did not answer ({e}). If it timed out, the computer is busy: close heavy programs and run again.")
    r.setdefault("seconds", round(time.time() - t0, 1))
    if kb and key and "error" not in r and r.get("cache") != "hit":
        r["cache"] = "miss"
        kb.add("result", build_id, "boss loadout", brief(r), data=r, key=key)
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1))
    print(brief(r, a.out) if a.brief else json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
