---
name: poe2-map-mods
description: Path of Exile 2 (PoE2) waystone mods against the player's own build, done with the player. Rates every waystone mod for this build (Path of Building calculation where PoB can model it - max resistances, penetration, monster crit and resistances, extra damage, monster damage and life - and labelled experience rules for the rest, adjusted to the build), shows each mod's reward, writes the in-game waystone search regex (English or Chinese, checked so it catches every roll of the avoided mods and nothing else), ranks the player's waystones, and finds the richest mod set the build can carry - or how much tougher the build must get for a riskier one. Use for which map mods to avoid, waystone regex, which waystones to run, juicing maps, or why maps feel deadly. 流放之路2（PoE2）异界地图词缀收益：哪些词缀对我的 BD 危险、盛怒扣血和减回复地图、地图石正则、先跑哪张图、怎么在扛得住的前提下堆收益。
---

# PoE2 waystone mods (human in the loop)

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **Ask first**, in one message (at most five questions): build source; main damage skill if unclear; how they map (speed clearing, bossing, map sustain; favourite league mechanics); how much death risk they accept; what has been killing them in maps.
2. **Labels, kept apart:** [PoB-calculated] (the mod was put into PoB), [PoB-derived] (a formula on PoB's numbers, stated in the report), [Experience-based] (everything PoB cannot model; build-aware where PoB data helps, for example monster accuracy is high risk for an evasion build). Never present an experience rating as calculated.
3. **The player has the last word on danger.** Show the danger list, ask which mods have actually killed them or been fine, and remember it (`$KB add --kind profile --title "map mods" "deadly: ...; fine: ..."`). Their word overrides the tier (`--avoid` / `--allow` in the regex).
4. **Version.** The mod table is from poe2db for game 0.5.x (read 2026-12-09). The table was checked against game 1.0 on 2026-12-12 (poe2db's Waystones page matches it line by line, and the 1.0 patch notes list no waystone mod changes). The Chinese lines come from poe2db's Chinese page (0.5 read; the English lines did not change): when a regex misses in game, the player's own waystone (Ctrl+C) is the reference.
5. **Earnings per map are not tracked**: GGG's API cannot be used by this project at the moment (new applications closed), and unofficial endpoints break the Terms of Use. If the player has exported statistics from a mapping tracker, offer to analyse that file instead.

## Requirements

Same as the other PoB-based poe2 skills (pob-mcp, the PoB PoE2 source, `uv`). Scripts in `scripts/`: `map_mods.py` (`$MM`), memory tool `poe2kb.py` (`$KB`). Data: `data/waystone_mods.json` (106 waystone mods in English and Chinese, 19 desecrated mods, resistance penalty by area level).

## Recovery-dependent builds

For Berserk or a player who cannot run less recovery, check this before PoB. Python 3.9+ is enough.

```bash
python3 "$MM" regex --avoid-recovery --lang zh --brief
python3 "$MM" sustain --rage 40 --loss-per-rage 0.1 --regen-pct 5 --less-recovery 30 --map-effect 50 --lang zh --brief
```

Use actual Rage, the loss per point from the skill, and unconditional gross life regenerated per second divided by maximum life times 100. Life costs per second use the same units with `--cost-pct`. The example models 45% less recovery. If using a final in-map value omit map effect. Do not substitute net regeneration or include on-kill, leech, temporary buffs or allies-only bonuses. Repeat at zero map penalty, moving and stationary. Zero net leaves no margin for damage.

Use `--avoid-recovery` on assess and rank when requested. Pass the new assessment to combo. In regex this flag takes priority over --allow and works without --assess for this family alone. Check against actual copied lines. Rank expects English item text.

## Workflow

### 1. Assess the build

```bash
python3 $MM assess --build <source> [--main-skill Comet] [--area-level 80] [--style speed|bossing|sustain] [--lang zh] --brief --out /tmp/maps.json
```

Scenario: ordinary map monsters at the area level, −60% resistance penalty, the player's other PoB settings kept. If PoB gives invalid numbers for the build in that scenario (seen on a life-1 energy-shield build), the script falls back to the build's own enemy setting and says so. If PoB's DPS for the main skill is very low, the clear-speed numbers are unreliable: ask the player and pass `--main-skill`.

For every mod family (worst roll) the digest shows the tier (deadly ≥ 25%, high ≥ 12%, medium ≥ 4% loss of the lowest max hit or EHP; experience rules can raise it), the loss of the lowest max hit (and of the hardest-hit damage type when that is larger), EHP loss, clear-speed loss, the source label, the reward (pack size, item rarity, waystone drops, magic/rare monsters) and notes. Explain the top of the list in the player's words, then ask for their confirmation (rule 3).

### 2. Search regex

```bash
python3 $MM regex --assess /tmp/maps.json --avoid-tier high [--avoid "Projectiles"] [--allow "Armoured"] \
  [--min-rarity 50] [--min-pack 20] [--min-drop 50] [--min-tier 15] [--lang zh] [--samples waystones.txt] --brief
```

- The game shows rolled numbers, not tiers, so whole mod families are excluded (any roll). The regex is checked against every mod line at its low and high roll: it must catch every avoided line and nothing else, and fit in 250 characters.
- `--lang zh` uses poe2db's Simplified Chinese text. Client text can differ (Traditional Chinese, other clients): **ask the player to copy (Ctrl+C) one to three waystones from their own client** and pass them as `--samples` (blocks separated by a line `=====`). Their lines join the check, and the report says which sample would be excluded and by which line.
- `--min-*` thresholds use the English property labels (Item Rarity, Monster Pack Size, Waystone Drop Chance). For another client language, check the labels in the player's samples first.
- Always ask the player to paste the regex into the waystone stash search once and confirm the right waystones light up.
- **Give the regex exactly as the script printed it** (it is checked against every roll). To exclude or keep more families, run the script again with `--avoid` / `--allow` / `--avoid-tier`; never write or edit a regex by hand: a hand-made one is unchecked and easily drops a family the player asked to avoid.

### 3. Rank the player's waystones

```bash
python3 $MM rank --build <source> --waystones waystones.txt [--style speed] [--lang zh] --brief
```

Each waystone's mods are put into PoB together (numbers as rolled) and the formulas applied; the digest ranks by reward per risk, deadly ones last, with the experience notes.

### 4. Mod sets, and riskier maps

```bash
python3 $MM combo --assess /tmp/maps.json [--risk-cap 15] [--max-tier medium] [--max-mods 6] [--lang zh] --brief
```

- `best_within_cap`: the most rewarding prefix/suffix set (three each) whose combined loss of max hit or EHP stays under the cap, using mods up to `--max-tier`. Losses multiply; confirm a real waystone with `rank`.
- `richest_set` and `build_gap`: the most rewarding set if high-tier mods are accepted, the estimated loss, **how much max hit / EHP must grow** to keep it within the cap, and the risks PoB cannot measure in it (ask whether the player accepts them).
- **When the player wants the riskier set**, work with the other skills before recommending it: `poe2-passive-optimize` with the goal of surviving (max hit, resistances), then gear that adds max hit, EHP or maximum resistances: `poe2-gear-system` for uniques, or `poe2-budget-upgrade weights` / `plan` if installed. Re-run `assess` on the updated build and only then suggest the set.

### 5. Remember

`$KB add --kind decision` for the regex and sets the player chose; `--kind insight` for what killed them or proved safe.

## Data

`data/waystone_mods.json` was read from poe2db's waystone page (English and Simplified Chinese tabs). After a game update, read the "Waystones Mods", "Desecrated Waystone Mods" and "Level Resist Penalty" tabs again with a browser tool, keep the same structure (English and Chinese lists in the same order), and update `game_version` and `read`.
