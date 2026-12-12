#!/usr/bin/env python3
"""PoE2 passive-tree diagnosis and respec optimizer (fixed point budget) on PoB's real engine (pob-mcp).

Modes:  --list-skills          main-skill candidates with their DPS
        --diagnose             baseline problems, lowest-value nodes, best notables, keystone ideas (no changes)
        (default)              propose swaps toward --focus / --goal under the player's constraints
        --peers FILE           compare against reference builds (one PoB code / URL per line)
Prints a JSON report. Main-tree points never exceed the original; weapon-set points, ascendancy,
jewel sockets and (by default) keystones are never removed or converted.
"""
import argparse, asyncio, collections, hashlib, json, os, re, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:  # links to the online 1.0 tree planner; optional
    import poe2planner as PL
except ImportError:
    PL = None
try:  # shared memory/retrieval layer (stdlib only); optional
    import poe2kb as kb
except ImportError:
    kb = None

POB_MCP_DIR = Path(os.environ.get("POB_MCP_DIR", "~/dev/pob-mcp")).expanduser()
CWD = Path(os.environ.get("_TREE_RESPEC_CWD", os.getcwd()))  # caller's cwd survives the uv re-exec


def user_path(p):
    return (CWD / Path(p).expanduser()).resolve()


def ensure_runtime():
    """Re-exec inside pob-mcp's uv environment unless pob_mcp is already importable."""
    try:
        import pob_mcp  # noqa: F401
        return
    except ImportError:
        if os.environ.get("_TREE_RESPEC_REEXEC"):
            sys.exit(f"error: cannot import pob_mcp from {POB_MCP_DIR} (set POB_MCP_DIR)")
    env = dict(os.environ, _TREE_RESPEC_REEXEC="1", _TREE_RESPEC_CWD=os.getcwd())
    env.setdefault("POB_MCP_SOURCE_DIR", str(Path("~/dev/PathOfBuilding-PoE2").expanduser()))
    # Homebrew/distro LuaJIT only skips a "#!" first line; PoB's Launch.lua starts with "#@" (bundled shim)
    shim = Path(__file__).resolve().parent / "lua_init.lua"
    if shim.is_file() and os.name != "nt":
        env.setdefault("LUA_INIT", f"@{shim}")
    # Prefer pob-mcp's own venv interpreter: works in sandboxed agents that cannot write uv's cache in $HOME
    venv_py = POB_MCP_DIR / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    if venv_py.is_file():
        os.execve(str(venv_py), [str(venv_py), os.path.abspath(__file__), *sys.argv[1:]], env)
    env.setdefault("UV_CACHE_DIR", os.path.join(tempfile.gettempdir(), "uv-cache-poe2-skills"))
    cmd = ["uv", "run", "--quiet", "--directory", str(POB_MCP_DIR), "python", os.path.abspath(__file__), *sys.argv[1:]]
    os.execvpe("uv", cmd, env)


# ---------------------------------------------------------------- i18n
LANG = "en"  # set from --lang; JSON keys stay English, human-readable text follows LANG
DT = ["Physical", "Fire", "Cold", "Lightning", "Chaos"]
ZH = {"Physical": "物理", "Fire": "火焰", "Cold": "冰霜", "Lightning": "闪电", "Chaos": "混沌",
      "Freeze": "冰冻", "Shock": "感电", "Chill": "冰缓", "Ignite": "点燃", "Bleed": "流血", "Poison": "中毒", "Stun": "眩晕",
      "FireResist": "火抗", "ColdResist": "冰抗", "LightningResist": "电抗", "Str": "力量", "Dex": "敏捷", "Int": "智力"}
EN = {"FireResist": "Fire resistance", "ColdResist": "Cold resistance", "LightningResist": "Lightning resistance",
      "Str": "Strength", "Dex": "Dexterity", "Int": "Intelligence"}
