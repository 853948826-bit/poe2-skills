#!/usr/bin/env python3
"""PoE2 waystone mods against one build: danger, reward, search regex, waystone ranking, mod combinations.

assess --build X [--area-level 80] [--style speed|bossing|sustain]   danger + reward of every waystone mod for this build
regex  --assess A.json [--avoid-tier high] [--avoid TEXT..] [--allow TEXT..] [--min-rarity N --min-pack N --min-drop N --min-tier N]
       [--lang en|zh] [--samples waystones.txt]                       in-game search regex (<= 250 chars), checked against all mod text
rank   --build X --waystones W.txt [--style ...]                     the player's waystones, combined in PoB, ranked by reward vs risk
combo  --assess A.json [--max-mods 6] [--risk-cap 15] [--style ...]  best mod set within a max-hit loss cap, and the build gap for riskier sets
sustain --rage N --loss-per-rage PCT --regen-pct PCT [--less-recovery PCT] [--map-effect PCT] [--cost-pct PCT]
       life budget per second while Berserk drains, no hits or kills. Percent of maximum Life, not a PoB result.
--avoid-recovery marks reduced Life/ES recovery as deadly in assess/rank, or excludes it in regex without needing PoB.
Danger comes from three sources, labelled: [PoB-calculated] (map mod injected into PoB: max resistances, penetration, monster crit,
monster resistances), [PoB-derived] (formula on PoB outputs: extra damage as another type, increased monster damage, monster life,
less crit damage taken), [Experience-based] (speed, projectiles, ground effects, curses, ...; build-aware where PoB data helps).
Scenario: ordinary map monsters (not a boss) at the area level; the player's other PoB settings are kept.
"""
import argparse, asyncio, hashlib, html, json, math, re, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2pob as P  # noqa: E402

try:
    import poe2kb as kb
except ImportError:
    kb = None

DATA = Path(__file__).resolve().parent.parent / "data/waystone_mods.json"
FIELDS = ["CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "TotalEHP", "Life", "EnergyShield", "Mana", "FireResist", "ColdResist",
          "LightningResist", "ChaosResist", "CritChance", "CritMultiplier", "EvadeChance", "Armour", "Evasion", "LifeRegenRecovery",
          "EnergyShieldRegenRecovery"] + [d + "MaximumHitTaken" for d in P.DT]
STYLES = {"speed": {"pack_size": 1.0, "rarity": 0.7, "magic_rare": 0.6, "waystones": 0.5},
          "bossing": {"rarity": 1.0, "magic_rare": 0.8, "pack_size": 0.4, "waystones": 0.3},
          "sustain": {"waystones": 1.0, "pack_size": 0.5, "rarity": 0.4, "magic_rare": 0.4}}
TIERS = [("deadly", 25), ("high", 12), ("medium", 4), ("low", 0)]
MON_CRIT, MON_CRIT_BONUS = 5.0, 30.0  # PoB Data/Misc.lua monsterConstants
LANG = "en"


def L(en, zh):
    return zh if LANG == "zh" else en


NUM = r"\(?(-?\d+)(?:—(-?\d+))?\)?"


def worst(m, negative=False):
    a, b = int(m.group(1)), int(m.group(2) or m.group(1))
    return min(a, b) if negative else max(a, b)


# ---------------------------------------------------------------- mod table
REWARD = [(r"(\d+)% (?:more|increased) Pack size", "pack_size"), (r"(\d+)% more Rarity of Items", "rarity"),
          (r"(\d+)% (?:more|increased) Waystones found", "waystones"), (r"(\d+)% more Magic and Rare Monsters", "magic_rare"),
          (r"(\d+)% increased Rare Monsters", "magic_rare")]
HARDER = [(r"Monsters have (\d+)% more Effectiveness", "effectiveness"), (r"Rare Monsters have (\d+)% more chance of Monster Modifiers", "rare_mods")]


def load_table():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    out = []
    for i, (typ, lines) in enumerate(d["mods"]):
        lines = [l for l in lines if "[" not in l]
        rew, hard, danger = {}, {}, []
        for l in lines:
            for pat, k in REWARD:
                if m := re.fullmatch(pat + r".*", l):
                    rew[k] = rew.get(k, 0) + int(m.group(1)); break
            else:
                for pat, k in HARDER:
                    if m := re.fullmatch(pat, l):
                        hard[k] = int(m.group(1)); break
                else:
                    danger.append(l)
        group = re.sub(r"\(?-?\d+(?:—-?\d+)?\)?", "#", danger[0]) if danger else typ
        out.append({"id": i, "type": typ, "lines": lines, "danger": danger, "reward": rew, "harder": hard, "group": group,
                    "zh": [l for l in d["mods_zh"][i]]})
    return out, d


