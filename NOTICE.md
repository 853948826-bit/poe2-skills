# Notices

- **Path of Building (PoE2)** and **pob-mcp** are MIT-licensed by their authors. They are not bundled; `pob-mcp/` holds a
  patch with fixes to pob-mcp at the commit in `pob-mcp/BASE_COMMIT`.
- **NeverSink's PoE2 loot filter** (MIT, NeverSinkDev) is downloaded by `poe2-loot-filter` from NeverSink's GitHub when a
  filter is built; generated filters keep NeverSink's credit. `poe2_filter_names.json` lists item class and base names taken
  from that filter and from Path of Building's base data.
- **poe2db.tw** (https://poe2db.tw), with thanks: the waystone modifier list in English and Simplified Chinese
  (`poe2-map-mods/data/waystone_mods.json`, read 2026-12-09, checked against game 1.0 on 2026-12-12) and the Atlas passive tree
  (`poe2-atlas-tree/data/atlas_tree.json`, game 1.0, read 2026-12-12) come from poe2db and are included with credit to poe2db.
- **Grinding Gear Games' passive tree export** (github.com/grindinggear/poe2-skilltree-export, 1.0.0): `skilltree_1_0_0.json`
  is a compact graph of it, used to check links to the online planner. The game data itself belongs to Grinding Gear Games.
- Game names and text belong to **Grinding Gear Games**. This project is not affiliated with or endorsed by Grinding Gear
  Games, poe.ninja, poe2db or the Path of Building team.
- Online data is read the way a visitor reads it: poe.ninja pages and its public PoB export, the official trade site in a
  browser. The skills never call the trade site's API or other undocumented endpoints.

- **Bundled game data and where it came from:**
  - `poe2-map-mods/data/waystone_mods.json`: https://poe2db.tw/us/Waystones (Waystones Mods, Desecrated Waystone Mods, Level Resist Penalty tabs) (read 2026-12-12, game 1.0.0 (checked 2026-12-12: poe2db's Waystones page matches every visible line and reward of this table, and the 1.0 patch notes list no waystone mod changes; the table was first read 2026-12-09 for 0.5))
  - `poe2-atlas-tree/data/atlas_tree.json`: poe2db.tw Atlas tree planner data (data_us.json, game 1.0.0) (read 2026-12-12, game 1.0.0)
  - `poe2-loot-filter/scripts/poe2_filter_names.json`: NeverSink PoE2 filter (MIT) + PathOfBuilding-PoE2 Data/Bases (read 2026-12-12, game 1.0.0)
  - `shared/skilltree_1_0_0.json`: https://github.com/grindinggear/poe2-skilltree-export (data.json, tag 1.0.0), compacted by tools/gen_skilltree.py (read 2026-12-11, game 1.0.0)
