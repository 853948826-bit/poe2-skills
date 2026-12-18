---
name: poe2-passive-optimize
description: Path of Exile 2 (PoE2) passive-tree diagnosis and respec, done together with the player. Starts from real play problems (can't kill things, can't survive, keeps getting frozen or stunned, runs out of mana, wonders if there is a better approach) and combines the real Path of Building engine, poe.ninja data on similar players, and game knowledge. Keeps the point total fixed and lets the player approve every change. Also plans boss and clear setups - weapon-set passives re-planned for a boss fight so swapping weapons switches between them, or a full boss tree. Use for PoE2 passive tree optimisation, respec, which nodes to change, why a build feels weak, a bossing tree, or weapon-set passive loadouts. 流放之路2（PoE2）天赋树诊断与优化，和玩家一起完成，用于天赋优化、洗点、加点、天赋树怎么改、BD 哪里不行、打 Boss 和清图两套天赋、武器切换天赋。
---

# PoE2 passive-tree diagnosis and respec (human in the loop)

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **The player decides; you bring evidence.** Never pick the direction for them, and never present one calculation as the final answer. For every change, state the gain and the cost and let the player choose.
2. **Label every claim with its source, and keep the three apart:**
   - [PoB-calculated]: numbers from the script, produced by the Path of Building engine. Quote them as they are.
   - [Peer data]: statistics from poe.ninja players with the same ascendancy and main skill. They show what others do, not what is better.
   - [Experience-based]: your own advice from game mechanics. Say it is not verified by PoB. If the `pob2` MCP is connected, verify it there first and relabel it [PoB-calculated].
3. **Do not invent facts.** Describe PoB's assumptions only from the report: `pob_config_overrides`, plus the fact that unset options use PoB defaults (default enemy: Pinnacle boss). Do not claim buffs, charges or enemy states that are not in the report. Get class and ascendancy names right (for example Ranger is a class; Pathfinder and Deadeye are its ascendancies).
4. **Ask about value PoB cannot see.** Movement speed, flasks and charms, rarity, feel, dodge roll and similar stats show up as zero value in PoB. Every node listed in `check_with_player` must be confirmed with the player before it is removed.
5. **Reply in the player's language.** When replying in Chinese, run the script with `--lang zh` and use the official in-game Chinese terms. If you are not sure of an official translation of a node or item name, keep the English name; never make one up.
6. **Read the web like a visitor.** Prices and listings come from pages a person opens in a browser tool (poe.ninja, the official trade site) or from the player. Never call the trade site's API (`pathofexile.com/api/trade2/...`), undocumented poe.ninja or third-party APIs, and never send a made-up User-Agent: GGG's terms forbid undocumented endpoints. If a security check appears, the player completes it. Without a browser tool, ask the player for the prices.
7. **Game version.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China) and Path of Building has the 1.0 passive tree and game data. A build saved before 1.0 keeps its old tree in PoB until it is converted, and 0.5 trees mostly do not connect on 1.0 (jewel sockets moved off the attribute paths): when a report gives `tree_version` other than `1_0`, say the tree is the old one and suggest re-importing the character or converting the tree in PoB before planning a respec.
8. **Planner links.** Reports carry `planner_before` / `planner_after` (respec) or `planner` (boss loadout: the two weapon sets). When one has a `url`, offer it so the player can see the tree in the online 1.0 planner (doryani, bilingual); when it says the points would not connect, do not give a link: give the PoB code.

## Requirements

pob-mcp and the PoB PoE2 source must be installed locally, plus `uv`. Defaults are `~/dev/pob-mcp` and `~/dev/PathOfBuilding-PoE2`; override them with the environment variables `POB_MCP_DIR` and `POB_MCP_SOURCE_DIR`. The script switches into pob-mcp's environment by itself, so no MCP connection is needed.

The script is `<this skill's folder>/scripts/tree_respec.py`, called `$T` below (boss and clear loadouts: `scripts/loadout.py`, `$LO`); the memory tool next to it, `scripts/poe2kb.py`, is `$KB`. Always pass `--brief`: the script then prints a short digest (about 1k tokens) and writes the full JSON to `--out` (or a temp file whose path it prints).