# ---------------------------------------------------------------- effects
def effects(lines, actual=False):
    """Danger lines -> effect specs. Catalogue lines hold ranges (worst roll used); pasted waystones hold numbers."""
    out = []
    for l in lines:
        if m := re.search(rf"Monsters deal {NUM}% of Damage as Extra (Fire|Cold|Lightning|Chaos)", l):
            out.append({"kind": "extra", "type": m.group(3), "v": worst(m)})
        elif m := re.search(rf"{NUM}% increased Monster Damage", l):
            out.append({"kind": "inc_damage", "v": worst(m)})
        elif m := re.search(rf"Monsters have {NUM}% increased Critical Hit Chance", l):
            out.append({"kind": "crit_chance", "v": worst(m)})
        elif m := re.search(rf"Monsters have \+{NUM}% Critical Damage Bonus", l):
            out.append({"kind": "crit_bonus", "v": worst(m)})
        elif m := re.search(rf"Monster Damage Penetrates {NUM}% Elemental Resistances", l):
            out.append({"kind": "pen", "v": worst(m)})
        elif m := re.search(rf"{NUM}% maximum Player Resistances", l):
            out.append({"kind": "maxres", "v": worst(m, negative=True)})
        elif m := re.search(rf"\+{NUM}% Monster Elemental Resistances", l):
            out.append({"kind": "enemy_res", "v": worst(m)})
        elif m := re.search(rf"{NUM}% more Monster Life", l):
            out.append({"kind": "monster_life", "v": worst(m)})
        elif m := re.search(rf"Monsters gain {NUM}% of maximum Life as Extra maximum Energy Shield", l):
            out.append({"kind": "monster_life", "v": worst(m)})
        elif m := re.search(rf"Monsters take {NUM}% reduced Extra Damage from Critical Hits", l):
            out.append({"kind": "crit_taken", "v": worst(m)})
        else:
            out.append({"kind": "experience", "text": l})
    return out


EXPERIENCE = [  # (text, base tier, reason, build check -> raised tier)
    ("increased Attack, Cast and Movement Speed", "high", "faster monsters: less time to react, more hits per second", None),
    ("additional Projectiles", "medium", "projectile monsters hit far more often, worst with low max hit", None),
    ("increased Area of Effect", "medium", "bigger monster skills are harder to dodge", None),
    ("Accuracy Rating", "low", "monsters hit an evasive character more often", ("EvadeChance", 30, "high")),
    ("Break Armour", "low", "armour is broken faster", ("Armour", 5000, "medium")),
    ("Poison on Hit", "low", "poison is chaos damage over time", ("ChaosResist", -1, "medium")),
    ("Bleeding on Hit", "low", "bleeding is physical damage over time; moving makes it worse", None),
    ("Elemental Ailment Application", "medium", "more freezes, shocks and ignites on you", None),
    ("patches of Ignited Ground", "medium", "burning ground", None),
    ("patches of Chilled Ground", "medium", "chilled ground slows you", None),
    ("patches of Shocked Ground", "medium", "shocked ground makes you take more damage", None),
    ("Stun Buildup", "medium", "you get stunned more often", None),
    ("Cursed with Elemental Weakness", "medium", "periodic curse lowers your elemental resistances", None),
    ("Cursed with Enfeeble", "medium", "periodic curse lowers your damage", None),
    ("Cursed with Temporal Chains", "medium", "periodic curse slows you", None),
    ("reduced Flask Charges", "low", "fewer flask uses; serious if the build relies on flasks", None),
    ("less Recovery Rate of Life and Energy Shield", "medium", "regeneration, leech and flasks recover less", None),
    ("less Cooldown Recovery Rate", "low", "cooldown skills are up less often", None),
    ("Monsters are Armoured", "low", "physical hits deal less", None),
    ("Monsters are Evasive", "low", "attacks miss more", None),
    ("less effect of Curses on Monsters", "low", "your curses are weaker", None),
    ("Ailment Threshold", "low", "your ailments and stuns apply less", None),
    ("Rare Monsters have 1 additional Modifiers", "medium", "rare monsters are stronger", None),
]
RANK = {"low": 0, "medium": 1, "high": 2, "deadly": 3}


RECOVERY = "less Recovery Rate of Life and Energy Shield"


def sustain(a):
    """Percentages of maximum Life per second. No rounding of the input mod or client simulation."""
    vals = (a.rage, a.loss_per_rage, a.regen_pct, a.less_recovery, a.map_effect, a.cost_pct)
    if not all(math.isfinite(v) and 0 <= v <= 100000 for v in vals) or a.less_recovery > 100:
        raise SystemExit("Use non-negative finite values and 0-100 for --less-recovery")
    less = min(100, a.less_recovery * (1 + a.map_effect / 100))
    factor = 1 - less / 100
    drain = a.rage * a.loss_per_rage
    expense = drain + a.cost_pct
    net = a.regen_pct * factor - expense
    return {"unit": "% max life/s", "less_pct": round(less, 5), "rage_drain": round(drain, 5),
            "regen_after": round(a.regen_pct * factor, 5), "cost": a.cost_pct, "net": round(net, 5),
            "break_even_regen_before": round(expense / factor, 5) if factor else (None if expense else 0),
            "note": L("Model only. No incoming hits, leech, kills or flasks. Apply map effect once.",
                      "仅估算盛怒扣血期，无受击、偷取、击杀或药剂。已知最终总降时不要再加地图效果。")}


def experience(text, st, avoid_recovery=False):
    if avoid_recovery and RECOVERY.lower() in text.lower():
        return "deadly", L("excluded by player: less recovery", "玩家指定避开生命和能量护盾总回复速度总降")
    for key, tier, why, chk in EXPERIENCE:
        if key.lower() in text.lower():
            if chk:
                stat, thr, up = chk
                v = P.num(st, stat)
                if (thr < 0 and v < 0) or (thr >= 0 and v >= thr):
                    return up, f"{why} (this build: {stat} {v:g})"
            return tier, why
    return "medium", "not modelled: ask the player"


