#!/usr/bin/env python3
"""PoE2 loot filter tool (stdlib only): validate, explain item matches, and build a player overlay on NeverSink.

  validate FILE                     syntax/value checks with line numbers (errors and warnings)
  test FILE --item ITEMTEXT_FILE    which block decides an item (paste of in-game Ctrl+C text) and its style
           [--area-level N]
  build --base STRICTNESS|FILE --out FILE [--build-bases ...] [--build-uniques ...] [--always-show ...]
        [--hide-classes ...] [--min-ilvl 82] [--style ...]
                                    NeverSink filter + a player overlay block on top, validated
Grammar: pathofexile.com/item-filter/about plus what NeverSink's PoE2 filter uses (MIT, NeverSinkDev).
"""
import time, argparse, json, re, sys, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEVERSINK_RAW = "https://raw.githubusercontent.com/NeverSinkDev/NeverSink-Filter-for-PoE2/main/"
STRICT = ["0-SOFT", "1-REGULAR", "2-SEMI-STRICT", "3-STRICT", "4-VERY-STRICT", "5-UBER-STRICT", "6-UBER-PLUS-STRICT"]

BOOL = {"AlternateQuality", "AlwaysShow", "AnyEnchantment", "BlightedMap", "Corrupted", "ElderItem", "ElderMap", "Exceptional",
        "Fated", "Foulborn", "FracturedItem", "HasCruciblePassiveTree", "HasImplicitMod", "HasVaalUniqueMod", "Identified",
        "Imbued", "IsVaalUnique", "MirageMap", "Mirrored", "Replica", "Scourged", "ShapedMap", "ShaperItem", "SynthesisedItem",
        "TwiceCorrupted", "UberBlightedMap", "Vestigial", "ZanaMemory"}
NUM = {"AreaLevel", "BaseArmour", "BaseDefencePercentile", "BaseEnergyShield", "BaseEvasion", "BaseWard", "CorruptedMods",
       "DropLevel", "EnchantmentPassiveNum", "GemLevel", "HasEaterOfWorldsImplicit", "HasSearingExarchImplicit", "Height",
       "ItemLevel", "LinkedSockets", "MapTier", "MemoryStrands", "Quality", "StackSize", "UnidentifiedItemTier", "WaystoneTier", "Width"}
NAMES = {"ArchnemesisMod", "BaseType", "Class", "EnchantmentPassiveNode", "HasEnchantment", "HasExplicitMod", "TransfiguredGem"}
OTHER = {"Rarity", "HasInfluence", "SocketGroup", "Sockets"}
CONDITIONS = BOOL | NUM | NAMES | OTHER
# on the official list but never used by NeverSink's PoE2 filter: most likely PoE1-only
LIKELY_POE1 = {"ArchnemesisMod", "BlightedMap", "ElderItem", "ElderMap", "EnchantmentPassiveNode", "EnchantmentPassiveNum", "HasCruciblePassiveTree",
               "HasEaterOfWorldsImplicit", "HasInfluence", "HasSearingExarchImplicit", "LinkedSockets", "MapTier", "MemoryStrands", "MirageMap",
               "Replica", "Scourged", "ShapedMap", "ShaperItem", "SocketGroup", "SynthesisedItem", "TransfiguredGem", "UberBlightedMap", "ZanaMemory"}
COLOURS = {"Red", "Green", "Blue", "Brown", "White", "Yellow", "Cyan", "Grey", "Orange", "Pink", "Purple"}
SHAPES = {"Circle", "Diamond", "Hexagon", "Square", "Star", "Triangle", "Cross", "Moon", "Raindrop", "Kite", "Pentagon", "UpsideDownHouse"}
RARITIES = ["Normal", "Magic", "Rare", "Unique"]
ACTIONS = {"SetTextColor", "SetBorderColor", "SetBackgroundColor", "SetFontSize", "PlayAlertSound", "PlayAlertSoundPositional",
           "CustomAlertSound", "CustomAlertSoundOptional", "DisableDropSound", "EnableDropSound", "DisableDropSoundIfAlertSound",
           "EnableDropSoundIfAlertSound", "MinimapIcon", "PlayEffect"}
OPS = ("==", "!=", "<=", ">=", "=", "!", "<", ">")


def known_names():
    """Item classes and base types known to work in PoE2 (from NeverSink's filter, plus PoB data when present)."""
    p = HERE / "poe2_filter_names.json"
    return json.loads(p.read_text()) if p.exists() else {"classes": [], "bases": []}


