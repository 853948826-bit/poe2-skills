## Boss and clear setups

When the player bosses with a build tuned for mapping (or asks for a bossing tree):

1. **Ask first:** which boss tier (`Boss`, `Pinnacle`, `Uber`; PoB's PoE2 default for the enemy is Pinnacle), whether they can put the same weapons on both weapon sets, and whether a respec is acceptable or only a free swap.
2. **Weapon-set loadout (free to switch in game):**
   ```bash
   python3 $LO plan --build <source> [--boss Pinnacle] [--focus dps:0.6 maxhit:0.4] [--lang zh] --brief --out /tmp/loadout.json
   ```
   The main tree stays; the active weapon set's passives are re-planned for the boss with the same number of points. The digest gives the swaps, the boss loadout's change against the boss, and what it would cost if used for clearing (enemy set to ordinary monsters). The player keeps the current allocation on one weapon set and allocates the boss loadout on the other, with the same weapons there; `boss_loadout.pob_code` holds the boss version to check in PoB. About 5-7 minutes. Read `setup_cost` to the player: if the other weapon set already has points (`other_set_points`), changing them to the boss loadout is a one-time respec that costs gold; only switching afterwards is free. Never call the whole setup free.
3. **Full boss tree (a respec):** `python3 $T --build <source> --boss Pinnacle [--max-respec-points N] --brief`: the usual optimiser with the enemy set to the boss and the focus on single-target DPS and max hit. Report the points to respec; the gold cost is not known to the script.
4. **Limits to say out loud:** PoB's boss presets are from PoE1, so the script cannot say whether a given PoE2 boss is beatable; it scores single-target damage and the weakest max hit against a boss-tier enemy. Damage over time, boss mechanics and movement are [Experience-based].

## Report fields

`main_skill`, `focus`, `limits`; `baseline_problems`, `baseline_metrics` → `final_metrics`; `final_effect` (change from the original: DPS and EHP in %, other focus metrics as weighted %); `swaps`; `net_change`; `lowest_value_nodes`; `best_additions`; `keystone_ideas` (diagnose mode only); `peers`; `points` (`respecced` = points refunded); `warnings`; `final_pob_code` (only when something changed).

## With the pob2 MCP connected

Use its tools (`load_build`, `alloc_node`, `dealloc_node`, `equip_item_raw`, `add_gem`, `set_config`, `get_stats`) to fine-tune on the player's request or to verify [Experience-based] advice, then `export_build` for a new code.