# ---------------------------------------------------------------- PoB
def with_custom(xml, lines):
    """Add a custom modifier block to the active config set of a PoB build XML."""
    block = '<CustomModifierBlock title="map mods" enabled="true">' + html.escape("\n".join(lines)) + "</CustomModifierBlock>"
    m = re.search(r'<Config activeConfigSet="(\d+)">', xml)
    sid = m.group(1) if m else "1"
    i = xml.find(f'<ConfigSet id="{sid}"')
    j = xml.find("</ConfigSet>", i) if i >= 0 else -1
    return xml[:j] + block + xml[j:] if j >= 0 else xml


BOSS_RES = {"None": 0, "Boss": 30, "Pinnacle": 50, "Uber": 50}  # PoB enemyIsBoss tooltip: added enemy elemental resistance


async def scenario(b, state, area_level, sets=(), custom=(), boss="None"):
    await b.restore(with_custom(state, custom) if custom else state)
    for k, v in (("enemyIsBoss", boss), ("enemyLevel", area_level), ("resistancePenalty", -60), *sets):
        await b.call("set_config", {"var": k, "value": v})
    return (await b.call("get_stats", {"fields": FIELDS}))["stats"]


def valid(st):
    return P.num(st, "TotalEHP") > 0 and all(P.num(st, t + "MaximumHitTaken") >= 0 for t in P.DT)


async def base_scenario(b, state, area_level):
    """Ordinary map monsters; if PoB returns invalid numbers for this build (seen on a life-1 ES build: EHP 0, negative max hits),
    fall back to the enemy setting saved in the build."""
    st = await scenario(b, state, area_level)
    if valid(st):
        return st, {"boss": "None", "fallback": False}
    await b.restore(state)
    own = (await b.call("get_config"))["config"].get("enemyIsBoss", "Pinnacle")
    st = await scenario(b, state, area_level, boss=own)
    return st, {"boss": own, "fallback": True, "why": "PoB gives invalid EHP / max hit for this build against non-boss monsters"}


def pob_inputs(effs, boss="None"):
    sets, custom, crit = [], [], {}
    for e in effs:
        if e["kind"] == "pen":
            sets += [(f"enemy{t}Pen", e["v"]) for t in ("Fire", "Cold", "Lightning")]
        elif e["kind"] == "maxres":
            custom.append(f"{e['v']}% to all maximum Resistances")
        elif e["kind"] == "enemy_res":
            sets += [(f"enemy{t}Resist", min(75, BOSS_RES.get(boss, 0) + e["v"])) for t in ("Fire", "Cold", "Lightning")]
        elif e["kind"] in ("crit_chance", "crit_bonus"):
            crit[e["kind"]] = crit.get(e["kind"], 0) + e["v"]
    if crit:
        sets.append(("enemyCritChance", MON_CRIT * (1 + crit.get("crit_chance", 0) / 100)))
        sets.append(("enemyCritDamage", MON_CRIT_BONUS + crit.get("crit_bonus", 0)))
    return sets, custom


MIN_MEANINGFUL_DPS = 1000  # as in poe2-passive-optimize: below this the main skill in PoB is not the damage skill


async def pick_main_skill(b, want):
    """Set the player's main damage skill ('Comet' or 'group:active'); returns (picked name or None, candidate names)."""
    cands = (await b.call("list_main_skills"))["skills"]
    g, _, act = (want or "").partition(":")
    pick = None
    if want and g.isdigit():
        pick = next((c for c in cands if c["group"] == int(g) and c["activeSkill"] == int(act or 1)), None)
    elif want:
        pick = next((c for c in cands if want.lower() in c["name"].lower()), None)
    if pick:
        await b.call("set_main_skill", {"index": pick["group"], "activeSkill": pick["activeSkill"]})
    return (pick["name"] if pick else None), [f'{c["group"]}:{c["activeSkill"]} {c["name"]}' for c in cands][:12]


def max_hits(st):
    return {t: P.num(st, t + "MaximumHitTaken") for t in P.DT}


def derived(mh, effs, st):
    """Apply formula effects on max hit per type and on clear speed. Damage of several types drains one pool, so a hit of
    type t with extra share p of type e kills at H with H/MH_t + p*H/MH_e = 1 (armour treated as linear)."""
    mh = dict(mh)
    extra = {}
    inc, life, crit_taken = 0.0, 0.0, 0.0
    for e in effs:
        if e["kind"] == "extra":
            extra[e["type"]] = extra.get(e["type"], 0) + e["v"] / 100
        elif e["kind"] == "inc_damage":
            inc += e["v"] / 100
        elif e["kind"] == "monster_life":
            life += e["v"] / 100
        elif e["kind"] == "crit_taken":
            crit_taken += e["v"] / 100
    out = {}
    for t, v in mh.items():
        if not v:
            out[t] = 0.0  # immune
            continue
        inv = 1 / v + sum(p / mh[e] for e, p in extra.items() if mh.get(e))
        out[t] = (1 / inv) / (1 + inc)
    c, m = min(1.0, P.num(st, "CritChance") / 100), max(1.0, P.num(st, "CritMultiplier"))
    crit_factor = (1 - c + c * (1 + (m - 1) * (1 - crit_taken))) / (1 - c + c * m) if crit_taken else 1.0
    return out, (1 / (1 + life)) * crit_factor


def lowest(mh):
    vals = [(v, t) for t, v in mh.items() if v]  # 0 = immune (e.g. chaos with Chaos Inoculation)
    return min(vals) if vals else (0.0, None)