def tokens(s):
    return re.findall(r'"[^"]*"|\S+', s)


def parse(text):
    """-> list of blocks {kind, line, conds: [(kw, op, values, line)], actions: [(kw, args, line)], cont}"""
    blocks, cur = [], None
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.split("#", 1)[0].strip() if '"' not in raw.split("#", 1)[0] else re.sub(r'#(?=(?:[^"]*"[^"]*")*[^"]*$).*', "", raw).strip()
        if not s:
            continue
        t = tokens(s)
        kw = t[0]
        if kw in ("Show", "Hide", "Minimal", "Import"):
            cur = {"kind": kw, "line": n, "conds": [], "actions": [], "cont": False, "args": t[1:]}
            blocks.append(cur)
        elif cur is None:
            blocks.append({"kind": "?", "line": n, "conds": [], "actions": [], "cont": False, "args": t})
        elif kw == "Continue":
            cur["cont"] = True
        elif kw in ACTIONS:
            cur["actions"].append((kw, t[1:], n))
        else:
            op, vals = "=", t[1:]
            if vals and vals[0] in OPS:
                op, vals = vals[0], vals[1:]
            elif vals and re.match(r"^(==|!=|<=|>=|<|>|=|!)\d", vals[0]):  # e.g. ">=1"
                m = re.match(r"^(==|!=|<=|>=|<|>|=|!)(.*)$", vals[0])
                op, vals = m.group(1), [m.group(2)] + vals[1:]
            cur["conds"].append((kw, op, [v.strip('"') for v in vals], n))
    return blocks


def _int(v, lo, hi):
    try:
        return lo <= int(v) <= hi
    except ValueError:
        return False


def validate(text, names=None):
    names = names or known_names()
    classes, bases = set(names["classes"]), set(names["bases"])
    errs, warns = [], []
    for b in parse(text):
        if b["kind"] == "?":
            errs.append((b["line"], f"line outside a Show/Hide block: {' '.join(b['args'])[:60]}"))
            continue
        if b["kind"] == "Minimal":
            warns.append((b["line"], "Minimal is only valid in Ruthless filters"))
        if b["kind"] == "Import":
            continue
        for kw, op, vals, n in b["conds"]:
            if kw not in CONDITIONS:
                errs.append((n, f"unknown condition '{kw}'"))
                continue
            if kw in LIKELY_POE1:
                warns.append((n, f"'{kw}' is probably PoE1-only (NeverSink's PoE2 filter never uses it)"))
            if not vals:
                errs.append((n, f"'{kw}' has no value"))
            elif kw in BOOL and vals[0] not in ("True", "False"):
                errs.append((n, f"'{kw}' needs True or False"))
            elif kw in NUM and not re.fullmatch(r"-?\d+", vals[0]):
                errs.append((n, f"'{kw}' needs a number, got '{vals[0]}'"))
            elif kw == "Rarity" and any(v not in RARITIES for v in vals):
                errs.append((n, f"Rarity values must be {RARITIES}"))
            elif kw == "Class":
                bad = [v for v in vals if classes and op == "==" and v not in classes]
                if bad:
                    warns.append((n, f"unknown item class {bad} (typo, or new in this patch?)"))
            elif kw == "BaseType" and op == "==" and bases:
                bad = [v for v in vals if v not in bases]
                if bad:
                    warns.append((n, f"unknown base type {bad[:5]} (typo, or new in this patch?)"))
        for kw, args, n in b["actions"]:
            if kw in ("SetTextColor", "SetBorderColor", "SetBackgroundColor"):
                if len(args) not in (3, 4) or not all(_int(a, 0, 255) for a in args):
                    errs.append((n, f"{kw} needs R G B [A] each 0-255"))
            elif kw == "SetFontSize" and not (len(args) == 1 and _int(args[0], 1, 45)):
                errs.append((n, "SetFontSize needs 1-45"))
            elif kw in ("PlayAlertSound", "PlayAlertSoundPositional") and args != ["None"]:
                if not (args and _int(args[0], 1, 16) and (len(args) == 1 or _int(args[1], 0, 300))):
                    errs.append((n, f"{kw} needs Id 1-16 [Volume 0-300]"))
            elif kw == "MinimapIcon" and args != ["-1"]:
                if not (len(args) == 3 and _int(args[0], 0, 2) and args[1] in COLOURS and args[2] in SHAPES):
                    errs.append((n, f"MinimapIcon needs Size(0-2) Colour Shape, got {args}"))
            elif kw == "PlayEffect" and args != ["None"]:
                if not (args and args[0] in COLOURS and (len(args) == 1 or args[1:] == ["Temp"])):
                    errs.append((n, f"PlayEffect needs Colour [Temp], got {args}"))
    return errs, warns


