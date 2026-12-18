---
name: poe2-atlas-tree
description: Path of Exile 2 (PoE2) Atlas passive tree planning with the player. From the Atlas points they have, how they map (speed, bossing, sustain) and the league mechanics they like or avoid (Breach, Delirium, Ritual, Expedition, Abyss, Temple, Essences, Strongboxes, Shrines, Rogue Exiles, Azmeri Spirits, Summoning Circles, biomes, Tablets), plans which nodes to take and in what order, in stages for future points; flags nodes that make monsters stronger so the map-mods skill can check the build survives; compares with a reference tree. Use for Atlas tree, atlas points, which mechanic to farm, or juicing maps. 流放之路2（PoE2）异界地图天赋：按已有点数和玩法偏好规划异界天赋树路线、分阶段加点、与地图词缀联动、对比参考天赋树。
---

# PoE2 Atlas tree (human in the loop)

Use --points for the current total budget. Give all desired milestones with --stages in a single run. Future stages share that route. Confirm unknown names and separate mechanic pools before spending. A rejected path needs a new point count or a corrected list.


## Rules

1. **Ask first**, in one message: how many Atlas points they have now (and which notables are already taken, by name); how they map (speed clearing, bossing, map sustain); which league mechanics they enjoy or avoid; trade or SSF (what they will sell decides which mechanics pay).
2. **Labels.** Node texts and connections are [Game data] (poe2db, game 1.0, read 2026-12-12). Which nodes matter for the player's goal is a [Rule-based] score (keystone 3, notable 2, small 1; liked mechanic ×1, general rewards by style, other mechanics ×0.1, avoided 0) and the route is greedy, not a proven optimum: say so. Profit claims are [Experience-based].
3. **Harder monsters.** Nodes that add monster modifiers, effectiveness or extra rare monsters are flagged (`!`). Before recommending them, run `poe2-map-mods assess` on the player's build and check the extra danger is acceptable; if not, take them later or improve the build first (passive and gear skills).
4. **Version.** The Atlas data is game 1.0 (poe2db's Atlas planner data, read 2026-12-12): the 1.0 tree is a new tree (282 nodes against 538 in 0.5), so reference trees from 0.5 do not apply. Start nodes are counted as free and the game may give mechanic sub-trees their own points: confirm with the player. After 1.0, refresh the data (see Data).

## Requirements

Python 3 only. Script: `scripts/atlas_tree.py` (`$A`); data: `data/atlas_tree.json`.

## Workflow

1. **Explore** (optional): `python3 $A show --mechanic delirium` lists the notables and keystones of a mechanic or reward category with their text.
2. **Plan**:

```bash
python3 $A plan --points 40 --mechanics delirium breach [--avoid ritual] --style speed \
  [--allocated "Come on! Face me!" "Breeding Program"] [--stages 20 40 60 80] [--reference ref.txt] [--lang zh] --brief --out /tmp/atlas.json
```

   The digest lists, in order, each notable/keystone with the point count it is reached at, its mechanic or reward type and text; then what to have taken by each stage; then flagged harder nodes; then, with `--reference` (one node name per line, for example from a guide or a friend), the overlap and the notable differences. Names the script cannot match are listed: ask the player to check spelling.
3. **Explain** the first stage in the player's words (why these nodes for their mechanics and style), check flagged nodes with the map-mods skill, and confirm before they spend points.
4. **Remember**: `$KB add --kind profile --title "atlas" "<points, mechanics, style, nodes taken>"` (memory tool from another poe2 skill).

## Data

`data/atlas_tree.json` holds node id, name, type (K keystone, N notable, s small, S root), text and connections, reduced from poe2db's Atlas tree data file (`https://poe2db.tw/data/atlas-skill-tree/<version>/data_us.json`, loaded by its page `https://poe2db.tw/us/atlas-skill-tree/`). To refresh after a patch: open that page in a browser tool, reduce the loaded data to the same five fields with a short script in the page, and save it with the new version in the file name; ask the player before downloading files.