def tier_of(loss_pct):
    return next(name for name, thr in TIERS if loss_pct >= thr)


async def measure(b, state, area_level, effs, base, boss="None"):
    """Danger of a set of effects against the baseline scenario stats."""
    sets, custom = pob_inputs(effs, boss)
    st = await scenario(b, state, area_level, sets, custom, boss) if (sets or custom) else base
    mh, clear = derived(max_hits(st), effs, st)
    b_mh = max_hits(base)
    b_low, _ = lowest(b_mh)
    a_low, a_type = lowest(mh)
    per_type = {t: 1 - mh[t] / v for t, v in b_mh.items() if v and mh.get(t)}
    t_worst = max(per_type, key=per_type.get) if per_type else None
    dps0, dps1 = P.dps(base), P.dps(st) * clear
    return {"max_hit_loss_pct": round((1 - a_low / b_low) * 100, 2) if b_low else 0.0, "weakest_type": a_type,
            "type_loss_pct": round(per_type[t_worst] * 100, 2) if t_worst else 0.0, "type_hit": t_worst,
            "ehp_loss_pct": round((1 - P.num(st, "TotalEHP") / P.num(base, "TotalEHP")) * 100, 2) if P.num(base, "TotalEHP") else 0.0,
            "clear_loss_pct": round((1 - dps1 / dps0) * 100, 2) if dps0 else 0.0, "lowest_max_hit": round(a_low)}


def source_of(effs):
    kinds = {e["kind"] for e in effs}
    if kinds & {"pen", "maxres", "enemy_res", "crit_chance", "crit_bonus"}:
        return "PoB-calculated"
    if kinds - {"experience"}:
        return "PoB-derived"
    return "Experience-based"


def reward_score(rew, style):
    w = STYLES[style]
    return round(sum(w.get(k, 0) * v for k, v in rew.items()), 2)


async def run_assess(a):
    from poe2pob import load_build
    table, meta = load_table()
    pool = P.Pool(a.workers)
    try:
        b0 = pool.ws[0]
        await b0.start()
        await load_build(b0, P.normalize_source(a.build), "maps")
        picked, skills = await pick_main_skill(b0, a.main_skill) if a.main_skill else (None, None)
        state = await b0.snapshot()
        build_id = hashlib.sha256(state.encode()).hexdigest()[:12]
        base, scen = await base_scenario(b0, state, a.area_level)
        if P.dps(base) < MIN_MEANINGFUL_DPS:
            cands = (await b0.call("list_main_skills"))["skills"]
            cur = next((c["name"] for c in cands if c.get("isMain")), "?")
            scen["main_skill_warning"] = {"dps": round(P.dps(base)), "current": cur,
                                          "skills": [f'{c["group"]}:{c["activeSkill"]} {c["name"]}' for c in cands][:12],
                                          "msg": L(f"PoB shows very low DPS for the main skill ({cur}): it is not the damage skill, or PoB cannot model it; "
                                                   "clear-speed numbers are unreliable (danger numbers are not affected). Ask the player; pass --main-skill if another skill deals the damage",
                                                   f"PoB 给主技能（{cur}）算出的 DPS 很低：要么它不是输出技能，要么 PoB 算不了这个技能；"
                                                   "清怪速度数字不可靠（危险程度不受影响）。请问玩家；如果输出靠别的技能，用 --main-skill 指定")}
        scen["main_skill"] = picked

        async def job(b, mod):
            effs = effects(mod["danger"])
            r = await measure(b, state, a.area_level, effs, base, scen["boss"])
            exp = [e for e in effs if e["kind"] == "experience"]
            tier = tier_of(max(r["max_hit_loss_pct"], r["ehp_loss_pct"]))
            notes = []
            for e in exp:
                t, why = experience(e["text"], base, a.avoid_recovery)
                notes.append(why)
                tier = max(tier, t, key=RANK.get)
            if mod["harder"].get("effectiveness"):
                notes.append(f"monsters {mod['harder']['effectiveness']}% more effective (not modelled)")
            return {"id": mod["id"], "type": mod["type"], "group": mod["group"], "danger": mod["danger"], "zh": mod["zh"][: len(mod["danger"])],
                    "source": source_of(effs), **r, "tier": tier, "clear": "slower" if r["clear_loss_pct"] >= 8 else "-",
                    "notes": notes, "reward": mod["reward"], "reward_score": reward_score(mod["reward"], a.style)}

        loaded = set()  # workers other than b0 load the build once

        async def job2(b, mod):
            if id(b) not in loaded and b is not b0:
                await load_build(b, P.normalize_source(a.build), "maps")
                if a.main_skill:
                    await pick_main_skill(b, a.main_skill)
            loaded.add(id(b))
            return await job(b, mod)
        rows = [r for r in await pool.map_strict(table, job2) if "error" not in r]
    finally:
        await pool.close()
    groups = {}
    sev = lambda r: (RANK[r["tier"]], max(r["max_hit_loss_pct"], r["ehp_loss_pct"], r["type_loss_pct"]), r["clear_loss_pct"])
    for r in rows:  # worst tier of each mod family
        g = groups.setdefault(r["group"], r)
        if sev(r) > sev(g):
            groups[r["group"]] = r
    b_low, b_type = lowest(max_hits(base))
    return {"build_id": build_id, "area_level": a.area_level, "style": a.style, "table_version": meta["game_version"], "table_read": meta["read"],
            "tier_rule": "deadly >= 25%, high >= 12%, medium >= 4% loss of the lowest max hit or EHP; experience rules can raise a tier",
            "scenario": scen,
            "baseline": {"lowest_max_hit": round(b_low), "weakest_type": b_type, "ehp": round(P.num(base, "TotalEHP")), "dps": round(P.dps(base)),
                         "max_hits": {k: round(v) for k, v in max_hits(base).items()}, "evade": P.num(base, "EvadeChance"),
                         "armour": P.num(base, "Armour"), "chaos_res": P.num(base, "ChaosResist")},
            "mods": rows, "families": sorted(groups.values(), key=lambda r: (-RANK[r["tier"]], -r["max_hit_loss_pct"]))}