# ---------------------------------------------------------------- item matching
def parse_item(text):
    """In-game Ctrl+C item text -> dict of filter-relevant properties (None = unknown)."""
    from poe2item import normalize_copy, magic_base
    lines = [l.strip() for l in normalize_copy(text).strip().splitlines()]
    # flags the game prints when true; absent from the text means False
    it = {"Class": None, "Rarity": "Normal", "BaseType": None, "ItemLevel": None, "Quality": 0, "StackSize": 1, "Corrupted": False,
          "TwiceCorrupted": False, "Identified": True, "Mirrored": False, "AnyEnchantment": False, "FracturedItem": False,
          "IsVaalUnique": False, "HasVaalUniqueMod": False, "AlwaysShow": False, "Sockets": 0, "WaystoneTier": None, "GemLevel": None, "UnidentifiedItemTier": None}
    head = []
    for l in lines:
        if l.startswith("Item Class:"):
            it["Class"] = l.split(":", 1)[1].strip()
        elif l.startswith("Rarity:"):
            r = l.split(":", 1)[1].strip()
            it["Rarity"] = r if r in RARITIES else "Normal"  # currency, gems etc. count as Normal
        elif l == "--------":
            if head:
                break
        elif it["Class"] and l:
            head.append(l)
    if head:
        it["BaseType"] = head[-1] if it["Rarity"] in ("Rare", "Unique") or len(head) == 1 else head[-1]
        if it["Rarity"] == "Magic":  # magic names wrap the base in affixes; match base names later by substring
            it["BaseType"] = magic_base(head[-1], known_names()["bases"])
    for l in lines:
        if m := re.match(r"Item Level: (\d+)", l): it["ItemLevel"] = int(m.group(1))
        elif m := re.match(r"Quality: \+?(\d+)", l): it["Quality"] = int(m.group(1))
        elif m := re.match(r"Stack Size: ([\d,]+)", l): it["StackSize"] = int(m.group(1).replace(",", ""))
        elif m := re.match(r"Waystone Tier: (\d+)", l): it["WaystoneTier"] = int(m.group(1))
        elif m := re.match(r"Level: (\d+)", l): it["GemLevel"] = int(m.group(1))
        elif m := re.match(r"Sockets: (.*)", l): it["Sockets"] = len(m.group(1).split())
        elif l == "Corrupted": it["Corrupted"] = True
        elif l == "Twice Corrupted": it["Corrupted"] = it["TwiceCorrupted"] = True
        elif l.endswith("(enchant)"): it["AnyEnchantment"] = True
        elif l.endswith("(fractured)"): it["FracturedItem"] = True
        elif l == "Unidentified": it["Identified"] = False
        elif l == "Mirrored": it["Mirrored"] = True
    return it


