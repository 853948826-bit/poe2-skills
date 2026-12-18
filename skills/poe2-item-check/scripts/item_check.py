#!/usr/bin/env python3
"""PoE2 item check with the player: what a copied item does for this build, how good its mods are, and how to price it.

assess --build B --item FILE [--slot S]      swap the item into the slot it fits in PoB (both ring slots, both weapon sets)
                                             and report DPS / EHP / max hit / life / ES / resistances, gaps opened or closed,
                                             the current item's mods that would be lost, mods PoB cannot value; plus tiers
tiers --item FILE                            tier of every mod on this base (T1 = best) and the open prefix / suffix slots
sell --item FILE --league L [--listings FILE --rates divine=351 chaos=34 --farm-rate X]
                                             (full edition) the mods that carry the value, a trade search the player opens
                                             (link + the same filters as a checklist), and with the player's pasted comparable
                                             listings: a price, a quick-sale price, and whether listing beats salvaging
The item text is what the game copies: Ctrl+C, or Ctrl+Alt+C to include tiers. Nothing is sent anywhere.
"""
import argparse, asyncio, collections, json, re, statistics, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poe2item as I  # noqa: E402
import poe2mods as MD  # noqa: E402

LANG = "en"
FIELDS = ["Life", "EnergyShield", "Mana", "TotalEHP", "CombinedDPS", "TotalDPS", "Minion.CombinedDPS", "MissingFireResist", "MissingColdResist", "MissingLightningResist", "FireResist", "ColdResist",
          "LightningResist", "ChaosResist", "Str", "Dex", "Int", "ReqStr", "ReqDex", "ReqInt", "Spirit", "SpiritUnreserved",
          "EffectiveMovementSpeedMod"] + [d + "MaximumHitTaken" for d in ("Physical", "Fire", "Cold", "Lightning", "Chaos")]
POB_BLIND = re.compile(r"Flask|Charm|Movement Speed|Rarity|Quantity|Light Radius|Experience|Sprint|Dodge Roll|Stun|Ailment Threshold", re.I)
ZH = {"Fire": "火抗", "Cold": "冰抗", "Lightning": "电抗", "Str": "力量", "Dex": "敏捷", "Int": "智力", "Spirit": "精魂"}
SELL = dict(undercut=0.02, trap_ratio=0.3, stale_days=7, min_listings=4, minutes=3.0)


def L(en, zh):
    return zh if LANG == "zh" else en


# ---------------------------------------------------------------- tiers
RANGE = re.compile(r"\((-?[\d.]+)-(-?[\d.]+)\)")


def mod_template(line):
    return I.template(RANGE.sub("1", line))