# ---------------------------------------------------------------- regex
RANGE = re.compile(r"\(?(-?\d+)(?:—(-?\d+))?\)?")


def template(line):
    """In-game text shows rolled numbers, never the table's ranges: keep only the fixed words."""
    return RANGE.sub("#", line).lower()


def instances(line):
    """Game-like texts of a table line: each range at its low and high roll."""
    lows = RANGE.sub(lambda m: m.group(1), line)
    highs = RANGE.sub(lambda m: m.group(2) or m.group(1), line)
    return {lows.lower(), highs.lower()}


def pieces(t):
    return [x for x in re.split(r"[#\d]+", t) if x.strip()]


def shortest_keys(targets, others, max_len=14):
    """Greedy set cover over templates: substrings inside the fixed words of target lines (no digits, so any roll matches)
    that appear in no other line."""
    left = set(range(len(targets)))
    keys = []
    while left:
        best = None
        for i in left:
            for piece in pieces(targets[i]):
                for n in range(2, min(max_len, len(piece)) + 1):
                    for k in range(len(piece) - n + 1):
                        s = piece[k:k + n]
                        if s != s.strip() and len(s.strip()) < 2 or any(ch in s for ch in '"\\') or any(s in o for o in others):
                            continue
                        cover = {j for j in left if s in targets[j]}
                        score = (len(cover) / len(s), -len(s))
                        if best is None or score > best[0]:
                            best = (score, s, cover)
        if not best:
            raise SystemExit(f"no unique text for: {targets[next(iter(left))]}")
        keys.append(best[1]); left -= best[2]
    return keys


def number_at_least(n):
    """Regex for an integer >= n (1..999), in the style of the game's search."""
    if n <= 0:
        return r"\d+"
    s = str(n)
    parts = []
    if len(s) == 1:
        parts.append(f"[{n}-9]" if n < 9 else "9")
        parts.append(r"\d\d+")
    elif len(s) == 2:
        t, u = int(s[0]), int(s[1])
        if u == 0:
            parts.append(f"[{t}-9]." if t < 9 else "9.")
        else:
            parts.append(f"{t}[{u}-9]")
            if t < 9:
                parts.append(f"[{t + 1}-9]." if t + 1 < 9 else "9.")
        parts.append(r"\d..")
    else:
        h, t, u = int(s[0]), int(s[1]), int(s[2])
        parts.append(f"{h}{t}[{u}-9]")
        if t < 9:
            parts.append(f"{h}[{t + 1}-9].")
        if h < 9:
            parts.append(f"[{h + 1}-9]..")
    return "(" + "|".join(parts) + ")"


PROPS = {"rarity": "item rarity", "pack": "monster pack size", "drop": "waystone drop chance"}