## Memory and token budget

Long sessions get expensive when the agent re-computes, re-reads full reports and re-asks the player. Avoid all three:
1. **Recall before asking.** Run `python3 $KB search "<player's words, character or build name>"`; once a `build_id` is known (every digest starts with it), run `python3 $KB profile --build <id>`. Reuse what is already confirmed (main skill, content, things to keep, budget, rejected steps) and confirm it in one line instead of asking again.
2. **Read the digest, not the report.** Open the full JSON only for a specific field you need (for example `final_pob_code` at hand-over), never the whole file.
3. **Do not recompute.** The same build with the same options is cached and returns instantly (`cache=hit`). Do not rerun to double-check; use `--no-cache` only when the player changed the build in PoB.
4. **Write down what the player decides**, right after they say it:
   - `python3 $KB add --kind profile --build <id> --title "<short>" "<fact>"` for main skill, content, things to keep, respec budget;
   - `--kind decision` for each accepted or rejected step;
   - `--kind insight` for a finding worth reusing later (for example "weakest hit is physical; gear energy shield helps more than tree points").

## Workflow

### 1. Learn the player's situation

Ask for whatever is still missing, in one message of at most five questions. Skip anything the player already told you. **Ask these even if the main skill looks clear.**
- **Build source**: a PoB code, a pobb.in or similar link, a poe.ninja character (a `pob2://poeninja/...` link, or `https://poe.ninja/poe2/pob/overview/code?account=<Name-1234>&name=<character>&overview=<league, e.g. forbidden-rites>`), an `.xml` file, or a text file holding a code.
- **What goes wrong in play**, in their own words; map it with the table below.
- **What they mostly play**: mapping or bossing, softcore or hardcore.
- **What must not change**: for example movement speed they took on purpose, a keystone, a play style.
- **How many points they are willing to respec** (respecs cost gold).

| The player says | `--focus` | Notes |
|---|---|---|
| Can't kill things, slow clear, bosses take forever | `dps` | Bossing uses PoB's default enemy; for mostly mapping add `--config enemyIsBoss=None` |
| Can't survive, health keeps draining | `ehp` | Overall effective HP |
| Gets one-shot | `maxhit`, or a damage type: `hit_physical` / `hit_chaos` / `hit_fire` / `hit_cold` / `hit_lightning` | The diagnosis names the weakest type |
| Keeps getting frozen / stunned / shocked / ignited / chilled / bleeding / poisoned | `freeze` / `stun` / `shock` / `ignite` / `chill` / `bleed` / `poison`; all elemental ailments: `ailment` | Combines avoidance, ailment threshold and duration |
| Runs out of mana after a few casts | `mana` | Mana recovery per second ÷ mana cost per second; aim for ≥ 100% |
| Several problems | combine, e.g. `--focus dps:0.6 maxhit:0.4` | The number after the colon is the weight |
| No specific problem, just wants it stronger | `--goal balanced` (DPS and EHP weighted equally) | |

### 2. Confirm the main damage skill

If the output contains `need_main_skill: true`, PoB's selected main skill is probably not what really deals the damage (its DPS is tiny, or another skill deals more). **Do not guess.** Show the player the top entries of `main_skill_candidates` (names and DPS), ask which one is their real damage, and rerun with `--main-skill <name or id>`. If the player says it is a tank, support or minion build whose damage PoB cannot model, use a focus without `dps`, such as `--goal defence`.

To list the candidates on their own: `python3 $T --build <source> --list-skills --brief`. Once the player names the skill, save it: `python3 $KB add --kind profile --build <id> --title "main skill" "<skill>"`.

### 3. Diagnose (change nothing yet)

```bash
python3 $T --build <source> --diagnose --focus <metrics> [--main-skill X] [--peers <file>] [--lang zh] --brief --out /tmp/diag.json
```

**Similar players (strongly recommended):**
- If you have a browser tool, open `https://poe.ninja/poe2/builds/<league>?class=<ascendancy>&skills=<main skill>` the way a normal visitor would. Take 10–20 characters from the list, write one poe.ninja link per line in the format above, and pass the file to `--peers`. Do not call poe.ninja's `/api/protected/` endpoints.
- Without a browser tool, ask the player for a few reference builds (links or codes).