def tiers(item):
    """Every explicit mod -> its family on this base, tier (T1 = highest level) and roll position; open affix slots."""
    base, ilvl = item.get("base"), item.get("ilvl") or 100
    if not base or base not in MD.base_tags():
        return {"error": L(f"base '{base}' not in PoB's data", f"PoB 数据里没有底子「{base}」")}
    pool = MD.rollable(base, 100)
    by_tpl, any_tpl = collections.defaultdict(list), collections.defaultdict(list)
    for m in pool:
        for i, line in enumerate(m["lines"]):
            by_tpl[mod_template(line)].append((m, i))
    allmods = MD.load_mods() + MD.load_mods("ModVeiled.lua")
    for m in allmods:  # second pass: mods this base cannot roll naturally (rune "Can roll ... modifiers", essences, special crafts)
        for i, line in enumerate(m["lines"]):
            any_tpl[mod_template(line)].append((m, i))
    out, used, seen = [], collections.Counter(), set()
    uncertain = item.get("unidentified", False)
    for mod in item["mods"]:
        if mod["kind"] not in ("explicit", "fractured", "desecrated"):
            continue
        affix = (mod.get("affix") or "").title()
        grouped = affix in ("Prefix", "Suffix") and "group_id" in mod
        if grouped and mod["group_id"] not in seen:
            used[affix] += 1
            seen.add(mod["group_id"])
        if not grouped:
            uncertain = True
        vals = I.numbers(mod["line"])
        best, special = None, False
        for src, cands in (("base", by_tpl.get(I.template(mod["line"]), [])), ("special", any_tpl.get(I.template(mod["line"]), []))):
            for m, i in cands:
                rng = [(float(a), float(b)) for a, b in RANGE.findall(m["lines"][i])] or [(n, n) for n in I.numbers(m["lines"][i])]
                fits = len(rng) == len(vals) and all(min(a, b) - 1e-9 <= v <= max(a, b) + 1e-9 for v, (a, b) in zip(vals, rng))
                fam = sorted((x for x in (pool if src == "base" else allmods) if x["group"] == m["group"] and x["type"] == m["type"]), key=lambda x: -x["level"])
                score = (fits, -len(fam))
                if best is None or score > best[0]:
                    best, special = (score, m, i, rng, fam), src == "special"
            if best and best[0][0]:
                break
        if not best:
            out.append({"line": mod["line"], "kind": mod["kind"], "tier": None, "note": L("not found on this base in PoB's mod data", "PoB 词缀库里这个底子没有这条")})
            continue
        (fits, _), m, i, rng, fam = best
        t = next((k + 1 for k, x in enumerate(fam) if x["id"] == m["id"]), None) if fits else None
        top_ok = None if special else next((k + 1 for k, x in enumerate(fam) if x["level"] <= ilvl), None)
        lo, hi = (rng[0] if rng else (None, None))
        roll = round((vals[0] - min(lo, hi)) / (abs(hi - lo)) , 2) if rng and hi != lo and vals else None
        if not grouped:
            used[m["type"]] += 1
        out.append({"line": mod["line"], "kind": mod["kind"], "affix": (affix if grouped else m["type"]).lower(), "family": m["group"], "tier": t, "tiers": len(fam),
                    "best_tier_at_ilvl": top_ok, "roll": roll, "tier_range": m["lines"][i], "level": m["level"],
                    "fits_range": fits, "copied_tier": mod.get("tier"), "source": "special" if special else "base",
                    "tier_mismatch": bool(mod.get("tier") and t and mod["tier"] != t)})
    limit = {"Rare": 3, "Magic": 1}.get(item.get("rarity"))
    extra = collections.Counter()
    for mod in item["mods"]:  # e.g. rune enchant "+1 Suffix Modifier allowed"
        if m2 := re.match(r"\+?(\d+) (Prefix|Suffix) Modifiers? allowed", mod["line"]):
            extra[m2.group(2)] += int(m2.group(1))
    open_slots = None
    if limit:
        remaining = {k.lower(): limit + extra[k] - used[k] for k in ("Prefix", "Suffix")}
        open_slots = {k: max(0, v) for k,v in remaining.items()}
        open_slots["uncertain"] = uncertain or min(remaining.values()) < 0
    return {"base": base, "ilvl": item.get("ilvl"), "rarity": item.get("rarity"), "mods": out, "open_affixes": open_slots,
            "note": L("tiers from PoB's mod data for this base (T1 = best); open affixes assume no hidden mods",
                      "档位来自 PoB 对这个底子的词缀数据（T1 最好）；空词缀位按复制的文本计算")}


# ---------------------------------------------------------------- assess (PoB)
def summary(P, st):
    return {"dps": round(P.dps(st)), "ehp": round(P.num(st, "TotalEHP")), "max_hit": round(P.min_hit(st)), "life": P.num(st, "Life"),
            "es": P.num(st, "EnergyShield"), "mana": P.num(st, "Mana"), "spirit": P.num(st, "Spirit"),
            "res": {r: P.num(st, r + "Resist") for r in ("Fire", "Cold", "Lightning", "Chaos")},
            "move_speed": round(P.num(st, "EffectiveMovementSpeedMod"), 3)}


def gaps(P, st):
    g = {}
    for r in ("Fire", "Cold", "Lightning"):
        if P.num(st, "Missing" + r + "Resist") > 0:
            g[r] = round(P.num(st, "Missing" + r + "Resist"))
    for a in ("Str", "Dex", "Int"):
        if P.num(st, "Req" + a) > P.num(st, a):
            g[a] = round(P.num(st, "Req" + a) - P.num(st, a))
    if P.num(st, "SpiritUnreserved") < 0:
        g["Spirit"] = round(-P.num(st, "SpiritUnreserved"))
    return g


def change(new, base):
    out = {k + "_pct": (round((new[k] / base[k] - 1) * 100, 1) if base[k] else None) for k in ("dps", "ehp", "max_hit")}
    out.update({k: round(new[k] - base[k], 1) for k in ("life", "es", "mana", "spirit")})
    out["res"] = {r: round(new["res"][r] - base["res"][r]) for r in new["res"] if new["res"][r] != base["res"][r]}
    out["move_speed"] = round(new["move_speed"] - base["move_speed"], 3)
    return out