def run_regex(a):
    table, _ = load_table()
    rep = json.loads(Path(a.assess).read_text()) if a.assess else {"families": []}
    sample_text = Path(a.samples).read_text(encoding="utf-8") if a.samples else ""
    zh = a.lang == "zh"
    fam_tier = {f["group"]: f["tier"] for f in rep["families"]}
    avoid = {g for g, t in fam_tier.items() if RANK[t] >= RANK[a.avoid_tier]}
    text_of = lambda m: (m["zh"][: len(m["danger"])] if zh else m["danger"])
    for t in a.avoid or []:
        avoid |= {m["group"] for m in table if t.lower() in " ".join(m["danger"] + m["zh"]).lower()}
    for t in a.allow or []:
        avoid -= {m["group"] for m in table if t.lower() in " ".join(m["danger"] + m["zh"]).lower()}
    if a.avoid_recovery:
        banned = {m["group"] for m in table if RECOVERY in m["group"]}
        if not banned:
            sys.exit("Recovery modifier missing from table")
        avoid |= banned
    tgt_lines = [l for m in table if m["group"] in avoid for l in text_of(m)]
    oth_lines = [l for m in table for l in (m["zh"] if zh else m["lines"]) if l not in tgt_lines]
    sample_lines = [l.strip() for l in sample_text.splitlines() if l.strip() and not l.startswith("#")]
    targets = sorted({template(l) for l in tgt_lines})
    others = sorted({template(l) for l in oth_lines + sample_lines} - set(targets))  # sample lines of avoided families count as targets
    # Preserve a recognisable phrase even when a shorter substring fits the current table.
    recovery = "生命和能量护盾" if zh else RECOVERY.lower()
    keys = [recovery] if any(recovery in t for t in targets) else []
    pending = [t for t in targets if recovery not in t]
    if pending:
        keys += shortest_keys(pending, others)
    groups = ['"!' + "|".join(keys) + '"'] if keys else []
    for k, label in PROPS.items():
        v = getattr(a, "min_" + k)
        if v:
            groups.append(f'"{label}.*{number_at_least(v)}%"')
    if a.min_tier:
        groups.append('"tier (' + "|".join(str(t) for t in range(a.min_tier, 17)) + r')\)"')
    rx = " ".join(groups)
    # verification on game-like text (concrete rolls): every avoided line is excluded, nothing else is
    ex = re.compile("|".join(re.escape(k) for k in keys), re.I) if keys else None
    tgt_inst = {x for l in tgt_lines for x in instances(l)}
    tset = set(targets)
    tgt_inst |= {l.lower() for l in sample_lines if template(l) in tset}
    oth_inst = {x for l in oth_lines for x in instances(l)} | {l.lower() for l in sample_lines if template(l) not in tset}
    oth_inst -= tgt_inst
    false_hits = sorted(o for o in oth_inst if ex and ex.search(o))
    misses = sorted(t for t in tgt_inst if not (ex and ex.search(t)))
    sample_report = []
    for block in [b for b in re.split(r"\n\s*={3,}\s*\n", "\n" + sample_text + "\n") if b.strip()]:
        lines = [l for l in block.strip().splitlines() if l.strip() and not l.startswith("#")]
        if lines:
            hit = [l for l in lines if ex and ex.search(l)]
            sample_report.append({"waystone": next((l for l in lines if "waystone" in l.lower() and "class" not in l.lower()), lines[0])[:60],
                                  "excluded_by": hit[:2]})
    return {"lang": a.lang, "regex": rx, "length": len(rx), "fits": len(rx) <= 250, "avoided_families": sorted(avoid), "keys": keys,
            "verify": {"false_hits": false_hits[:5], "misses": misses[:5], "ok": not false_hits and not misses,
                       "checked_lines": len(tgt_inst) + len(oth_inst)},
            "samples": sample_report, "granularity": L("whole mod families are excluded (any roll), as the game shows numbers, not tiers",
                                                       "按词缀家族整体排除（任何数值），因为游戏里显示的是具体数值而不是档位"),
            "note": L("test it once in your waystone stash tab; client text can differ from the table", "请先在引路石仓库里试一次；客户端文本可能和数据表不同")}


# ---------------------------------------------------------------- rank / combo
def parse_waystones(text):
    out = []
    for block in [b for b in re.split(r"\n\s*={3,}\s*\n", "\n" + text + "\n") if "Waystone" in b]:
        lines = [l.strip() for l in block.splitlines() if l.strip()]
        name = next((l for l in lines if "Waystone" in l and "Item Class" not in l), lines[0])
        rew = {}
        for l in lines:
            for lab, k in (("Item Rarity", "rarity"), ("Monster Pack Size", "pack_size"), ("Waystone Drop Chance", "waystones"),
                           ("Magic Monsters", "magic_rare"), ("Rare Monsters", "magic_rare")):
                if m := re.match(rf"{lab}:\s*\+?(\d+)%", l):
                    rew[k] = rew.get(k, 0) + int(m.group(1))
        out.append({"name": name, "lines": lines, "reward": rew})
    return out


async def run_rank(a):
    from poe2pob import load_build
    text = Path(a.waystones).read_text(encoding="utf-8")
    if "引路石" in text:
        sys.exit("rank needs English waystones. For Chinese use regex --avoid-recovery --lang zh --samples FILE")
    ws = parse_waystones(text)
    if not ws:
        sys.exit("No English waystones found")
    pool = P.Pool(1)
    try:
        b = pool.ws[0]
        await b.start()
        await load_build(b, P.normalize_source(a.build), "maps")
        if a.main_skill:
            await pick_main_skill(b, a.main_skill)
        state = await b.snapshot()
        base, scen = await base_scenario(b, state, a.area_level)
        res = []
        for w in ws:
            effs = [e for e in effects(w["lines"]) if e["kind"] != "experience" or any(k.lower() in e["text"].lower() for k, *_ in EXPERIENCE)]
            r = await measure(b, state, a.area_level, effs, base, scen["boss"])
            exp = [experience(e["text"], base, a.avoid_recovery) for e in effs if e["kind"] == "experience"]
            tier = max([tier_of(max(r["max_hit_loss_pct"], r["ehp_loss_pct"]))] + [t for t, _ in exp], key=RANK.get)
            sc = reward_score(w["reward"], a.style)
            res.append({"name": w["name"], **r, "tier": tier, "experience": [why for _, why in exp], "reward": w["reward"], "reward_score": sc,
                        "value": round(sc / (1 + max(r["max_hit_loss_pct"], 0) / 25), 2)})
    finally:
        await pool.close()
    order = sorted(res, key=lambda x: (x["tier"] == "deadly", -x["value"]))
    return {"style": a.style, "scenario": scen, "waystones": order}


