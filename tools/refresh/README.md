# Data refresh after a game update

`refresh.py` updates the game data the skills carry, one checked step at a time. Nothing in `skills/` changes until a
person has read the report and confirmed; every apply is backed up and can be rolled back.

| Data | Source | How |
|---|---|---|
| Waystone mods (English), tiers, prefix/suffix | RePoE PoE2 export `mods.min.json` | automatic |
| Waystone mods (Chinese) | `manual/waystone_zh.json`: line templates from the previous table, numbers filled in | automatic for known lines; new lines listed in the report |
| Atlas tree (nodes, text, connections) | RePoE `passive_skill_trees/Atlas.min.json` | automatic |
| Loot filter class and base names | NeverSink's seven PoE2 filters + Path of Building bases | automatic |
| Gems, quest rewards, mod weights, uniques, passive tree | Path of Building | `git -C ~/dev/PathOfBuilding-PoE2 pull`, then `verify` |
| Resistance penalty by area level, total Atlas points | `manual/*.json` (poe2db) | a person checks |
| Gold costs, crafting rules, graphics settings, experience rules | in the scripts | a person checks (listed by `status` and in the report) |

## Steps

```bash
R=tools/refresh/refresh.py
python3 $R status                       # what each source has now; the manual checklist
python3 $R fetch repoe                  # lists files, sizes, dates; add --yes to download (same for: fetch neversink)
python3 $R build --game-version 1.0.0   # convert into tools/refresh/staging/
python3 $R check                        # validate + diff -> staging/REPORT.md (blocking items stop apply)
python3 $R apply --yes                  # after reading REPORT.md: back up, copy into skills/, update manifest.json
python3 $R verify                       # every acceptance test -> staging/VERIFY.md
python3 $R rollback --yes               # if something is wrong: restore the last backup
tools/sync_skills.sh && python3 tools/package.py
```

`check` verifies: every waystone line has Chinese text; the regex can single out every mod family in English and Chinese;
every family is rated by PoB or an experience rule; reward lines are recognised; the Atlas tree is connected from its
start; notables no mechanic pattern recognises (a new league mechanic needs a pattern); added, removed, renamed nodes;
the campaign and map-mods resistance penalty tables agree.

A failing acceptance number after `verify` is not automatically wrong: compare it with the game and PoB, then update the
test's expected value with a note. Tests that count table rows read the counts from `manifest.json`.

## Rehearsal (2026-12-10, game 0.5 data from RePoE 2026-11-19)

The converters reproduce the 0.5 tables: 93 of 93 distinct waystone mods match poe2db's text (the three families poe2db
listed but RePoE gives spawn weight 0 are dropped: extra projectiles, area of effect, rare monster extra modifier);
537 of 537 Atlas nodes match by id, name, type and connections, 51 node texts are more complete in RePoE. Apply, all
acceptance tests and rollback ran; rollback restored the files byte for byte.

RePoE states no license: files derived from it are for own use until that is cleared.

## PoE2 1.0 (2026-12-12)

What changed:
- Path of Building updated to dev `d6633d6` ("1.0 Export", 2026-12-11): 1.0 passive tree and game data. The previous commit was
  `85a2b8d` (2026-12-07); go back with `git -C ~/dev/PathOfBuilding-PoE2 checkout 85a2b8d` if needed.
- PoB 1.0 keys item bases by metadata path (`itemBases["Metadata/Items/..."]` with `name = "..."` inside). Every reader of
  `Data/Bases` (`shared/poe2item.py`, `shared/poe2mods.py`, `budget_upgrade.py`, `tools/gen_filter_names.py`) now takes the name
  field and still reads the old format.
- Loot filter names rebuilt from NeverSink 1.0.0 (`build --only filter`): Shields became Tower Shields, Crest Shields and Targes;
  new classes One/Two Hand Swords, Daggers, Traps, Coin, Wombgifts. Test fixtures in `tests/fixtures/neversink` are now 1.0.0;
  the filter test's line numbers were re-read by hand (same blocks, new lines).
- Waystone mods and the Atlas tree stay 0.5 data: RePoE has no 1.0 export yet (last 2026-11-19). `build --only` keeps a source
  without new data out instead of relabelling it.
- pob-mcp patch: `get_tree_state` also returns `treeVersion` / `latestTreeVersion`. Coach, passive and boss-loadout reports carry
  `tree_version` and say when a build is on an older tree; they attach a doryani planner link when every point connects.
- Bug found by the run: `skill_gems.py` let a swap take Spirit further over the total when the build was already over it (a
  balanced-focus swap went from 10 to 155 over). Fixed (never worse than the baseline) and covered by a new check.

Known: PoB `d6633d6` re-exported the 0.5 tree, and builds saved on 0.5 now load with most points missing (the Pathfinder fixture:
24 of 164; with the `b9e4a10` version of `TreeData/0_5/tree.lua` all 163 load). Until PoB fixes that, every acceptance check that
compares numbers of a 0.5 fixture fails for that reason, not because of the skills: budget, campaign (best reward), coach and
gems (baseline numbers), gear, item (baseline), loadout (no weapon-set points left), map-mods (Lich fallback), meta cross-check
and passive (the main skill now deals almost nothing, so the tool asks for it). Next step: real 1.0 characters from poe.ninja as
fixtures (the new league had 0 characters on poe.ninja at 2026-12-12 04:00 JST), then regenerate the expected numbers.

### Data synced to 1.0 after launch (2026-12-12)
| Data | 1.0 status |
|---|---|
| Path of Building (tree, gems, items, mods, uniques, quest rewards, trade stats) | dev `d6633d6` (1.0 Export) |
| Loot filter class and base names | NeverSink 1.0.0 + PoB 1.0 bases; the skill's own NeverSink cache (`~/.poe2-skills/neversink`) now refreshes itself when its version does not match the game version or it is older than 3 days |
| Atlas tree | 1.0 tree from poe2db's planner data (`build --only atlas --atlas-poe2db <data_us.json>`; same rules as the 0.5 table, which it reproduces apart from poe2db's own later edits): 282 nodes, all connected, 0 notables without a mechanic |
| Waystone mods, desecrated mods, resistance penalty | unchanged in 1.0: poe2db's Waystones page matches every visible line and reward, and the patch notes list no waystone change; re-stamped 1.0. Chinese lines kept (poe2db/cn has no waystone mod tab today) |
| Atlas points | 123 (poe2db 1.0 data) |
| Currency Exchange gold costs, basic orb rules | no change in the 1.0 patch notes |
| Graphics setting keys | not checked: needs a settings file from a 1.0 client |
| Result caches (`poe2kb`) | keys now include the PoB commit and the skill's own files, so an update never serves a result computed on older data; the test rows from this refresh were removed from `~/.poe2-skills/kb.sqlite` (backup next to it) |