Walk the player through:
- **Problems in the current build** (`baseline_problems`): uncapped resistances, missing attributes, mana that cannot keep up, the damage type that one-shots them, 0% ailment avoidance. Start with what matches their complaint.
- **PoB's assumptions** (`pob_config_overrides`; unset options use defaults): ask whether this matches what they actually play. If it does not, rerun with `--config var=value`.
- **Least valuable nodes** (`lowest_value_nodes`): what each metric loses if they are removed. Ask separately about anything in `check_with_player`.
- **Best notables** (`best_additions`) and **keystone ideas** (`keystone_ideas`): approaches the player may not know about. Keystones are big changes; only after the player agrees, rerun with `--allow-keystones`.
- **Peers** (`peers`): nodes most peers take that the player lacks (`popular_you_lack`); nodes the player takes that few peers do (`yours_rare_among_peers`), which may be a personal choice such as stacked movement speed, so ask; and percentiles among peers (`stat_percentiles`).
- **[Experience-based] ideas beyond PoB**: gear (resistances, ailment-avoidance mods), flasks and charms, gems (for example mana-cost supports), ascendancy nodes and play habits that fit their problem, marked as not verified by PoB.

Then let the player settle the direction (focus), what to keep, nodes they do not want (`--exclude-add`) and the respec budget (`--max-respec-points`). Players name what to keep by category ("keep my movement speed", "don't touch the curse nodes"): pass it as `--protect-stat "Movement Speed"` (a case-insensitive pattern matched against node stats), which locks every allocated node with that stat, and read `protected_nodes` back to the player to confirm. Use `--protect <name or id>` for single nodes.

### 4. Compute a plan

```bash
python3 $T --build <source> --focus <...> [--main-skill X] [--config ...] [--protect name-or-id ...] [--protect-stat pattern ...] \
  [--exclude-add name-or-id ...] [--max-respec-points N] [--max-dps-loss 0.05] [--max-ehp-loss 0.05] [--lang zh] --brief --out /tmp/plan.json
```

Takes 1–3 minutes and uses several CPU cores. Run one plan for the constraints the player gave; do not compute extra variants (bigger budgets, other focuses) unless the player asks, since each run costs minutes. Default limits: DPS and EHP, when not in the focus, may drop by at most 5%; resistances, attribute requirements and Spirit never get worse than before; the main-tree point total never grows; weapon-set passives, ascendancy, jewel sockets and (by default) keystones are never touched.

### 5. Confirm step by step

Go through `swaps` one at a time: the notable added (`add.stats`) and its path cost, what was removed (`removed.notables`, `removed.small_node_stats`), and the running change of every metric (`after`). Anything in `removed.check_with_player` must be asked about.

When the player rejects a step, put unwanted additions in `--exclude-add` and nodes to keep in `--protect`, then rerun step 4. Repeat until they are happy.

### 6. Hand over

- Give `final_pob_code` and ask the player to import it into PoB and check it.
- List the in-game respec order: what to refund first, what to take after. PoB picks the first option on newly allocated attribute nodes (`attribute_nodes_added`); in game the player chooses Strength, Dexterity or Intelligence to fit their gear.
- In the summary, keep [PoB-calculated] gains apart from [Experience-based] advice.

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

## When things go wrong

- `warnings` not empty: tell the player first.
- `swaps` empty: nothing improved under the current limits. Still present the diagnosis, then discuss loosening limits (a higher `--max-dps-loss`, allowing keystones) or another focus.
- `baseline_constraint_issues` not empty: the build already has unmet attribute requirements, uncapped resistances or similar; explain that first.
- Load failure (zlib, unparsed URL): ask for another source, such as a pasted PoB code or an exported `.xml`.
- Some reference builds fail (`peers.failures`): usually private or deleted characters. Continue with the rest and say how many were compared.

## With the pob2 MCP connected

Use its tools (`load_build`, `alloc_node`, `dealloc_node`, `equip_item_raw`, `add_gem`, `set_config`, `get_stats`) to fine-tune on the player's request or to verify [Experience-based] advice, then `export_build` for a new code.