def run_combo(a):
    rep = json.loads(Path(a.assess).read_text())
    risk = lambda r: max(r["max_hit_loss_pct"], r["ehp_loss_pct"]) / 100
    cand = [r for r in rep["families"] if r["reward_score"] > 0 and r["tier"] != "deadly"]
    fam = [r for r in cand if RANK[r["tier"]] <= RANK[a.max_tier]]
    pre = [r for r in fam if r["type"] == "Prefix"]
    suf = [r for r in fam if r["type"] == "Suffix"]
    best = []
    # additive estimate in log space of the lowest max hit; exact recheck is left to `rank` on a real waystone
    def search(pool):
        beam = [((), 0.0, 0.0)]
        for r in sorted(pool, key=lambda r: -r["reward_score"]):
            nxt = list(beam)
            for picks, loss, score in beam:
                if len(picks) >= a.max_mods or sum(1 for p in picks if p["type"] == r["type"]) >= a.max_mods // 2:
                    continue
                nxt.append((picks + (r,), 1 - (1 - loss) * (1 - risk(r)), score + r["reward_score"]))
            beam = sorted(nxt, key=lambda x: -x[2])[:300]
        return beam
    beam = search(fam)
    within = [x for x in beam if x[1] * 100 <= a.risk_cap]
    top = max(within, key=lambda x: x[2]) if within else None
    greedy = max(search(cand), key=lambda x: x[2])  # the richest set if the player accepts high-tier mods
    gap = None
    if greedy[1] * 100 > a.risk_cap:
        need = (1 - a.risk_cap / 100) / (1 - greedy[1]) - 1  # max hit must grow by this to keep the loss within the cap
        gap = {"set": [r["danger"][0] for r in greedy[0]], "est_max_hit_loss_pct": round(greedy[1] * 100, 1),
               "max_hit_increase_needed_pct": round(need * 100, 1), "reward_score": round(greedy[2], 2),
               "not_quantified": [r["danger"][0] for r in greedy[0] if r["source"] == "Experience-based" and RANK[r["tier"]] >= RANK["medium"]],
               "how": L("raise max hit: run poe2-passive-optimize (focus: survive) and poe2-budget-upgrade weights for max hit / resistances",
                        "提高最大受击：用 poe2-passive-optimize（目标：生存）和 poe2-budget-upgrade 的属性价值，优先最大受击/抗性")}
    pick = lambda x: None if not x else {"mods": [{"type": r["type"], "mod": r["danger"][0], "tier": r["tier"], "reward": r["reward"]} for r in x[0]],
                                         "est_max_hit_loss_pct": round(x[1] * 100, 1), "reward_score": round(x[2], 2)}
    return {"risk_cap_pct": a.risk_cap, "max_tier": a.max_tier, "style": rep["style"], "best_within_cap": pick(top), "richest_set": pick(greedy), "build_gap": gap,
            "note": L("losses are multiplied (log-additive estimate); confirm a real waystone with `rank`", "损失按乘法叠加估算；真实地图石请用 rank 精算")}