MSG = {
    "not_found": ("No {state} node named '{tok}'; ignored", "没找到名为 '{tok}' 的{state}天赋，已忽略"),
    "allocated": ("allocated", "已点"), "unallocated": ("unallocated", "未点"),
    "stat_none": ("No allocated node has a stat matching '{pat}'", "没有已点天赋的属性包含 '{pat}'"),
    "res_uncapped": ("{name} {v:.0f}% (below the 75% cap)", "{name} {v:.0f}%，没到 75% 上限"),
    "chaos_neg": ("Chaos resistance {v:.0f}% (negative)", "混沌抗性 {v:.0f}%（负数）"),
    "attr_req": ("{name} requirement {req:.0f}, you have {v:.0f}", "{name}需求 {req:.0f}，当前只有 {v:.0f}"),
    "spirit_over": ("Spirit over-reserved by {v:.0f}", "精魂超额预留 {v:.0f}"),
    "mana_low": ("Casting the main skill nonstop: mana cost {c:.1f}/s, recovery {g:.1f}/s",
                 "持续施放主技能：每秒耗蓝 {c:.1f}，每秒回蓝 {g:.1f}"),
    "mana_pct": (" (sustains only {p:.0f}% of the cast rate)", "（只能维持 {p:.0f}% 的施放频率）"),
    "mana_neg": (" (recovery is negative: you will run dry)", "（回蓝为负，持续施放必断蓝）"),
    "weak_hit": ("Weakest against {t} damage: max hit {v:.0f} (strongest type takes {m:.0f})",
                 "最怕{t}伤害：单次最多承受 {v:.0f}（最强的类型能扛 {m:.0f}）"),
    "avoid_zero": ("{name} avoidance 0%", "{name}规避 0%"),
    "peers_failed": ("All reference builds failed to load", "参考 BD 全部加载失败"),
    "skill_not_found": ("Main skill '{s}' not found", "没找到主技能 '{s}'"),
    "unclear_low": ("The current main skill {name} deals only {dps} DPS", "当前主技能 {name} 的 DPS 只有 {dps}"),
    "unclear_other": ("{o} ({od} DPS) out-damages the current main skill {name} ({dps})",
                      "{o} 的 DPS（{od}）比当前主技能 {name}（{dps}）还高"),
    "unclear_tail": ("; ask the player which skill really deals the damage, then rerun with --main-skill",
                     "，请玩家确认主要输出技能后用 --main-skill 重跑"),
    "chosen": ("chosen", "指定的"), "current": ("current", "当前"),
    "low_dps": ("The {which} main skill deals only {dps:.0f} DPS; PoB may not model this build's real damage, so DPS is not optimised this run",
                "{which}主技能 DPS 只有 {dps:.0f}，PoB 可能没建模这个 BD 的真实输出，本次不按 DPS 优化"),
    "unclear_warn": ("Main skill is unclear, so the DPS-loss limit is off; pass --main-skill if damage matters",
                     "主技能不明确，DPS 损失上限未启用；如果在意伤害，请指定 --main-skill"),
    "old_tree": ("The build's passive tree is version {v} (current game: {latest}). PoB keeps old trees until converted and old routes mostly do "
                 "not connect in the current game: re-import the character or convert the tree in PoB before planning a respec",
                 "这个 BD 的天赋树是 {v} 版（当前游戏是 {latest}）。PoB 会一直保留旧树，旧路线在当前游戏里大多连不通："
                 "先重新导入角色或在 PoB 里转换天赋树，再规划洗点"),
}


def t(key, **kw):
    return MSG[key][LANG == "zh"].format(**kw)


def name(k):
    return ZH.get(k, k) if LANG == "zh" else EN.get(k, k)


def label(m):
    return METRICS[m][0][LANG == "zh"]


# ---------------------------------------------------------------- metrics
STARTS = {"ClassStart", "AscendClassStart"}
MIN_MEANINGFUL_DPS = 1000


def num(st, k):
    v = st.get(k)
    return float(v) if isinstance(v, (int, float)) else 0.0


def dps(st):
    """PoB's headline Combined DPS (what poe.ninja shows); hit-only TotalDPS only as a fallback; minions count."""
    player = num(st, "CombinedDPS") or num(st, "TotalDPS")
    return max(player, num(st, "Minion.CombinedDPS"))


def min_hit(st):
    vals = [num(st, t + "MaximumHitTaken") for t in DT]
    vals = [v for v in vals if v > 0]  # 0 = immune (e.g. Chaos Inoculation), not "dies to anything"
    return min(vals) if vals else 0.0


def mana_sustain(st):
    cost = num(st, "ManaPerSecondCost")
    gain = num(st, "ManaRegenRecovery") + num(st, "ManaLeechGainRate") + num(st, "ManaOnHitRate") + num(st, "ManaRecovery")
    return min(1.5, gain / cost) if cost > 0 else None


def ailment(name):
    elemental = name in ("Freeze", "Shock", "Chill", "Ignite")
    comps = [(f"{name}AvoidChance", "pct", 0.4), (f"Self{name}Duration", "inv", 0.2)]
    return comps + ([("AilmentThreshold", "ratio", 0.4)] if elemental else [])


# metric -> ((English label, 中文名), [(stat key or callable, kind, weight)])   kind: ratio | pct | inv | abs
METRICS = {
    "dps": (("Main-skill DPS", "主技能 DPS"), [(dps, "ratio", 1)]),
    "ehp": (("Effective HP (EHP)", "综合有效血量 EHP"), [("TotalEHP", "ratio", 1)]),
    "maxhit": (("Max hit, weakest damage type", "最弱属性单次承伤"), [(min_hit, "ratio", 1)]),
    **{f"hit_{d.lower()}": ((f"{d} max hit", f"{ZH[d]}单次承伤"), [(f"{d}MaximumHitTaken", "ratio", 1)]) for d in DT},
    "stun": (("Stun protection", "抗眩晕"), [("StunThreshold", "ratio", 0.5), ("StunAvoidChance", "pct", 0.5)]),
    **{n.lower(): ((f"{n} protection", f"抗{ZH[n]}"), ailment(n)) for n in ("Freeze", "Shock", "Chill", "Ignite", "Bleed", "Poison")},
    "ailment": (("Elemental ailment protection", "抗元素异常"),
                [("AilmentThreshold", "ratio", 0.4)] + [(f"{n}AvoidChance", "pct", 0.15) for n in ("Freeze", "Shock", "Chill", "Ignite")]),
    "mana": (("Mana sustain (recovery / cost)", "回蓝/耗蓝维持率"), [(mana_sustain, "abs", 1)]),
}
GOALS = {"damage": {"dps": 1}, "defence": {"ehp": 0.5, "maxhit": 0.5}, "balanced": {"dps": 0.5, "ehp": 0.5}}
FIELDS = sorted({"Life", "EnergyShield", "Mana", "TotalEHP", "CombinedDPS", "TotalDPS", "Minion.CombinedDPS",
                 "FireResist", "ColdResist", "LightningResist", "ChaosResist", "Str", "Dex", "Int", "ReqStr", "ReqDex",
                 "ReqInt", "Spirit", "SpiritUnreserved", "ManaPerSecondCost", "ManaRegenRecovery", "ManaLeechGainRate",
                 "ManaOnHitRate", "ManaRecovery", "AilmentThreshold", "StunThreshold"}
                | {t + "MaximumHitTaken" for t in DT}
                | {k for _, comps in METRICS.values() for k, _, _ in comps if isinstance(k, str)})


