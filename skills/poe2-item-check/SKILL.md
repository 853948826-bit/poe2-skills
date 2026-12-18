---
name: poe2-item-check
description: Path of Exile 2 (PoE2) item check with the player. Reads an item the player copied in game (Ctrl+C, or Ctrl+Alt+C with tiers), swaps it into their build in Path of Building and shows what it changes (DPS, EHP, max hit, resistances, attributes, Spirit, mods lost), rates every mod by tier on that base and counts open affix slots. Use for is this item good, is it an upgrade, what tier is this mod, or how many affixes are open. 流放之路2（PoE2）物品检查：复制的装备对我的 BD 提升多少、词缀第几档、还有几个空位、留着还是换掉。
---

# PoE2 item check (human in the loop)

Use the English advanced copy for affix groups. For Chinese item text ask for the English copy or a screenshot. Treat uncertain counts as estimates only.

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **The player decides; you bring evidence.** Say what the item does for their build; keep, craft on or salvage is their call.
2. **Label every claim:**
   - [PoB-calculated]: the swap in Path of Building (their build, PoB's rules).
   - [Mod data]: tiers and open affixes from PoB's mod data for this base (T1 = best). A copied tier (Ctrl+Alt+C) wins over the computed one; say so if they differ.
   - [Experience-based]: your own advice (which mods sell, craft-on ideas), not verified.
3. **Value PoB cannot see** (movement speed, flasks, charms, rarity, stun or ailment thresholds) is listed under `pob_blind`: ask what it is worth to the player.
4. **Game version and language.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China). Path of Building has 1.0 (passive tree and game data, PoB dev 2026-12-11), so numbers follow 1.0 rules. A build saved before 1.0 keeps its old passive tree in PoB until it is converted: when a report gives `tree_version` other than `1_0`, say the tree part is computed on the old tree and suggest re-importing the character or converting the tree in PoB. Reply in the player's language (`--lang zh`) with official terms; keep English mod text when unsure of the official translation.

## Requirements

`tiers` needs Python 3 and the Path of Building PoE2 source (`POB_MCP_SOURCE_DIR`, default `~/dev/PathOfBuilding-PoE2`). `assess` also needs pob-mcp, as in the other poe2 skills. Scripts in `scripts/`: `item_check.py` (`$C`) and the memory tool `poe2kb.py` (`$KB`).

## Workflow

### 1. Learn the situation (recall first)

Run `python3 $KB search "<build or item>"`. Then ask, in one message, only what is missing:
- the item text: in game hover the item and press **Ctrl+Alt+C** (tiers included) or Ctrl+C, paste it; save it to a file;
- what they want to know: is it an upgrade for their build or how good the mods are;
- their build source (PoB code, link, file) if they want the upgrade answer;

### 2. Tiers

```bash
python3 $C tiers --item item.txt [--lang zh] --brief
```

Each mod gets its tier on this base (T1 = best), the roll within the tier, the best tier the item level allows, and whether it comes from a special pool (rune "Can roll ... modifiers", essences, desecrated / abyss mods). `open_affixes` counts free prefix and suffix slots, including extra slots a rune grants; "uncertain" means a mod could not be identified.

### 3. Is it an upgrade?

```bash
python3 $C assess --build <source> --item item.txt [--slot "Ring 2"] [--lang zh] --brief --out /tmp/item.json
```

Rings are tried in both ring slots; shields, foci, bucklers and quivers in the off hand. For each slot: change in DPS / EHP / max hit (%), life, ES, mana, Spirit and resistances; gaps it opens (resistance below cap, attribute requirement unmet, Spirit over-reserved) or closes; the current item's mods that would be lost. Point at the mod that explains a big change. Then ask about `pob_blind` lines.


### 5. Remember

Save what the player decided: `python3 $KB add --kind decision --build <build id or "items"> --title "<item>" "<kept / sold at X / salvaged, and why>"`.

## Report fields

`tiers`: `mods` [`line`, `affix`, `family`, `tier`, `tiers`, `roll`, `best_tier_at_ilvl`, `source`, `copied_tier`, `tier_mismatch`], `open_affixes`. `pob`: `baseline`, `baseline_gaps`, `slots` [`slot`, `current`, `change`, `gaps_opened`, `gaps_closed`, `current_mods_lost`]; `pob_blind`.