def _cmp(a, op, b):
    return {"=": a == b, "==": a == b, "!": a != b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def cond_match(it, kw, op, vals):
    """True / False, or None when the item text does not tell."""
    if kw in ("Class", "BaseType"):
        v = it.get(kw)
        if v is None:
            return None
        hit = any((v == x) if op == "==" else (x in v) for x in vals)
        return not hit if op in ("!", "!=") else hit
    if kw == "Rarity":
        if op in ("=", "==") or len(vals) > 1:
            return it["Rarity"] in vals
        return _cmp(RARITIES.index(it["Rarity"]), op, RARITIES.index(vals[0]))
    if kw == "UnidentifiedItemTier" and it.get("Identified"):  # only unidentified items have a tier
        return False
    if kw in BOOL:
        v = it.get(kw)
        return None if v is None else (v == (vals[0] == "True"))
    if kw in NUM or kw == "Sockets":
        v = it.get(kw)
        if v is None:
            return None
        try:
            return _cmp(v, op, int(re.match(r"-?\d+", vals[0]).group()))
        except (AttributeError, KeyError):
            return None
    return None


def explain(text, item, area_level=None):
    it = parse_item(item)
    it["AreaLevel"] = area_level
    style, chain, maybe = {}, [], []
    for b in parse(text):
        if b["kind"] not in ("Show", "Hide", "Minimal"):
            continue
        res = [cond_match(it, kw, op, vals) for kw, op, vals, _ in b["conds"]]
        if any(r is False for r in res):
            continue
        unk = [b["conds"][i][0] for i, r in enumerate(res) if r is None]
        if unk:  # cannot tell from the item text: treat as not matching, but report it
            maybe.append({"line": b["line"], "kind": b["kind"], "if_item_has": unk})
            continue
        for kw, args, _ in b["actions"]:
            style[kw] = " ".join(args)
        chain.append({"line": b["line"], "kind": b["kind"], "continue": b["cont"]})
        if not b["cont"]:
            return {"item": it, "decided_by_line": b["line"], "visible": None if maybe else b["kind"] != "Hide", "style": style, "chain": chain,
                    "uncertain_earlier_blocks": maybe[:5]}
    return {"item": it, "decided_by_line": None, "visible": None if maybe else True, "style": style, "chain": chain, "uncertain_earlier_blocks": maybe[:5],
            "note": "no block matched: the game shows the item with default style"}


# ---------------------------------------------------------------- build overlay
def strictness(spec):
    """'STRICT' / 'semi strict' / '3' -> NeverSink file tier; exact name or number first, so STRICT != SEMI-STRICT."""
    want = spec.upper().replace(" ", "-")
    return next((s for s in STRICT if want in (s, s.split("-", 1)[1], s.split("-", 1)[0])), None) \
        or next((s for s in STRICT if want in s), None)


def fetch_base(spec, refresh=False):
    p = Path(spec).expanduser()
    if p.is_file():
        return p.read_text(encoding="utf-8-sig")
    name = strictness(spec)
    if not name:
        sys.exit(f"unknown strictness '{spec}', choose from {STRICT} or give a file")
    cache = Path.home() / ".poe2-skills" / "neversink"
    f = cache / f"{name}.filter"
    game = str(known_names().get("game_version") or "")  # the game version the class/base names were built for
    stale = f.exists() and (not base_version(f.read_text(encoding="utf-8-sig")).startswith(game[:3])
                            or time.time() - f.stat().st_mtime > 3 * 86400)  # wrong game version, or older than 3 days
    if refresh or stale or not f.exists():
        cache.mkdir(parents=True, exist_ok=True)
        url = NEVERSINK_RAW + urllib.parse.quote(f"NeverSink's filter 2 - {name}.filter")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "poe2-skills"}), timeout=120) as r:
                f.write_bytes(r.read())
        except OSError as e:
            if not f.exists():
                sys.exit(f"cannot download NeverSink's {name} filter ({e}); try again later or give a .filter file")
            print(f"warning: download failed ({e}); using the cached NeverSink filter {base_version(f.read_text(encoding='utf-8-sig'))}"
                  f" from {time.strftime('%Y-%m-%d', time.localtime(f.stat().st_mtime))}", file=sys.stderr)
    return f.read_text(encoding="utf-8-sig")


def base_version(text):
    m = re.search(r"^#\s*VERSION:\s*(\S+)", text[:4000], re.M)
    return m.group(1) if m else "?"


STYLES = {  # (text, border, background, sound, minimap colour, beam)
    "build": ("255 255 255 255", "0 240 190 255", "0 75 60 255", "2 300", "Cyan", "Cyan"),
    "unique": ("175 96 37 255", "175 96 37 255", "53 13 13 255", "3 300", "Brown", "Brown"),
    "always": ("255 255 0 255", "255 255 0 255", "60 60 0 255", "1 300", "Yellow", "Yellow"),
}


def show_block(conds, style, note):
    t, bo, bg, snd, mm, fx = STYLES[style]
    return "\n".join([f"Show # poe2-skills overlay: {note}", *[f"    {c}" for c in conds],
                      f"    SetFontSize 45", f"    SetTextColor {t}", f"    SetBorderColor {bo}", f"    SetBackgroundColor {bg}",
                      f"    PlayAlertSound {snd}", f"    PlayEffect {fx}", f"    MinimapIcon 1 {mm} Diamond", ""])


def q(vals):
    return " ".join(f'"{v}"' for v in vals)


