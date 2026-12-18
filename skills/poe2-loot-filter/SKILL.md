---
name: poe2-loot-filter
description: Path of Exile 2 (PoE2) loot filter help with the player. Builds a filter on NeverSink's PoE2 filter (MIT) with a personal layer on top (highlight item-level 82+ bases the build uses, show chosen items, hide unused weapon classes), validates any .filter file line by line, and explains why a pasted item is shown or hidden and with what style. Use for loot filter setup, which strictness to pick, filter errors, or questions like why an item is hidden or not highlighted. 流放之路2（PoE2）物品过滤器：按 BD 定制过滤器、选严格度、检查过滤器报错、某件物品为什么被隐藏或没高亮。
---

# PoE2 loot filter (human in the loop)

Choose a new .filter path. Existing files are protected. A null visible result means the copied text is inconclusive. Ask for English text or check in the client.


## Rules

1. **The player decides; you bring evidence.** Learn their stage, build and preferences before generating anything, and show what the personal layer does before they install it.
2. **Label sources.** [Filter-checked] for what `filter_tool.py` reports (validation, which block decides an item); [NeverSink] for behaviour that comes from NeverSink's filter; [Experience-based] for your own advice (which strictness fits, what to hide), not verified in game.
3. **Never overwrite the player's files.** Write new filters under a new name and tell the player where to put them. Ask before touching any existing filter.
4. **Credit NeverSink.** The generated header names NeverSink's filter (MIT, NeverSinkDev); keep it.
5. **Game version.** Class and base names come from NeverSink's 1.0.0 filter and PoB's 1.0 bases (2026-12-12): shields are now three classes (Tower Shields, Crest Shields, Targes), and swords, daggers and traps are new. Base types NeverSink does not list yet show up as validation warnings (not errors); rebuild with `--refresh` after NeverSink updates.
6. **Reply in the player's language** and use official in-game terms; keep English item names when unsure of the official translation.

## Requirements

Python 3 only (no Path of Building needed). The script is `scripts/filter_tool.py` in this skill's folder (`$F` below). The memory tool `scripts/poe2kb.py` (`$KB`) works as in the other poe2 skills.

## Workflow

### 1. Learn the situation (recall first)

Run `python3 $KB search "filter <player or build>"`. Then ask for whatever is still missing, in one message of at most four questions:
- **Stage**: campaign, early maps, endgame, or farming a specific strategy.
- **Build**: which weapon types and armour bases it uses (or the build source, so the `poe2-gear-system` / `poe2-meta-builds` skills can list them).
- **Preferences**: items that must always show, classes they never want to see, how loud beams and sounds should be.
- **Current filter**: none, a NeverSink strictness, or their own `.filter` file.

[Experience-based] strictness guide: campaign → `SOFT` or `REGULAR`; early maps → `SEMI-STRICT`; established endgame → `STRICT` and above. Let the player choose.

### 2. Build their filter

```bash
python3 $F build --base <SEMI-STRICT | STRICT | 0-6 | path/to/file.filter> --out "<new name>.filter" \
  [--from-meta meta.json] [--build-bases "Feathered Raiment" ...] [--min-ilvl 82] \
  [--build-uniques-bases <base types of wanted uniques> ...] [--always-show "Divine Orb" ...] \
  [--hide-classes Crossbows Spears] [--hide-from-area 65] [--refresh]
```

- `--from-meta` takes the rare bases similar players wear from a `poe2-meta-builds` report; `--build-bases` adds or replaces them by hand.
- The personal layer goes on top of the NeverSink file. Build bases at the chosen item level show large with a cyan beam; `--hide-classes` hides only normal and magic items of those classes from the given area level, never rares or uniques.
- The output reports `overlay_errors` / `total_errors`; both must be 0 before you hand the file over. Explain each overlay block to the player in plain words.

### 3. "Why is this item hidden / not highlighted?"

Ask the player to hover the item in game and copy it (Ctrl+C), save the text to a file, and run:

```bash
python3 $F test "<their filter>.filter" --item item.txt --area-level <area level where it dropped>
```

The result gives `decided_by_line` (the block that decides), `visible`, the final `style`, the `chain` of blocks that applied (blocks with `Continue` add styles and pass on), and `uncertain_earlier_blocks`: blocks that would have decided instead if the item had a property the copied text cannot show (for example its size, or an unidentified tier). Read the deciding block back to the player and say how to change it.

### 4. Check a filter for mistakes

```bash
python3 $F validate "<file>.filter"
```

Errors (unknown keywords, values out of range, lines outside a block) stop the game from loading the filter; warnings flag likely problems (unknown class or base names, conditions that are probably PoE1-only).

### 5. Install and remember

The filter files go in the game's filter folder. On Windows that is `Documents\My Games\Path of Exile 2\`. If you are not sure where it is on the player's system, ask them where their existing filters are. The player then selects the filter in the game's options. Save their choices: `python3 $KB add --kind profile --build "filter" --title "filter setup" "<strictness, overlay options, file name>"`.