def raw(st, key):
    return key(st) if callable(key) else num(st, key)


def delta(v, b, kind):
    if v is None or b is None: return 0.0
    if kind == "ratio": return v / b - 1 if b > 0 else (1.0 if v > 0 else 0.0)
    if kind == "pct": return (v - b) / 100
    if kind == "inv": return b / v - 1 if v > 0 else 0.0
    return v - b


def metric_delta(name, st, st0):
    return sum(w * delta(raw(st, k), raw(st0, k), kind) for k, kind, w in METRICS[name][1])


def metric_view(name, st):
    out = {}
    for k, _, _ in METRICS[name][1]:
        v = raw(st, k)
        out[k if isinstance(k, str) else k.__name__] = round(v, 3) if isinstance(v, float) else v
    return out


# stat lines whose value PoB does not (fully) reflect in DPS/EHP; removing them needs the player's OK
POB_BLIND = re.compile(r"Movement Speed|Flask|Charm|Rarity|Quantity|Light Radius|Experience|Slow|Mana Cost|Reservation|"
                       r"Cooldown Recovery|Skill Speed|Dodge Roll|Sprint|Stun|Freeze|Ailment", re.I)
Tree = collections.namedtuple("Tree", "ids ws")  # allocated node ids, live weapon-set node ids