def build(a):
    base = fetch_base(a.base, a.refresh)
    if a.from_meta:  # rare bases similar players wear (poe2-meta-builds report)
        gear = json.loads(Path(a.from_meta).expanduser().read_text())["aggregate"]["gear"]
        known = set(known_names()["bases"])
        for slot, g in gear.items():
            if any(x in slot for x in ("Charm", "Jewel", "Flask", "Arm ", "Leg ")):  # only gear you would craft on
                continue
            a.build_bases += [e.rsplit(" ", 1)[0] for e in g.get("rare_bases", []) if e.rsplit(" ", 1)[0] in known]
        a.build_bases = sorted(set(a.build_bases))
    blocks = []
    if a.build_bases:
        blocks.append(show_block([f"BaseType == {q(a.build_bases)}", "Rarity <= Rare", f"ItemLevel >= {a.min_ilvl}"], "build",
                                 f"bases your build uses, item level {a.min_ilvl}+"))
    if a.build_uniques_bases:
        blocks.append(show_block([f"BaseType == {q(a.build_uniques_bases)}", "Rarity Unique"], "unique", "unique bases your build wants"))
    if a.always_show:
        blocks.append(show_block([f"BaseType == {q(a.always_show)}"], "always", "always show (your choice)"))
    for cls in a.hide_classes or []:
        blocks.append("\n".join([f"Hide # poe2-skills overlay: hide normal/magic {cls} from area level {a.hide_from_area}",
                                 f'    Class == "{cls}"', "    Rarity <= Magic", f"    AreaLevel >= {a.hide_from_area}", ""]))
    head = ["#" + "=" * 100, f"# poe2-skills overlay (generated). Base filter: NeverSink's PoE2 filter {base_version(base)} (MIT, NeverSinkDev) below.",
            f"# Settings: {json.dumps({k: v for k, v in vars(a).items() if k not in ('cmd', 'out')}, ensure_ascii=False)}", "#" + "=" * 100, ""]
    out = "\n".join(head + blocks) + "\n" + base
    errs, warns = validate(out)
    overlay_errs, overlay_warns = validate("\n".join(blocks))
    if errs or overlay_errs:
        sys.exit(f"过滤器校验失败，未写入 {str((overlay_errs or errs)[:3])}")
    target = Path(a.out).expanduser()
    if target.suffix.lower() != ".filter":
        sys.exit("请使用新的 .filter 文件名")
    try:
        with target.open("x", encoding="utf-8") as f:
            f.write(out)
    except FileExistsError:
        sys.exit("目标文件已存在，请另选新的 .filter 文件名")
    return {"out": str(Path(a.out).expanduser()), "overlay_blocks": len(blocks), "overlay_errors": overlay_errs,
            "overlay_warnings": overlay_warns, "total_errors": len(errs), "total_warnings": len(warns)}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate"); v.add_argument("file")
    t = sub.add_parser("test"); t.add_argument("file"); t.add_argument("--item", required=True, help="file with in-game Ctrl+C text")
    t.add_argument("--area-level", type=int)
    b = sub.add_parser("build"); b.add_argument("--base", required=True, help="NeverSink strictness (e.g. SEMI-STRICT) or a .filter path")
    b.add_argument("--out", required=True); b.add_argument("--build-bases", nargs="*", default=[]); b.add_argument("--build-uniques-bases", nargs="*", default=[])
    b.add_argument("--always-show", nargs="*", default=[]); b.add_argument("--hide-classes", nargs="*", default=[])
    b.add_argument("--hide-from-area", type=int, default=65); b.add_argument("--min-ilvl", type=int, default=82)
    b.add_argument("--refresh", action="store_true", help="re-download the NeverSink base instead of using the local cache")
    b.add_argument("--from-meta", help="poe2-meta-builds JSON: add the rare bases similar players wear to --build-bases")
    a = p.parse_args()
    if a.cmd == "validate":
        errs, warns = validate(Path(a.file).expanduser().read_text(encoding="utf-8-sig"))
        print(json.dumps({"errors": len(errs), "warnings": len(warns), "first_errors": errs[:20], "first_warnings": warns[:20]}, ensure_ascii=False, indent=1))
        sys.exit(1 if errs else 0)
    if a.cmd == "test":
        try:
            r = explain(Path(a.file).expanduser().read_text(encoding="utf-8-sig"), Path(a.item).expanduser().read_text(encoding="utf-8"), a.area_level)
        except ValueError as e:
            sys.exit(str(e))
        print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.cmd == "build":
        print(json.dumps(build(a), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