# ---------------------------------------------------------------- output
def brief(cmd, r):
    out = []
    if cmd == "sustain":
        return (L("Net life/s ", "每秒净生命 ") + f"{r['net']:+g}% | "
                + L("required pre-map regen ", "图外打平所需秒回 ") +
                (str(r["break_even_regen_before"])+"%" if r["break_even_regen_before"] is not None else L("impossible", "无法靠持续再生打平"))
                + "\n" + r["note"])
    if cmd == "assess":
        b = r["baseline"]
        sc = r["scenario"]
        who = L("map monsters", "地图普通怪") if not sc["fallback"] else L(f"the build's own enemy setting ({sc['boss']}): PoB is invalid against non-boss monsters for this build",
                                                                       f"构筑自带的敌人设定（{sc['boss']}）：PoB 对这个构筑算非 Boss 怪会得出无效数值")
        out.append(f"{L('scenario', '场景')}: {who}, {L('area level', '区域等级')} {r['area_level']} | {L('lowest max hit', '最低最大受击')} {b['lowest_max_hit']} ({b['weakest_type']}) "
                   f"| EHP {b['ehp']} | DPS {b['dps']} | {L('mod table', '词缀表')} {r['table_version'].split(' ')[0]} ({r['table_read']})")
        if sc.get("main_skill_warning"):
            w = sc["main_skill_warning"]
            out.append(f"!! {w['msg']} (DPS {w['dps']}): {', '.join(w['skills'][:8])}")
        for f in r["families"]:
            name = (f["zh"][0] if LANG == "zh" and f["zh"] else f["danger"][0]) if f["danger"] else f["group"]
            th = f" ({f['type_hit']} -{f['type_loss_pct']}%)" if f["type_loss_pct"] > f["max_hit_loss_pct"] + 0.5 else ""
            out.append(f"  [{f['tier']}] {name} | {L('lowest max hit', '最低最大受击')} -{f['max_hit_loss_pct']}%{th} EHP -{f['ehp_loss_pct']}% {L('clear', '清怪')} -{f['clear_loss_pct']}% "
                       f"| {f['source']} | {L('reward', '收益')} {f['reward']}" + (f" | {'; '.join(f['notes'])}" if f["notes"] else ""))
    elif cmd == "regex":
        out.append(r["regex"])
        out.append(f"{L('length', '长度')} {r['length']}/250 | {L('avoided families', '排除词缀家族')} {len(r['avoided_families'])} | {L('check', '校验')} {r['verify']['checked_lines']} {L('lines', '行')} "
                   + (L("ok", "通过") if r["verify"]["ok"] else f"{L('false hits', '误伤')} {r['verify']['false_hits']} {L('misses', '漏掉')} {r['verify']['misses']}"))
        out.append(r["granularity"])
        for s in r["samples"]:
            out.append(f"  {s['waystone']}: " + (L("excluded by ", "会被排除：") + " / ".join(s["excluded_by"]) if s["excluded_by"] else L("kept", "会保留")))
        out.append(r["note"])
    elif cmd == "rank":
        for i, w in enumerate(r["waystones"], 1):
            out.append(f"{i}. {w['name']} | [{w['tier']}] {L('max hit', '最大受击')} -{w['max_hit_loss_pct']}% | {L('reward', '收益')} {w['reward']} -> {w['reward_score']} | {L('value', '性价比')} {w['value']}"
                       + (f" | {'; '.join(w['experience'])}" if w["experience"] else ""))
    elif cmd == "combo":
        for k in ("best_within_cap", "richest_set"):
            s = r[k]
            if s:
                out.append(f"{L(k.replace('_', ' '), {'best_within_cap': '上限内最佳', 'richest_set': '收益最高'}[k])}: {L('max hit', '最大受击')} -{s['est_max_hit_loss_pct']}% | {L('reward', '收益')} {s['reward_score']}")
                out += [f"   {m['type']}: {m['mod']} [{m['tier']}]" for m in s["mods"]]
        if r["build_gap"]:
            g = r["build_gap"]
            out.append(f"{L('to run the richest set within the cap, max hit / EHP must grow', '要在上限内跑收益最高的组合，最大受击/EHP 需提高')} {g['max_hit_increase_needed_pct']}%: {g['how']}")
            if g["not_quantified"]:
                out.append(L("risks PoB cannot measure in that set (ask the player): ", "该组合里 PoB 算不了的风险（问玩家能否接受）: ") + "; ".join(g["not_quantified"]))
        out.append(r["note"])
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["assess", "regex", "rank", "combo", "sustain"])
    p.add_argument("--build"); p.add_argument("--main-skill", help="the player's main damage skill: name or group:active")
    p.add_argument("--area-level", type=int, default=80); p.add_argument("--style", default="speed", choices=list(STYLES))
    p.add_argument("--assess"); p.add_argument("--avoid-tier", default="high", choices=list(RANK)); p.add_argument("--avoid", nargs="*"); p.add_argument("--allow", nargs="*")
    p.add_argument("--min-rarity", type=int, default=0); p.add_argument("--min-pack", type=int, default=0); p.add_argument("--min-drop", type=int, default=0)
    p.add_argument("--min-tier", type=int, default=0); p.add_argument("--samples"); p.add_argument("--waystones")
    p.add_argument("--max-mods", type=int, default=6); p.add_argument("--risk-cap", type=float, default=15.0)
    p.add_argument("--max-tier", default="medium", choices=["low", "medium", "high"], help="combo: highest danger tier allowed in the safe set")
    p.add_argument("--workers", type=int, default=6); p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--brief", action="store_true"); p.add_argument("--no-cache", action="store_true"); p.add_argument("--out")
    p.add_argument("--avoid-recovery", action="store_true")
    p.add_argument("--rage", type=int)
    p.add_argument("--loss-per-rage", type=float)
    p.add_argument("--regen-pct", type=float)
    p.add_argument("--less-recovery", type=float, default=0)
    p.add_argument("--map-effect", type=float, default=0)
    p.add_argument("--cost-pct", type=float, default=0)
    a = p.parse_args()
    LANG = a.lang
    if a.cmd == "sustain":
        if any(v is None for v in (a.rage, a.loss_per_rage, a.regen_pct)):
            p.error("sustain needs --rage, --loss-per-rage and --regen-pct")
        if a.avoid_recovery:
            p.error("Use --avoid-recovery with assess, rank or regex")
        r = sustain(a)
        text = json.dumps(r, ensure_ascii=False, indent=1)
        if a.out:
            P.user_path(a.out).write_text(text, encoding="utf-8")
        print(brief(a.cmd, r) if a.brief else text)
        return
    if any(x is not None for x in (a.rage, a.loss_per_rage, a.regen_pct)) or a.less_recovery or a.map_effect or a.cost_pct:
        p.error("Life budget options require sustain")
    if a.cmd == "combo" and a.avoid_recovery:
        p.error("Use assess --avoid-recovery before combo")
    need = {"assess": ["build"], "rank": ["build", "waystones"],
            "regex": [] if a.avoid_recovery else ["assess"], "combo": ["assess"]}[a.cmd]
    if any(not getattr(a, n) for n in need):
        sys.exit(f"{a.cmd} needs --" + " --".join(need))
    t0 = time.time()
    if a.cmd in ("assess", "rank"):
        a.build = P.normalize_source(a.build)
        key = P.cache_key(a, a.build, P.user_path(a.waystones).read_text() if a.waystones else "")
        hit = kb.cache_get(key) if kb and not a.no_cache else None
        r = {**hit, "cache": "hit"} if hit else asyncio.run(run_assess(a) if a.cmd == "assess" else run_rank(a))
        if kb and not hit:
            kb.add("result", r.get("build_id"), f"maps {a.cmd}", brief(a.cmd, r)[:2000], data=r, key=key)
    else:
        r = run_regex(a) if a.cmd == "regex" else run_combo(a)
    r.setdefault("seconds", round(time.time() - t0, 1))
    text = json.dumps(r, ensure_ascii=False, indent=1)
    path = P.user_path(a.out) if a.out else (Path(tempfile.gettempdir()) / f"poe2_maps_{a.cmd}_{int(time.time())}.json" if a.brief else None)
    if path:
        path.write_text(text)
    print(brief(a.cmd, r) + (f"\nfull report: {path}" if path else "") if a.brief else text)


if __name__ == "__main__":
    if sys.argv[1:2] and sys.argv[1] in ("assess", "rank"):
        P.ensure_runtime(__file__)
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
