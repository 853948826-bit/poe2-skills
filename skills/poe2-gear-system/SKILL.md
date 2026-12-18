---
name: poe2-gear-system
description: Path of Exile 2 (PoE2) gear system planning with the player. Tries candidate uniques slot by slot in the Path of Building engine (popular ones from a meta analysis, or every unique PoB knows), shows what each swap gains and costs, which new gaps it opens (resistances, attributes, Spirit) and which current mods would be lost, then plans a whole set and lists what the remaining rare slots must cover. Use for which uniques to build around, what to buy next for a build, gear upgrade plans within a budget, or why a swap made the character weaker. 流放之路2（PoE2）BD 装备体系组合：暗金怎么搭、换哪件、预算内怎么配装、剩下的稀有装备要补哪些属性。
---

# PoE2 gear system planning (human in the loop)

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **The player decides; you bring evidence.** Learn their budget and constraints first, show the trade-offs, and let them pick the set.
2. **Label every claim with its source, and keep them apart:**
   - [PoB-calculated]: numbers from the script, with PoB's default rolls for each unique.
   - [Market price]: prices from poe.ninja's economy pages or from the player. The script never prices items.
   - [Experience-based]: your own advice (which rare slots can supply which stats, roll quality, substitutes), not verified by PoB.
3. **Explain big losses.** When a swap loses 20% or more DPS or EHP, the digest lists the current item's mods that would be lost (for example "18% of Damage is taken from Mana before Life"). Point at the mod that carried the build; do not just print the percentage.
4. **Value PoB cannot see.** Flasks, charms, movement speed, rarity and Mageblood-style legacies appear in `check_with_player`. Mageblood is evaluated one legacy at a time; real belts roll four, and combinations are not computed. Ask what the player owns or would buy.
5. **SSF and budget.** Solo self-found players cannot trade: only suggest what they can farm or craft. For trade players, keep every suggestion inside the budget they gave.
6. **Game version and language.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China). Path of Building has 1.0 (passive tree and game data, PoB dev 2026-12-11), so numbers follow 1.0 rules. A build saved before 1.0 keeps its old passive tree in PoB until it is converted: when a report gives `tree_version` other than `1_0`, say the tree part is computed on the old tree and suggest re-importing the character or converting the tree in PoB. Reply in the player's language (`--lang zh` for Chinese) and use official terms, without making up translations.
7. **Read the web like a visitor.** Prices and listings come from pages a person opens in a browser tool (poe.ninja, the official trade site) or from the player. Never call the trade site's API (`pathofexile.com/api/trade2/...`), undocumented poe.ninja or third-party APIs, and never send a made-up User-Agent: GGG's terms forbid undocumented endpoints. If a security check appears, the player completes it. Without a browser tool, ask the player for the prices.

## Requirements

Same as the other poe2 skills (pob-mcp, the PoB PoE2 source, `uv`). The scripts in this skill's `scripts/` folder are `gear_system.py` (`$G` below) and the memory tool `poe2kb.py` (`$KB`).

## Workflow

### 1. Learn the situation (recall first)

Run `python3 $KB search "<build, character or player's words>"` and, if a `build_id` is known, `python3 $KB profile --build <id>`. Then ask for whatever is still missing, in one message of at most five questions:
- **Build source**: PoB code, link, poe.ninja character or file.
- **Trade or SSF, and the budget** (for example in Divine or Exalted Orbs).
- **What goes wrong in play**: low damage, can't survive, one-shots, mana, ailments.
- **Which slots may change**, and which uniques they already own.
- **What must stay**: for example a unique their build is built around.

### 2. Candidates

- Preferred: run the `poe2-meta-builds` skill on the player's archetype with `--out meta.json`, then pass `--meta-report meta.json`. The candidates become the uniques similar players actually use, with their share.
- Otherwise use `--all-uniques --slots <slots>` to try every unique PoB knows for a few slots.

### 3. Explore

```bash
python3 $G --build <source> --meta-report meta.json [--slots Belt "Ring 1"] [--dps-weight 0.5] [--lang zh] --brief --out /tmp/gear.json
```

For each slot, the digest shows the current item and the best candidates: change in DPS / EHP / max hit (%), life, ES, chaos resistance, movement speed, mana sustain; the new gaps the swap opens; the current mods that would be lost on a big loss; and `check_with_player` lines. Multi-variant uniques are listed per variant (outdated "Pre x.y" versions skipped; identical variants merged).

With a browser tool, look up [Market price] for the shortlisted uniques on poe.ninja's economy pages (search the item name), or ask the player.

### 4. Plan the set

When the player has picked uniques:

```bash
python3 $G --build <source> --chosen "Belt=Mageblood#6" "Helmet=Alpha's Howl" [--lang zh] --brief --out /tmp/set.json
```

`#n` picks a variant (the number shown by explore). The digest gives the combined change and **what the remaining rare slots must cover** (resistances to cap, missing attributes, Spirit). Turn that into a shopping list with [Experience-based] advice on which slots can carry which stats, and give `combined.pob_code` (in the JSON) so the player can check it in PoB.

### 5. Remember

`python3 $KB add --kind profile --build <id> --title "budget" "<amount, trade/SSF>"`, `--kind decision` for the set they chose or rejected, and `--kind insight` for findings worth reusing (for example "this build's defence is mana-before-life on ring and body; uniques there break it").

## Report fields

`baseline`, `baseline_gaps`, `current_gear`, `current_mods`; explore: `slots` → candidates with `unique`, `variant`, `variant_idx`, `peer_pct`, `change`, `new_gaps`, `check_with_player`; combine: `combined` → `chosen`, `after`, `change`, `gaps_after`, `rare_slots_must_cover`, `rare_slots`, `pob_code`.