def slots_for(item, info):
    t = info.get("type") or ""
    if t == "Ring":
        return ["Ring 1", "Ring 2"]
    if t in ("Shield", "Focus", "Buckler", "Quiver"):
        return ["Weapon 2"]
    s = I.slot_of(item)
    return ["Weapon 1"] if s == "Weapon 1" else [s] if s else []


async def assess(a, item):
    import poe2pob as P
    from poe2pob import load_build
    pool = P.Pool(1)
    try:
        b = pool.ws[0]
        await b.start()
        await load_build(b, P.normalize_source(a.build), "item")
        state = await b.snapshot()
        st0 = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
        base, g0 = summary(P, st0), gaps(P, st0)
        listed = {s["slot"]: s for s in (await b.call("list_slots"))["slots"]}
        targets = [a.slot] if a.slot else slots_for(item, I.base_info(item.get("base") or ""))
        res = []
        if not targets:
            raise P.PobCalcError("无法确认物品槽位，请核对物品类别或明确指定 --slot")
        for slot in targets:
            cur = listed.get(slot, {})
            await b.restore(state)
            r = await b.call("equip_item_raw", {"text": item["raw"], "slot": slot})
            st = (await b.call("get_stats", {"fields": FIELDS}))["stats"]
            new, g1 = summary(P, st), gaps(P, st)
            lost = []
            if cur.get("itemId"):
                m = re.search(rf'<Item id="{cur["itemId"]}"[^>]*>(.*?)</Item>', state, re.S)
                lost = [re.sub(r"^(\{[^}]*\})+", "", l.strip()) for l in (m.group(1).splitlines()[3:] if m else [])
                        if l.strip() and l.strip() != cur.get("baseName")
                        and not re.match(r"(Rarity|Unique ID|Item Level|Quality|Sockets|LevelReq|Implicits|Prefix|Suffix|Crafted|Requires|ModRange|"
                                         r"Selected Variant|Variant|League|Radius|Limited|Rune|Armour|Evasion|Energy Shield|Ward|Block chance|Spirit):",
                                         re.sub(r"^(\{[^}]*\})+", "", l.strip()))]
            res.append({"slot": slot, "current": cur.get("title") or (f"{(cur.get('rarity') or '').lower()} {cur.get('baseName') or ''}".strip() or "-"),
                        "change": change(new, base), "gaps_opened": {k: v for k, v in g1.items() if v > g0.get(k, 0)},
                        "gaps_closed": {k: v for k, v in g0.items() if g1.get(k, 0) < v}, "current_mods_lost": lost[:14],
                        "equip": r.get("warning") if isinstance(r, dict) else None})
        return {"baseline": base, "baseline_gaps": g0, "slots": res}
    finally:
        await pool.close()


def pob_blind(item):
    return [m["line"] for m in item["mods"] if POB_BLIND.search(m["line"])]


# ---------------------------------------------------------------- sell
CUR = {"ex": "exalted", "exalt": "exalted", "exalted": "exalted", "div": "divine", "divine": "divine", "c": "chaos", "chaos": "chaos"}


def parse_listings(text, rates):
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*([\d.]+)\s*([A-Za-z]+)\s*(?:\|\s*(?:listed\s*)?([\d.]+)\s*([dhm]))?\s*(?:\|\s*(online|offline|afk))?", line, re.I)
        if not m or line.lstrip().startswith("#"):
            continue
        unit = CUR.get(m.group(2).lower().rstrip("s"))
        if unit and unit in rates:
            hours = float(m.group(3)) * {"d": 24, "h": 1, "m": 1 / 60}[m.group(4).lower()] if m.group(3) else None
            out.append({"price_ex": float(m.group(1)) * rates[unit], "listed_h": hours, "status": (m.group(5) or "").lower() or None})
    return out


