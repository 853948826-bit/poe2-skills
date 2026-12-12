#!/usr/bin/env python3
"""poe2mods: item mod pools from the Path of Building PoE2 data files (Data/ModItem.lua, Data/Bases/*.lua), stdlib only.

rollable(base, ilvl) gives every mod tier a base can roll at an item level, with its spawn weight: PoB keeps GGG's weightKey /
weightVal lists, and the first key the base has (or "default") decides the weight. Mods only reachable by special crafting
(Genesis tree tags) are left out unless special=True. Only data files are read: PoB itself is not run.
"""
import os, re
from functools import lru_cache
from pathlib import Path

SPECIAL = ("genesis_tree",)


def src_dir():
    d = Path(os.environ.get("POB_MCP_SOURCE_DIR", "~/dev/PathOfBuilding-PoE2")).expanduser()
    return d if (d / "Data").is_dir() else d / "src"


@lru_cache(maxsize=4)
def load_mods(file="ModItem.lua"):
    """Mods of one PoB data file: ModItem.lua (default) or e.g. ModVeiled.lua (desecrated / abyss mods)."""
    text = (src_dir() / "Data" / file).read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r'\["([^"]+)"\] = \{ type = "(Prefix|Suffix)", affix = "([^"]*)", (.*?), statOrder.*?level = (\d+), group = "([^"]+)", '
                         r'weightKey = \{([^}]*)\}, weightVal = \{([^}]*)\}', text):
        out.append({"id": m.group(1), "type": m.group(2), "affix": m.group(3), "lines": re.findall(r'"([^"]*)"', m.group(4)),
                    "level": int(m.group(5)), "group": m.group(6), "keys": re.findall(r'"([^"]+)"', m.group(7)),
                    "vals": [int(v) for v in re.findall(r"-?\d+", m.group(8))]})
    return out

def _base_name(m):
    """Item base name of an itemBases[...] match: PoB 1.0 keys bases by metadata path and puts the name in `name = "..."`."""
    n = re.search(r'^\s*name = "([^"]+)"', m.group(2), re.M)
    return n.group(1) if n else m.group(1)



@lru_cache(maxsize=1)
def base_tags():
    tags = {}
    for f in (src_dir() / "Data/Bases").glob("*.lua"):
        for m in re.finditer(r'itemBases\["([^"]+)"\] = \{(.*?)\n\}', f.read_text(encoding="utf-8"), re.S):
            t = re.search(r"tags = \{([^}]*)\}", m.group(2))
            tags[_base_name(m)] = frozenset(re.findall(r"(\w+) = true", t.group(1))) if t else frozenset()
    return tags


def weight(mod, tags):
    for k, v in zip(mod["keys"], mod["vals"]):
        if k in tags or k == "default":
            return k, v
    return None, 0


def rollable(base, ilvl, special=False):
    tags = base_tags().get(base)
    if tags is None:
        raise SystemExit(f"unknown base type: {base}")
    out = []
    for m in load_mods():
        k, w = weight(m, tags)
        if w > 0 and m["level"] <= ilvl and (special or not k.startswith(SPECIAL)):
            out.append({**m, "weight": w, "text": " / ".join(m["lines"])})
    return out
