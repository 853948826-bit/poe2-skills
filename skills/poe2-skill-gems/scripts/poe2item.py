"""poe2item: read an item the player copied in game (Ctrl+C, or Ctrl+Alt+C for tiers) and look up its base in PoB's data.

parse(text) -> dict with class, rarity, name, base, ilvl, quality, corrupted, mods [{line, kind, affix, tier, name, range}]
base_info(base) -> {type, subType, tags} from Path of Building's Data/Bases (POB_MCP_SOURCE_DIR)
slot_of(item) -> the PoB slot the item goes in ("Body Armour", "Ring 1", "Weapon 1", ...)
Pure standard library; no network.
"""
import functools, os, re
from pathlib import Path

POB = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser()
KIND = {"implicit": "implicit", "rune": "rune", "enchant": "enchant", "desecrated": "desecrated", "fractured": "fractured",
        "crafted": "crafted", "augmented": None}
CLASS_SLOT = {"Body Armours": "Body Armour", "Helmets": "Helmet", "Gloves": "Gloves", "Boots": "Boots", "Amulets": "Amulet",
              "Rings": "Ring 1", "Belts": "Belt", "Shields": "Weapon 2", "Tower Shields": "Weapon 2", "Crest Shields": "Weapon 2", "Targes": "Weapon 2", "Foci": "Weapon 2", "Bucklers": "Weapon 2", "Quivers": "Weapon 2",
              "Jewels": "Jewel", "Charms": "Charm 1", "Life Flasks": "Flask 1", "Mana Flasks": "Flask 2"}
HEADER = re.compile(r'^\{\s*(?P<what>Prefix|Suffix|Implicit|Unique|Desecrated|Corrupted)[^"(}]*(?:"(?P<name>[^"]*)")?[^(}]*(?:\(Tier:\s*(?P<tier>\d+)\))?[^}]*\}$')

def _base_name(m):
    """Item base name of an itemBases[...] match: PoB 1.0 keys bases by metadata path and puts the name in `name = "..."`."""
    n = re.search(r'^\s*name = "([^"]+)"', m.group(2), re.M)
    return n.group(1) if n else m.group(1)



@functools.lru_cache(maxsize=1)
def bases():
    out = {}
    for f in (POB / "src/Data/Bases").glob("*.lua"):
        for m in re.finditer(r'^itemBases\["([^"]+)"\] = \{(.*?)^\}', f.read_text(encoding="utf-8"), re.M | re.S):
            body = m.group(2)
            t = re.search(r'\btype = "([^"]+)"', body); st = re.search(r'\bsubType = "([^"]+)"', body)
            tb = re.search(r"tags = \{(.*?)\}", body, re.S)
            tags = re.findall(r"(\w+) = true", tb.group(1)) if tb else []
            out[_base_name(m)] = {"type": t.group(1) if t else None, "subType": st.group(1) if st else None, "tags": tags}
    return out


def base_info(base):
    return bases().get(base) or {}


def normalize_copy(text):
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if re.search(r"(?m)^\s*(?:物品(?:类|類)[型別别]?|稀有度|物品[等級级]{2})\s*[:：]", text):
        raise ValueError("检测到中文物品文本，请切换英文客户端重新复制，或提供截图核对。未计算词缀、槽位或过滤结果。")
    return text


def magic_base(title, candidates):
    return max((b for b in candidates if b and (" " + b + " ") in (" " + title + " ")), key=len, default=None)