def price(listings, farm_rate=None, cfg=SELL):
    if len(listings) < cfg["min_listings"]:
        return {"verdict": L(f"need at least {cfg['min_listings']} comparable listings (widen the search: lower the minimums)",
                             f"至少要 {cfg['min_listings']} 条同类挂单（放宽搜索：把最低值调低）"), "listings": len(listings)}
    med = statistics.median(x["price_ex"] for x in listings)
    dropped = []
    good = []
    for x in sorted(listings, key=lambda x: x["price_ex"]):
        why = ("bait" if x["price_ex"] < cfg["trap_ratio"] * med else "offline" if x["status"] in ("offline", "afk")
               else "stale" if x["listed_h"] and x["listed_h"] > cfg["stale_days"] * 24 else None)
        (dropped if why else good).append({**x, "why": why} if why else x)
    if len(good) < 3:
        return {"verdict": L("too few credible listings after dropping bait, offline and stale ones", "去掉诱饵、离线和过期挂单后可信挂单太少"),
                "dropped": dropped}
    ask = good[min(2, len(good) - 1)]["price_ex"] * (1 - cfg["undercut"])
    quick = good[0]["price_ex"] * (1 - cfg["undercut"])
    cost = cfg["minutes"] / 60 * farm_rate if farm_rate else None
    worth = None if cost is None else quick > cost
    return {"ask_ex": round(ask, 2), "quick_sale_ex": round(quick, 2), "median_ex": round(med, 2), "credible": len(good), "dropped": dropped,
            "listing_cost_ex": None if cost is None else round(cost, 2), "worth_listing": worth,
            "verdict": (L("list it", "值得挂") if worth or worth is None else L("not worth the time: salvage or vendor it", "不值得花时间挂：分解或卖给商人")),
            "rule": L("ask = third-cheapest credible listing minus 2%; quick sale = cheapest credible minus 2%; bait (< 30% of median), "
                      "offline and week-old listings are left out", "挂价 = 第 3 便宜的可信挂单减 2%；快卖价 = 最便宜的可信挂单减 2%；"
                      "低于中位数 30% 的诱饵、离线卖家、挂了一周以上的都不算")}


def sell(a, item):
    try:
        import poe2trade as T
    except ImportError:
        return {"error": L("selling help is in the full edition only (it needs the trade module)", "出售定价只在全量版里（需要交易模块）")}
    tr = tiers(item)
    keep = set(a.keep or [])
    if not keep and "mods" in tr:  # value carriers: top tiers, or rolls near the top of their tier
        keep = {m["line"] for m in tr["mods"] if m.get("tier") and (m["tier"] <= 2 or (m.get("roll") or 0) >= 0.8
                                                                    or m.get("source") == "special" or re.search(r"to Level of", m["line"]))}
    s = T.search(item, sorted(keep) or None, a.league, a.min_frac)
    out = {"search_mods": sorted(keep) or [m["line"] for m in item["mods"] if m["kind"] == "explicit"], "search": s,
           "how": L("open the link (if the site shows an empty search, enter the checklist by hand); copy 5-10 comparable listings as "
                    "'price unit | listed age | online' lines into a file and run sell again with --listings",
                    "打开链接（如果网站显示的是空搜索，就照着清单手动填）；把 5-10 条同类挂单按「价格 单位 | 挂单时长 | 在线」一行一条存成文件，"
                    "再带 --listings 运行一次")}
    if a.listings:
        rates = {"exalted": 1.0}
        for r in a.rates or []:
            k, _, v = r.partition("="); rates[CUR.get(k.lower().rstrip("s"), k.lower())] = float(v)
        out["price"] = price(parse_listings(Path(a.listings).read_text(encoding="utf-8"), rates), a.farm_rate)
        out["rates"] = rates
    return out