class Respec:
    def __init__(self, workers, args):
        self.ws, self.a = workers, args
        self.evals, self.warnings = 0, []
        self.focus = dict(GOALS[args.goal])
        if args.focus:
            self.focus = {}
            for f in args.focus:
                name, _, w = f.partition(":")
                if name not in METRICS:
                    sys.exit(f"error: unknown focus '{name}', choose from {', '.join(METRICS)}")
                self.focus[name] = float(w or 1)

    # ---- engine helpers ----
    async def stats(self, b):
        self.evals += 1
        return (await b.call("get_stats", {"fields": FIELDS}))["stats"]

    @staticmethod
    async def tree(b):
        t = await b.call("get_tree_state")
        return Tree(frozenset(t["allocatedNodes"]), frozenset(t["weaponSetNodes"]))

    async def parallel(self, state, jobs, fn):
        """Run fn(bridge, job) for every job across the worker pool, each starting from `state` XML."""
        queue, out = list(jobs), []
        await asyncio.gather(*(w.start() for w in self.ws))  # idempotent; extra workers start on first use

        async def run(b):
            await b.restore(state)
            while queue:
                job = queue.pop()
                out.append(await fn(b, job))
                await b.restore(state)
        await asyncio.gather(*(run(b) for b in self.ws))
        return [r for r in out if r]

    # ---- model ----
    def main_count(self, t):
        return sum(1 for i in t.ids - t.ws if i in self.info and self.info[i]["type"] not in STARTS
                   and not self.info[i]["ascendancyName"])

    def protected(self, i):
        n = self.info[i]
        return (n["type"] in STARTS | {"Socket"} or n["ascendancyName"] or i in self.ws0 or i in self.protect
                or (n["type"] == "Keystone" and not self.a.allow_keystones))

    def intact(self, t, before):
        return self.ws0 <= t.ws and not any(self.protected(i) for i in before.ids - t.ids)

    def score(self, st):
        return sum(w * metric_delta(m, st, self.st0) for m, w in self.focus.items())

    def violations(self, st, t):
        b = self.st0
        v = [k for k in ("Str", "Dex", "Int") if max(0, num(st, "Req" + k) - num(st, k)) > max(0, num(b, "Req" + k) - num(b, k))]
        v += [k for k in ("FireResist", "ColdResist", "LightningResist") if num(st, k) < min(num(b, k), 75) - 0.5]
        if num(st, "SpiritUnreserved") < min(num(b, "SpiritUnreserved"), 0): v.append("Spirit")
        if self.use_dps and dps(st) < self.d0 * (1 - self.max_dps_loss) - 1e-9: v.append("DPS")
        e0 = num(b, "TotalEHP")
        if e0 > 0 and num(st, "TotalEHP") < e0 * (1 - self.max_ehp_loss) - 1e-9: v.append("EHP")
        if not self.intact(t, self.t0): v.append("Protected")
        if self.main_count(t) > self.budget: v.append("Budget")
        if len(self.t0.ids - t.ids) > self.a.max_respec_points: v.append("RespecPoints")
        return v

    def soft_violations(self, st, t):
        return [v for v in self.violations(st, t) if v not in ("Budget", "RespecPoints")]

    def node(self, i):
        n = self.info[i]
        return {"id": i, "name": n["name"], "type": n["type"], "stats": n["stats"]}

    def short(self, ids):
        big = [self.info[i]["name"] for i in sorted(ids) if self.info[i]["type"] in ("Notable", "Keystone")]
        small = [i for i in ids if self.info[i]["type"] == "Normal"]
        lines = collections.Counter(l for i in small for l in self.info[i]["stats"])
        blind = sorted({f"{self.info[i]['name']}: {l}" for i in ids for l in self.info[i]["stats"] if POB_BLIND.search(l)})
        return {"notables": big, "small_nodes": len(small), "points": len(ids),
                "small_node_stats": [f"{l} ×{c}" if c > 1 else l for l, c in lines.most_common()],
                "check_with_player": blind}

    def effect(self, st):
        """Change vs baseline for DPS/EHP plus every focus metric (percent / absolute)."""
        out = {"dps_pct": round((dps(st) / self.d0 - 1) * 100, 2) if self.use_dps else None,
               "ehp_pct": round(delta(num(st, "TotalEHP"), num(self.st0, "TotalEHP"), "ratio") * 100, 2)}
        for m in self.focus:
            if m not in ("dps", "ehp"):
                out[m] = round(metric_delta(m, st, self.st0) * 100, 2)
        return out

    def resolve(self, tokens, allocated):
        ids = set()
        for tok in tokens:
            if str(tok).isdigit():
                ids.add(int(tok))
                continue
            hit = {i for i, n in self.info.items() if (n["name"] or "").lower() == str(tok).lower() and n["allocated"] == allocated}
            if not hit:
                self.warnings.append(t("not_found", tok=tok, state=t("allocated" if allocated else "unallocated")))
            ids |= hit
        return ids

    # ---- main skill ----
    async def skill_candidates(self, state):
        b0 = self.ws[0]
        await b0.restore(state)
        cands = (await b0.call("list_main_skills"))["skills"]

        async def job(b, c):
            await b.call("set_main_skill", {"index": c["group"], "activeSkill": c["activeSkill"]})
            st = await self.stats(b)
            return {"id": f'{c["group"]}:{c["activeSkill"]}', "name": c["name"], "label": c["label"],
                    "slot": c["slot"], "is_current_main": c["isMain"], "dps": round(dps(st)),
                    "minion_dps": round(num(st, "Minion.CombinedDPS"))}
        rows = await self.parallel(state, cands, job)
        rows.sort(key=lambda r: -r["dps"])
        return rows

    async def apply_main_skill(self, state, cands, want):
        g, _, a = want.partition(":")
        if g.isdigit():
            pick = next((c for c in cands if c["id"] == f"{g}:{a or 1}"), None)
        else:
            pick = next((c for c in cands if want.lower() in c["name"].lower()), None)  # cands sorted by dps
        if not pick:
            return None, state
        b0 = self.ws[0]
        await b0.restore(state)
        g, a = pick["id"].split(":")
        await b0.call("set_main_skill", {"index": int(g), "activeSkill": int(a)})
        return pick, await b0.snapshot()

    # ---- tables ----
    async def removal_table(self, state, cur, cur_score, only=None):
        async def job(b, i):
            await b.call("dealloc_node", {"id": i})
            t = await self.tree(b)
            freed = self.main_count(cur) - self.main_count(t)
            if freed <= 0 or not self.intact(t, cur):
                return None
            st = await self.stats(b)
            # only what an addition cannot repair; DPS/EHP limits are judged on the whole swap
            if [v for v in self.soft_violations(st, t) if v not in ("DPS", "EHP")]:
                return None
            return {"id": i, "freed": freed, "lost": sorted(cur.ids - t.ids), "loss": cur_score - self.score(st), "effect": self.effect(st)}
        cands = [i for i in (only if only is not None else cur.ids) if i in cur.ids and not self.protected(i)]
        rows = await self.parallel(state, cands, job)
        rows.sort(key=lambda r: r["loss"] / r["freed"])
        return rows

    async def addition_table(self, state, cur, cur_score, only=None, types=("Notable",), radius=None):
        b0 = self.ws[0]
        await b0.restore(state)
        cands = []
        for typ in types:
            for n in (await b0.call("search_tree", {"type": typ, "ascendancyName": False, "limit": 5000}))["nodes"]:
                if (not n["allocated"] and n["pathCost"] and n["pathCost"] <= (radius or self.a.radius)
                        and n["id"] not in self.exclude and (only is None or n["id"] in only)):
                    cands.append(n["id"])

        async def job(b, i):
            await b.call("alloc_node", {"id": i})
            t = await self.tree(b)
            cost = self.main_count(t) - self.main_count(cur)
            if cost <= 0 or not self.intact(t, cur):
                return None
            st = await self.stats(b)
            return {"id": i, "cost": cost, "gain": self.score(st) - cur_score, "effect": self.effect(st)}
        rows = await self.parallel(state, cands, job)
        rows.sort(key=lambda r: -r["gain"] / r["cost"])
        return rows

    async def swap_trials(self, state, cur, adds, removals):
        async def job(b, add):
            await b.call("alloc_node", {"id": add["id"]})
            t = await self.tree(b)
            new_nodes = t.ids - cur.ids
            for r in removals:
                if self.main_count(t) <= self.budget:
                    break
                if r["id"] not in t.ids or r["id"] in new_nodes:
                    continue
                step = await b.snapshot()
                await b.call("dealloc_node", {"id": r["id"]})
                after = await self.tree(b)
                if (add["id"] not in after.ids or not self.intact(after, t)
                        or self.soft_violations(await self.stats(b), after)):
                    await b.restore(step)
                    continue
                t = after
            st = await self.stats(b)
            return {"add": add, "score": self.score(st), "bad": self.violations(st, t), "st": st, "t": t, "xml": await b.snapshot()}
        return await self.parallel(state, adds, job)

    # ---- diagnosis / peers ----
    def problems(self, st):
        p = []
        for k in ("FireResist", "ColdResist", "LightningResist"):
            if num(st, k) < 75: p.append(t("res_uncapped", name=name(k), v=num(st, k)))
        if num(st, "ChaosResist") < 0: p.append(t("chaos_neg", v=num(st, "ChaosResist")))
        for a in ("Str", "Dex", "Int"):
            if num(st, "Req" + a) > num(st, a): p.append(t("attr_req", name=name(a), req=num(st, "Req" + a), v=num(st, a)))
        if num(st, "SpiritUnreserved") < 0: p.append(t("spirit_over", v=-num(st, "SpiritUnreserved")))
        ms, cost = mana_sustain(st), num(st, "ManaPerSecondCost")
        if ms is not None and ms < 1:
            gain = cost * ms
            p.append(t("mana_low", c=cost, g=gain) + (t("mana_pct", p=ms * 100) if gain > 0 else t("mana_neg")))
        hits = {t: num(st, t + "MaximumHitTaken") for t in DT if num(st, t + "MaximumHitTaken") > 0}
        if hits:
            weak = min(hits, key=hits.get)
            if hits[weak] < 0.6 * max(hits.values()):
                p.append(t("weak_hit", t=name(weak), v=hits[weak], m=max(hits.values())))
        for n in ("Freeze", "Stun"):
            if num(st, n + "AvoidChance") <= 0: p.append(t("avoid_zero", name=name(n)))
        return p

    async def peer_report(self, cur):
        lines = [l.strip() for l in user_path(self.a.peers).read_text().splitlines() if l.strip() and not l.startswith("#")]
        from pob_mcp.importers import load_build

        async def job(b, src):
            try:
                await load_build(b, src, "peer")
            except Exception as e:  # noqa: BLE001
                return {"error": str(e)[:120], "src": src[:80]}
            nodes = (await b.call("search_tree", {"limit": 100000}))["nodes"]
            st = await self.stats(b)
            return {"keys": {n["id"] for n in nodes if n["allocated"] and n["type"] in ("Notable", "Keystone") and not n["ascendancyName"]},
                    "names": {n["id"]: n["name"] for n in nodes if n["allocated"]}, "st": st}
        state = await self.ws[0].snapshot()
        res = await self.parallel(state, lines, job)
        ok = [r for r in res if "keys" in r]
        if not ok:
            return {"error": t("peers_failed"), "failures": res}
        n, cnt = len(ok), collections.Counter(i for r in ok for i in r["keys"])
        name = lambda i: self.info[i]["name"] if i in self.info else next(r["names"][i] for r in ok if i in r["names"])
        mine = {i for i in cur.ids if self.info.get(i, {}).get("type") in ("Notable", "Keystone")}

        def pctile(f):
            vals = sorted(f(r["st"]) for r in ok)
            me = f(self.st0)
            return {"you": round(me), "peer_median": round(vals[len(vals) // 2]), "percentile": round(100 * sum(v < me for v in vals) / n)}
        return {"peer_count": n, "failures": [r for r in res if "error" in r],
                "popular_you_lack": [{"id": i, "name": name(i), "peer_pct": round(100 * c / n)} for i, c in cnt.most_common() if i not in mine and c / n >= 0.4][:15],
                "yours_rare_among_peers": [{"id": i, "name": self.info[i]["name"], "peer_pct": round(100 * cnt[i] / n)} for i in sorted(mine) if cnt[i] / n < 0.2][:15],
                "stat_percentiles": {"dps": pctile(dps), "ehp": pctile(lambda s: num(s, "TotalEHP")), "weakest_max_hit": pctile(min_hit),
                                     "life": pctile(lambda s: num(s, "Life")), "energy_shield": pctile(lambda s: num(s, "EnergyShield"))}}

    # ---- driver ----
    async def run(self):
        t0 = time.time()
        from pob_mcp.importers import load_build
        src = self.a.build.strip()
        if src.startswith("pob2://poeninja/"):
            src = "https://poe.ninja/poe2/pob/" + src.split("pob2://poeninja/", 1)[1]
        if len(src) < 1024 and user_path(src).is_file():
            f = user_path(src)
            src = str(f) if f.suffix.lower() == ".xml" else f.read_text().strip()
        b0 = self.ws[0]
        await load_build(b0, src, "respec")
        for kv in self.a.config:  # player's real scenario, e.g. enemyIsBoss=Boss
            k, _, v = kv.partition("=")
            val = {"true": True, "false": False}.get(v.lower(), v)
            try:
                val = float(v) if "." in v else int(v)
            except ValueError:
                pass
            await b0.call("set_config", {"var": k, "value": val})
        state = await b0.snapshot()
        char = await b0.call("get_character")
        config = (await b0.call("get_config"))["config"]
        tree0 = await b0.call("get_tree_state")
        head = {"character": char, "pob_config_overrides": config, "tree_version": tree0.get("treeVersion"),
                "latest_tree_version": tree0.get("latestTreeVersion"),
                "planner_before": PL.for_report(tree0, char, name="before") if PL else None}
        if tree0.get("treeVersion") and tree0.get("latestTreeVersion") and tree0["treeVersion"] != tree0["latestTreeVersion"]:
            self.warnings.append(t("old_tree", v=tree0["treeVersion"], latest=tree0["latestTreeVersion"]))
        # build fingerprint + cache key: same build state and same options -> reuse the stored report
        self.build_id = hashlib.sha256(state.encode()).hexdigest()[:12]
        opts = {k: v for k, v in vars(self.a).items() if k not in ("build", "out", "workers", "no_cache", "brief")}
        self.cache_key = hashlib.sha256((state + json.dumps(opts, sort_keys=True, default=str)).encode()).hexdigest()
        head["build_id"] = self.build_id
        if kb and not self.a.no_cache:
            hit = kb.cache_get(self.cache_key)
            if hit:
                return {**hit, "cache": "hit"}

        cands = await self.skill_candidates(state)
        if self.a.list_skills:
            return {**head, "main_skill_candidates": cands}
        chosen = None
        if self.a.main_skill:
            chosen, state = await self.apply_main_skill(state, cands, self.a.main_skill)
            if not chosen:
                return {**head, "error": t("skill_not_found", s=self.a.main_skill), "main_skill_candidates": cands}
        cur_main = chosen or next((c for c in cands if c["is_current_main"]), None)
        cur_dps = cur_main["dps"] if cur_main else 0
        others = [c for c in cands if c is not cur_main]
        unclear = cur_dps < MIN_MEANINGFUL_DPS or (others and others[0]["dps"] > cur_dps * 1.2)
        if unclear and not chosen and "dps" in self.focus:
            reason = (t("unclear_low", name=cur_main["name"] if cur_main else "?", dps=cur_dps) if cur_dps < MIN_MEANINGFUL_DPS
                      else t("unclear_other", o=others[0]["name"], od=others[0]["dps"], name=cur_main["name"], dps=cur_dps))
            return {**head, "need_main_skill": True, "reason": reason + t("unclear_tail"),
                    "main_skill_candidates": cands[:10]}

        await b0.restore(state)
        self.info = {n["id"]: n for n in (await b0.call("search_tree", {"limit": 100000}))["nodes"]}
        self.protect = self.resolve(self.a.protect, True)
        self.exclude = self.resolve(self.a.exclude_add, False)
        for pat in self.a.protect_stat:  # category constraints, e.g. "Movement Speed"
            rx = re.compile(pat, re.I)
            hit = {i for i, n in self.info.items() if n["allocated"] and any(rx.search(l) for l in n["stats"])}
            if not hit:
                self.warnings.append(t("stat_none", pat=pat))
            self.protect |= hit
        self.t0 = cur = await self.tree(b0)
        self.ws0, self.budget = cur.ws, self.main_count(cur)
        self.st0 = st = await self.stats(b0)
        self.d0 = dps(st)
        self.use_dps = self.d0 >= MIN_MEANINGFUL_DPS
        if not self.use_dps:
            if "dps" in self.focus:
                self.focus.pop("dps")
                self.warnings.append(t("low_dps", which=t("chosen" if chosen else "current"), dps=self.d0))
            elif unclear:
                self.warnings.append(t("unclear_warn"))
            if not self.focus:
                self.focus = {"ehp": 0.5, "maxhit": 0.5}
        multi = len(self.focus) > 1
        self.max_dps_loss = self.a.max_dps_loss if self.a.max_dps_loss is not None else (0.10 if multi else 0.0) if "dps" in self.focus else 0.05
        self.max_ehp_loss = self.a.max_ehp_loss if self.a.max_ehp_loss is not None else (0.10 if multi else 0.0) if "ehp" in self.focus else 0.05

        report = {**head, "main_skill": cur_main, "focus": {m: {"label": label(m), "weight": w} for m, w in self.focus.items()},
                  "limits": {"max_dps_loss": self.max_dps_loss if self.use_dps else None, "max_ehp_loss": self.max_ehp_loss,
                             "max_respec_points": self.a.max_respec_points},
                  "protected_nodes": self.short(self.protect & self.t0.ids),
                  "baseline_problems": self.problems(st),
                  "baseline_metrics": {m: metric_view(m, st) for m in METRICS if m in self.focus or m in ("dps", "ehp", "maxhit", "mana")}}
        if self.a.peers:
            report["peers"] = await self.peer_report(cur)

        cur_score, swaps, adds = 0.0, [], None
        removals = await self.removal_table(state, cur, cur_score)
        first_removals, first_adds = removals[:10], None
        for _ in range(0 if self.a.diagnose else self.a.max_swaps):
            only = None if adds is None else {r["id"] for r in adds[: self.a.recheck]}
            adds = [r for r in await self.addition_table(state, cur, cur_score, only) if r["gain"] > 0]
            if first_adds is None:
                first_adds = adds[:10]
            trials = [t for t in await self.swap_trials(state, cur, adds[: self.a.tries], removals)
                      if not t["bad"] and t["score"] > cur_score + self.a.min_gain]
            if not trials:
                break
            best = max(trials, key=lambda x: x["score"])
            gained, lost = best["t"].ids - cur.ids, cur.ids - best["t"].ids
            swaps.append({"step": len(swaps) + 1, "add": self.node(best["add"]["id"]), "added": self.short(gained),
                          "attribute_nodes_added": sum(1 for i in gained if self.info[i].get("isAttribute")),
                          "removed": self.short(lost), "after": self.effect(best["st"])})
            cur_score, cur, st, state = best["score"], best["t"], best["st"], best["xml"]
            near = {r["id"] for r in removals[: self.a.recheck]} | gained
            removals = await self.removal_table(state, cur, cur_score, only=near)
        if first_adds is None:  # diagnose mode
            first_adds = [r for r in await self.addition_table(state, cur, cur_score) if r["gain"] > 0][:10]
            ks = await self.addition_table(state, cur, cur_score, types=("Keystone",), radius=self.a.keystone_radius)
            report["keystone_ideas"] = [{**self.node(r["id"]), "path_cost": r["cost"], "effect": r["effect"]} for r in ks[:8]]
        await b0.restore(state)
        code = await b0.call("save_build_code")
        planner_after = PL.for_report(await b0.call("get_tree_state"), char, name="after") if PL and swaps else None
        return {"planner_after": planner_after,
            **report, "warnings": self.warnings,
            "points": {"main_budget": self.budget, "main_final": self.main_count(cur), "weapon_set_untouched": len(self.ws0),
                       "respecced": len(self.t0.ids - cur.ids)},
            "baseline": self.st0, "final": st, "final_effect": self.effect(st),
            "final_metrics": {m: metric_view(m, st) for m in report["baseline_metrics"]},
            "baseline_constraint_issues": [v for v in self.violations(self.st0, self.t0) if v not in ("DPS", "EHP")],
            "swaps": swaps,
            "net_change": {"added": self.short(cur.ids - self.t0.ids), "removed": self.short(self.t0.ids - cur.ids)},
            "lowest_value_nodes": [{**self.node(r["id"]), "removes": self.short(set(r["lost"])), "effect_if_removed": r["effect"]} for r in first_removals],
            "best_additions": [{**self.node(r["id"]), "path_cost": r["cost"], "effect_if_added": r["effect"]} for r in first_adds],
            "final_pob_code": (code.get("code") if isinstance(code, dict) else code) if swaps else None,
            "evaluations": self.evals, "seconds": round(time.time() - t0, 1),
        }


async def main(args):
    global LANG
    LANG = args.lang
    from pob_mcp.bridge import BridgeProcess
    from pob_mcp.locate import locate_luajit, locate_pob
    pob, luajit = locate_pob(), locate_luajit()
    workers = [BridgeProcess(pob, luajit) for _ in range(max(1, args.workers))]
    await asyncio.gather(*(w.start() for w in workers))
    try:
        await workers[0].start()
        await workers[0].call("new_build")
        r = Respec(workers, args)
        report = await r.run()
    finally:
        await asyncio.gather(*(w.stop() for w in workers if w.running))
    if kb and "error" not in report and report.get("cache") != "hit" and getattr(r, "cache_key", None):
        report["cache"] = "miss"
        ch = report.get("character", {})
        title = f"{ch.get('ascendClassName') or ch.get('className')} | {' '.join(sys.argv[1:])[:120]}"
        kb.add("result", report.get("build_id"), title, brief(report), data=report, key=r.cache_key)
    out = json.dumps(report, ensure_ascii=False, indent=1)
    path = user_path(args.out) if args.out else None
    if args.brief and not path:
        path = Path(tempfile.gettempdir()) / f"poe2_respec_{report.get('build_id', 'x')}_{int(time.time())}.json"
    if path:
        path.write_text(out)
    print(brief(report, path) if args.brief else out)


def brief(r, path=None):
    """~1k-token digest for agents; the full JSON (with the long PoB code) stays in the file."""
    L, ch = [], r.get("character", {})
    L.append(f"build_id={r.get('build_id')} cache={r.get('cache', '-')} | {ch.get('className')}/{ch.get('ascendClassName')} L{ch.get('level')}")
    if r.get("error"):
        L.append(f"ERROR: {r['error']}")
    if r.get("reason"):
        L.append(f"NEED MAIN SKILL: {r['reason']}")
    if r.get("main_skill_candidates"):
        L.append("candidates: " + "; ".join(f"{c['id']} {c['name']} {c['dps']:,}" for c in r["main_skill_candidates"][:8]))
    if r.get("main_skill"):
        L.append(f"main skill: {r['main_skill']['name']} ({r['main_skill']['dps']:,} DPS)")
    if r.get("focus"):
        L.append("focus: " + ", ".join(f"{k}x{v['weight']} ({v['label']})" for k, v in r["focus"].items()) + f" | limits: {r.get('limits')}")
    cfg = r.get("pob_config_overrides") or {}
    key_cfg = {k: v for k, v in cfg.items() if not k.startswith("quest")}
    L.append(f"PoB config overrides ({len(cfg)}, quest rewards omitted): "
             + ", ".join(f"{k}={v}" for k, v in list(key_cfg.items())[:15]) + (" ..." if len(key_cfg) > 15 else ""))
    for k in ("baseline_problems", "warnings", "baseline_constraint_issues"):
        if r.get(k):
            L.append(f"{k}: " + " | ".join(r[k]))
    pn = r.get("protected_nodes") or {}
    if pn.get("points"):
        L.append(f"protected: {pn['points']} nodes ({', '.join(pn['notables'][:6])} ...)")
    if "final_effect" in r:
        L.append(f"result: {r['final_effect']} | points {r['points']}")
    for s in r.get("swaps", []):
        rm = s["removed"]
        L.append(f" step {s['step']}: +{s['add']['name']} ({s['added']['points']} pts; {'; '.join(s['add']['stats'][:2])})"
                 f" | -{rm['points']} pts {rm['notables']} + {rm['small_nodes']} small | after {s['after']}"
                 + (f" | ASK PLAYER: {rm['check_with_player']}" if rm["check_with_player"] else ""))
    for k, lab, eff in (("lowest_value_nodes", "lowest value", "effect_if_removed"),
                        ("best_additions", "best notables", "effect_if_added"), ("keystone_ideas", "keystone ideas", "effect")):
        if r.get(k):
            L.append(f"{lab}: " + "; ".join(f"{x['name']} ({x.get('path_cost') or x.get('removes', {}).get('points')} pts {x[eff]})" for x in r[k][:5]))
    pe = r.get("peers") or {}
    if pe.get("peer_count"):
        L.append(f"peers: {pe['peer_count']} | popular you lack: " + ", ".join(f"{x['name']} {x['peer_pct']}%" for x in pe["popular_you_lack"][:6])
                 + " | yours rare: " + ", ".join(x["name"] for x in pe["yours_rare_among_peers"][:6])
                 + " | percentiles: " + ", ".join(f"{k} p{v['percentile']}" for k, v in pe["stat_percentiles"].items()))
    if r.get("final_pob_code"):
        L.append(f"final_pob_code: {len(r['final_pob_code'])} chars, see the full report")
    if r.get("tree_version"):
        L.append(f"tree_version: {r['tree_version']} (latest {r.get('latest_tree_version')})")
        old = r.get("latest_tree_version") and r["tree_version"] != r["latest_tree_version"]
        if old and not any("tree" in w and r["tree_version"] in w for w in r.get("warnings") or []):
            L.append("WARNING: " + t("old_tree", v=r["tree_version"], latest=r["latest_tree_version"]))
    for k, lab in (("planner_before", "planner link, before"), ("planner_after", "planner link, after")):
        pl = r.get(k) or {}
        if pl.get("ok"):
            L.append(f"{lab}: {pl['url']}")
        elif pl and "points_lost" in pl:
            L.append(f"{lab}: not shown ({pl['points_lost']} points would not connect on the {pl.get('tree')} planner)")
    if path:
        L.append(f"full report: {path}")
    return "\n".join(L)


if __name__ == "__main__":
    ensure_runtime()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--build", required=True, help="PoB code, build URL, pob2:// link, .xml path, or a file holding a code")
    p.add_argument("--list-skills", action="store_true", help="only list main-skill candidates with DPS")
    p.add_argument("--main-skill", help="'group:active' id from --list-skills, or a skill name")
    p.add_argument("--diagnose", action="store_true", help="analyse only, propose no swaps")
    p.add_argument("--goal", default="balanced", choices=list(GOALS))
    p.add_argument("--boss", choices=["Boss", "Pinnacle", "Uber"], help="full boss tree: enemy set to this boss in PoB, focus single-target DPS and max hit "
                   "(unless --focus is given); for weapon-set loadouts see loadout.py")
    p.add_argument("--focus", nargs="*", help=f"metric[:weight] ... overrides --goal; metrics: {', '.join(METRICS)}")
    p.add_argument("--config", nargs="*", default=[], help="PoB config var=value matching the player's content")
    p.add_argument("--protect", nargs="*", default=[], help="allocated node ids or names never removed")
    p.add_argument("--protect-stat", nargs="*", default=[], help="lock every allocated node whose stats match these (regex, e.g. 'Movement Speed')")
    p.add_argument("--exclude-add", nargs="*", default=[], help="node ids or names never added")
    p.add_argument("--max-respec-points", type=int, default=999, help="max points removed in total (gold budget)")
    p.add_argument("--max-dps-loss", type=float, help="fraction, overrides default")
    p.add_argument("--max-ehp-loss", type=float, help="fraction, overrides default")
    p.add_argument("--allow-keystones", action="store_true")
    p.add_argument("--peers", help="file with one reference build (PoB code / URL) per line")
    p.add_argument("--max-swaps", type=int, default=5)
    p.add_argument("--tries", type=int, default=8, help="top additions tried per swap")
    p.add_argument("--radius", type=int, default=5, help="max path cost of an added notable")
    p.add_argument("--keystone-radius", type=int, default=12, help="max path cost of keystone ideas (diagnose)")
    p.add_argument("--recheck", type=int, default=40, help="top removals/additions re-evaluated after each swap")
    p.add_argument("--min-gain", type=float, default=0.002, help="min score gain to accept a swap")
    p.add_argument("--workers", type=int, default=min(8, max(1, (os.cpu_count() or 2) - 2)))
    p.add_argument("--lang", default="en", choices=["en", "zh"], help="language of human-readable text in the report")
    p.add_argument("--out", help="also write the JSON report here")
    p.add_argument("--brief", action="store_true", help="print a ~1k-token digest; the full JSON goes to --out (or a temp file)")
    p.add_argument("--no-cache", action="store_true", help="recompute even if this build + options is cached")
    a = p.parse_args()
    if a.boss:  # a boss fight: the enemy setting decides boss resistances and damage; score what wins a boss fight
        a.config = [c for c in a.config if not c.startswith("enemyIsBoss=")] + [f"enemyIsBoss={a.boss}"]
        if not a.focus:
            a.focus = ["dps:0.6", "maxhit:0.4"]
    asyncio.run(main(a))