def parse(text):
    """Item text as the game copies it. Unknown lines are kept, never guessed."""
    text = normalize_copy(text)
    blocks = [[l.strip() for l in b.strip().splitlines() if l.strip()] for b in re.split(r"\n-{4,}\n", "\n" + text.strip() + "\n")]
    blocks = [b for b in blocks if b]
    if len(blocks) == 1:  # trade-site copies have no ---- separators: head = class, rarity and the name lines, body = the rest
        b, cut = blocks[0], 0
        for i, l in enumerate(b):
            if re.match(r"(Item Class|Rarity):", l) or (i == cut and i < 4):
                cut = i + 1
        names = [l for l in b[:cut + 2] if not re.match(r"(Item Class|Rarity):", l) and ":" not in l and not l.startswith("{")]
        cut = max(cut, max((b.index(n) for n in names[:2]), default=-1) + 1)
        blocks = [b[:cut], b[cut:]]
    it = {"class": None, "rarity": None, "name": None, "base": None, "ilvl": None, "quality": 0, "corrupted": False,
          "unidentified": False, "mods": [], "props": {}, "raw": text}
    head = blocks[0] if blocks else []
    for l in head:
        if l.startswith("Item Class:"):
            it["class"] = l.split(":", 1)[1].strip()
        elif l.startswith("Rarity:"):
            it["rarity"] = l.split(":", 1)[1].strip().title()
    names = [l for l in head if not re.match(r"(Item Class|Rarity):", l)]
    if it["rarity"] in ("Rare", "Unique") and len(names) >= 2:
        it["name"], it["base"] = names[0], names[1]
    elif names:
        it["base"] = names[-1]
        if it["rarity"] == "Magic":  # magic names wrap the base with an affix word on each side
            it["base"] = magic_base(names[-1], bases()) or names[-1]
    for b in blocks[1:]:
        pending = None  # a tier header (Ctrl+Alt+C) applies to the lines under it until the next header or block end
        for l in b:
            if m := re.match(r"Item Level:\s*(\d+)", l):
                it["ilvl"] = int(m.group(1)); continue
            if m := re.match(r"Quality:\s*\+?(\d+)%?", l):
                it["quality"] = int(m.group(1)); continue
            if l in ("Corrupted", "Twice Corrupted", "Sanctified", "Mirrored", "Split", "Unmodifiable"):
                it["corrupted"] = it["corrupted"] or "Corrupted" in l
                it.setdefault("flags", []).append(l); continue
            if l == "Unidentified":
                it["unidentified"] = True; continue
            if m := HEADER.match(l):
                w = m.group("what").lower()
                pending = {"group_id": len(it["mods"]), "affix": "prefix" if "prefix" in w else "suffix" if "suffix" in w else w.split()[0],
                           "tier": int(m.group("tier")) if m.group("tier") else None, "name": m.group("name")}
                continue
            if m := re.match(r"^([A-Z][A-Za-z ]+):\s*(.+)$", l):
                it["props"][m.group(1)] = m.group(2); continue
            if re.match(r"^(Requires|Requirements|Level|Str|Dex|Int|Sockets|Rune|LevelReq|Implicits|Unique ID|Note|Stack Size)\b", l):
                continue
            kind = "explicit"
            for k in re.findall(r"\((\w+)\)\s*$", l) + re.findall(r"^\{(\w+)\}", l):
                if k.lower() in KIND and KIND[k.lower()]:
                    kind = KIND[k.lower()]
            clean = re.sub(r"\s*\((implicit|rune|enchant|desecrated|fractured|crafted|augmented)\)\s*$", "", l, flags=re.I)
            clean = re.sub(r"^(\{\w+\})+", "", clean)
            rng = [tuple(map(float, r)) for r in re.findall(r"\((-?[\d.]+)-(-?[\d.]+)\)", clean)]
            clean = re.sub(r"\((-?[\d.]+)-(-?[\d.]+)\)", "", clean).strip()
            if not re.search(r"\d|[A-Za-z]{3}", clean) or clean.endswith(":"):
                continue
            mod = {"line": clean, "kind": kind, "affix": None, "tier": None, "name": None, "range": rng or None}
            if pending:
                mod.update({k: v for k, v in pending.items() if k in ("affix", "tier", "name", "group_id")})
                if pending["affix"] == "implicit":
                    mod["kind"] = "implicit"
            it["mods"].append(mod)
    return it


def slot_of(item):
    c = item.get("class") or ""
    if c in CLASS_SLOT:
        return CLASS_SLOT[c]
    weapons = {"Bows","Crossbows","Wands","Staves","Warstaves","Quarterstaves","Sceptres","Spears","Daggers",
               "Claws","Flails","Traps","Trap Tools","Fishing Rods","One Hand Maces","Two Hand Maces","One Hand Axes",
               "Two Hand Axes","One Hand Swords","Two Hand Swords","Thrusting One Hand Swords"}
    return "Weapon 1" if c in weapons else None


def numbers(line):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", line)]


def template(line):
    """'+42 to maximum Life' -> '# to maximum Life' (signs dropped, every number becomes #)."""
    t = re.sub(r"[+-]?\d+(?:\.\d+)?", "#", line)
    return re.sub(r"\s+", " ", t).strip()