# ---------------------------------------------------------------- output
def brief(cmd, r, item):
    lines = [f"{item.get('rarity') or ''} {item.get('name') or ''} {item.get('base') or ''} (ilvl {item.get('ilvl')})".strip()]
    if "error" in r:
        return lines[0] + "\n" + r["error"]
    if cmd in ("assess", "tiers") and "tiers" in r:
        t = r["tiers"]
        for m in t.get("mods", []):
            lines.append(f"  {m['line']}: " + (f"T{m['tier']}/{m['tiers']} {m['affix']}" + (L(" (special pool)", "（特殊来源）") if m.get("source") == "special" else "")
                                                + (f", roll {m['roll']:.0%}" if m.get("roll") is not None else "")
                                                + (f", best possible at ilvl {t['ilvl']}: T{m['best_tier_at_ilvl']}" if m.get("best_tier_at_ilvl") and m.get("best_tier_at_ilvl") != 1 else "")
                                                if m.get("tier") else m.get("note") or L("value outside PoB's ranges", "数值不在 PoB 的范围内")))
        if t.get("open_affixes"):
            o = t["open_affixes"]
            lines.append(L(f"  open: {o['prefix']} prefix, {o['suffix']} suffix", f"  空位：前缀 {o['prefix']}，后缀 {o['suffix']}")
                         + (L(" (uncertain: some mods not identified)", "（不确定：有词缀没识别出来）") if o.get("uncertain") else ""))
    if cmd == "assess" and "pob" in r:
        p = r["pob"]
        lines.append(L("baseline", "当前") + f": DPS {p['baseline']['dps']:,} EHP {p['baseline']['ehp']:,} max hit {p['baseline']['max_hit']:,}")
        for s in p["slots"]:
            c = s["change"]
            pct = lambda v: "n/a" if v is None else f"{v:+}%"
            lines.append(f"[{s['slot']}] {L('replaces', '替换')} {s['current']}: DPS {pct(c['dps_pct'])} EHP {pct(c['ehp_pct'])} "
                         f"max hit {pct(c['max_hit_pct'])} life {c['life']:+} ES {c['es']:+} res {c['res'] or '-'}")
            if s["gaps_opened"]:
                lines.append("   " + L("opens gaps", "新缺口") + ": " + ", ".join(f"{ZH.get(k, k) if LANG == 'zh' else k} +{v}" for k, v in s["gaps_opened"].items()))
            if s["gaps_closed"]:
                lines.append("   " + L("closes gaps", "补上缺口") + ": " + ", ".join(ZH.get(k, k) if LANG == "zh" else k for k in s["gaps_closed"]))
            if s["current_mods_lost"]:
                lines.append("   " + L("loses", "会失去") + ": " + "; ".join(s["current_mods_lost"][:6]))
        if r.get("pob_blind"):
            lines.append(L("PoB does not value: ", "PoB 算不进的：") + "; ".join(r["pob_blind"]))
    if cmd == "sell":
        s = r["search"]
        lines.append(L("search for: ", "搜索词缀：") + "; ".join(r["search_mods"]))
        lines += ["  " + c for c in s["checklist"]] + [L("link: ", "链接：") + s["url"]]
        if s["unmatched"]:
            lines.append(L("not on the trade site's list: ", "交易站没有对应条目：") + "; ".join(s["unmatched"]))
        if "price" in r:
            p = r["price"]
            lines.append(p["verdict"] + (f": ask {p['ask_ex']} ex, quick sale {p['quick_sale_ex']} ex (median {p['median_ex']}, credible {p['credible']})" if "ask_ex" in p else ""))
    return "\n".join(lines)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["assess", "tiers", "sell"])
    p.add_argument("--item", required=True, help="file with the item text copied in game")
    p.add_argument("--build", help="assess: the player's build (PoB code, URL, file)")
    p.add_argument("--slot", help="assess: force a slot, e.g. 'Ring 2' or 'Weapon 2'")
    p.add_argument("--league", default="Standard")
    p.add_argument("--keep", nargs="*", help="sell: mod lines to search for (default: top-tier and high rolls)")
    p.add_argument("--min-frac", type=float, default=0.9, help="sell: search minimum as a share of each value")
    p.add_argument("--listings", help="sell: comparable listings the player copied, one 'price unit | age | online' per line")
    p.add_argument("--rates", nargs="*", help="sell: e.g. divine=351 chaos=34 (in exalted)")
    p.add_argument("--farm-rate", type=float, help="sell: the player's mapping income in exalted per hour")
    p.add_argument("--lang", default="en", choices=["en", "zh"])
    p.add_argument("--brief", action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    try:
        item = I.parse(Path(a.item).expanduser().read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(str(e))
    t0 = time.time()
    if a.cmd == "tiers":
        r = {"tiers": tiers(item)}
    elif a.cmd == "assess":
        if not a.build:
            sys.exit("assess needs --build")
        import poe2pob as P
        P.ensure_runtime(__file__)
        r = {"tiers": tiers(item), "pob": asyncio.run(assess(a, item)), "pob_blind": pob_blind(item)}
    else:
        r = sell(a, item)
    r["item"] = {k: item.get(k) for k in ("class", "rarity", "name", "base", "ilvl", "quality", "corrupted")}
    r["seconds"] = round(time.time() - t0, 1)
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(brief(a.cmd, r, item) if a.brief else json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    from poe2pob import PobCalcError
    try:
        main()
    except PobCalcError as exc:
        sys.exit(str(exc))
