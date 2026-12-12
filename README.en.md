# poe2-skills 2026.12.12 (lite)

Path of Exile 2 skills for AI agents: Claude Code, WorkBuddy and DeepSeek Harness (dsh). Each skill works with the player:
it asks first, computes with the real Path of Building engine where it can, labels every claim by source, and lets the
player decide. The skills never trade, buy or log in for the player.

Lite: every skill except the market and trading ones (stockpiling, flipping, budget gear purchases).

## Skills

| Skill | Needs | What it does |
|---|---|---|
| `poe2-atlas-tree` | - | Path of Exile 2 (PoE2) Atlas passive tree planning with the player. From the Atlas points they have, how they map (speed, bossing, sustain) and the league mechanics they like or avoid (Breach, Delirium, Ritual, Expedition, Abyss, Temple, Essences, Strongboxes, Shrines, Rogue Exiles, Azmeri Spirits, Summoning Circles, biomes, Tablets), plans which nodes to take and in what order, in stages for future points; flags nodes that make monsters stronger so the map-mods skill can check the build survives; compares with a reference tree. Use for Atlas tree, atlas points, which mechanic to farm, or juicing maps. |
| `poe2-campaign` | PoB | Path of Exile 2 (PoE2) campaign and leveling guide tailored to the player's target build, using Path of Building's data and engine. Lists every permanent campaign reward per act (resistances, Spirit, life, passive points, choice rewards) and tries each choice reward in PoB to say which suits this build; gives the character level each of the build's gems first works at (gem tier) with same-element stand-ins before that; orders ascendancy points and key notables by how much the build loses without them; tracks passive points and resistance penalty by act; and from the player's current level gives the next steps. Use for leveling, campaign route, what to pick from quest rewards, which skill to use before the main one, or ascendancy order. |
| `poe2-coach` | PoB | Path of Exile 2 (PoE2) coach and starting point for the poe2 skills. When a player describes a situation in their own words (my build feels weak, I keep dying, what should I do next, help me with PoE2), it asks the few questions that matter, keeps a short player profile, runs a quick Path of Building checkup of the build (damage, EHP, max hit per damage type, resistances, attributes, Spirit, mana, speed) and hands over to the right specialist skill - or a chain of them - among those installed. Use when the request is broad, mixes several topics, or names no specific tool. |
| `poe2-gear-system` | PoB | Path of Exile 2 (PoE2) gear system planning with the player. Tries candidate uniques slot by slot in the Path of Building engine (popular ones from a meta analysis, or every unique PoB knows), shows what each swap gains and costs, which new gaps it opens (resistances, attributes, Spirit) and which current mods would be lost, then plans a whole set and lists what the remaining rare slots must cover. Use for which uniques to build around, what to buy next for a build, gear upgrade plans within a budget, or why a swap made the character weaker. |
| `poe2-graphics` | - | Path of Exile 2 (PoE2) graphics settings tuned with the player. Asks for the hardware, monitor and goal (frame rate, picture quality, clear view of monster skills in fights, battery life) and current problems (crashes, stutter, input lag), reads the player's own settings file, proposes changes with reasons, and - only after the player agrees and with the game closed - applies them with a timestamped backup and a one-command restore. Only well-understood settings that already exist in the file are changed; everything else is advice for the in-game menu. Use for PoE2 FPS, lag, stutter, crashes, best settings, or a laptop running hot. |
| `poe2-item-check` | PoB | Path of Exile 2 (PoE2) item check with the player. Reads an item the player copied in game (Ctrl+C, or Ctrl+Alt+C with tiers), swaps it into their build in Path of Building and shows what it changes (DPS, EHP, max hit, resistances, attributes, Spirit, mods lost), rates every mod by tier on that base, counts open affix slots, and - in the full edition - finds the mods that carry its value, writes a trade search the player opens, and turns comparable listings the player copies back into an asking price and a keep, sell or salvage call. Use for is this item good, is it an upgrade, what tier is this mod, what is this worth, or how much to sell it for. |
| `poe2-loot-filter` | - | Path of Exile 2 (PoE2) loot filter help with the player. Builds a filter on NeverSink's PoE2 filter (MIT) with a personal layer on top (highlight item-level 82+ bases the build uses, show chosen items, hide unused weapon classes), validates any .filter file line by line, and explains why a pasted item is shown or hidden and with what style. Use for loot filter setup, which strictness to pick, filter errors, or questions like why an item is hidden or not highlighted. |
| `poe2-map-mods` | PoB | Path of Exile 2 (PoE2) waystone mods against the player's own build, done with the player. Rates every waystone mod for this build (Path of Building calculation where PoB can model it - max resistances, penetration, monster crit and resistances, extra damage, monster damage and life - and labelled experience rules for the rest, adjusted to the build), shows each mod's reward, writes the in-game waystone search regex (English or Chinese, checked so it catches every roll of the avoided mods and nothing else), ranks the player's waystones, and finds the richest mod set the build can carry - or how much tougher the build must get for a riskier one. Use for which map mods to avoid, waystone regex, which waystones to run, juicing maps, or why maps feel deadly. |
| `poe2-meta-builds` | PoB | Path of Exile 2 (PoE2) meta build analysis with the player. Reads what poe.ninja shows for a class and skill, loads 10-20 real characters into the Path of Building engine, and reports what the archetype has in common (keystones, notables, support gems, uniques and bases per slot, DPS / EHP / max hit / mana / movement speed spread). Can compare the player's own build against it. Use when the player asks what is popular or strong, which build to play, what top players of a build use, or how their build differs from others. |
| `poe2-passive-optimize` | PoB | Path of Exile 2 (PoE2) passive-tree diagnosis and respec, done together with the player. Starts from real play problems (can't kill things, can't survive, keeps getting frozen or stunned, runs out of mana, wonders if there is a better approach) and combines the real Path of Building engine, poe.ninja data on similar players, and game knowledge. Keeps the point total fixed and lets the player approve every change. Also plans boss and clear setups - weapon-set passives re-planned for a boss fight so swapping weapons switches between them, or a full boss tree. Use for PoE2 passive tree optimisation, respec, which nodes to change, why a build feels weak, a bossing tree, or weapon-set passive loadouts. |
| `poe2-skill-gems` | PoB | Path of Exile 2 (PoE2) skill gem and support gem setup with the player, on the Path of Building engine. For every skill group it measures what each current support is worth, lists the supports that group can take (PoB's own compatibility check), and finds the swaps that gain the most - damage skills on their own DPS, buffs and auras on the main skill's DPS and EHP - while keeping Spirit within the total, lineage supports once per character and no duplicates in a group. Supports PoB cannot value (triggers, energy, mana, utility) are kept and put to the player. Use for which supports to use, best support gems for a skill, gem links, or whether a support is doing anything. |

"PoB" = needs Path of Building and pob-mcp set up once (below). "PoB data" = only its crafting part reads PoB's data files.
The others need only Python 3.9+.

## Install

```bash
unzip poe2-skills-lite-2026.12.12.zip && cd poe2-skills-lite-2026.12.12
python3 install.py              # every agent found: ~/.claude/skills, ~/.workbuddy/skills, ~/.agents/skills
python3 install.py --dry-run    # see first what it would change
```
An installed skill with the same name is first moved to `~/.poe2-skills/backup/<time>/`; other skills are not touched.
Not used to a terminal? Give `AI安装指引.md` (agent install guide, in Chinese) to your agent and ask it to install from it; it asks
before each change and runs `python3 install.py --doctor` at the end. Player community (QQ group): 1049254540.
Lite edition source: https://github.com/853948826-bit/poe2-skills
Then ask your agent in plain words, for example "my build keeps getting one-shot in maps" or "make me a loot filter".

## Requirements (skills marked PoB)

```bash
# 1. tools
brew install luajit uv            # Linux: luajit libluajit-5.1-dev, and uv from astral.sh

# 2. Path of Building (PoE2) source; a sparse checkout without images is enough
git clone --filter=blob:none --no-checkout --depth 1 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2.git ~/dev/PathOfBuilding-PoE2
cd ~/dev/PathOfBuilding-PoE2 && git sparse-checkout init --no-cone
printf '%s\n' '/src/' '/runtime/lua/' '!*.png' '!*.dds' '!*.zst' '!*.jpg' '!*.webp' '!*.dll' > .git/info/sparse-checkout && git checkout dev

# 3. lua-utf8 native module
git clone --depth 1 https://github.com/starwing/luautf8.git ~/dev/third_party/luautf8
cc -O2 -fPIC -bundle -undefined dynamic_lookup -I"$(brew --prefix luajit)/include/luajit-2.1" \
   ~/dev/third_party/luautf8/lutf8lib.c -o ~/dev/PathOfBuilding-PoE2/runtime/lua-utf8.so   # Linux: -shared instead of -bundle -undefined dynamic_lookup

# 4. pob-mcp with the fixes shipped in this package (run from the unzipped folder)
PKG="$PWD"
git clone https://github.com/juddisjudd/pob-mcp.git ~/dev/pob-mcp
cd ~/dev/pob-mcp && git checkout "$(cat "$PKG/pob-mcp/BASE_COMMIT")" && git apply "$PKG/pob-mcp/pob-mcp-fixes.patch" && uv sync
```
Other locations: set `POB_MCP_DIR` and `POB_MCP_SOURCE_DIR`. Tested on macOS (Apple Silicon); Linux should work the same way; Windows is not tested yet.

## Game version

PoE2 1.0 launched on 2026-12-11 (PST). Calculations use Path of Building's PoE2 1.0 data (passive tree, gems, items; PoB dev
2026-12-11) and loot filter names follow NeverSink's 1.0.0 filter. A build saved before 1.0 keeps its old passive tree in PoB until
it is converted; the skills point this out. The Atlas tree is the 1.0 tree (poe2db) and the waystone mod table was checked against
1.0 (no changes in 1.0).

## Memory

The skills keep a small local memory in `~/.poe2-skills/kb.sqlite` (set `POE2_KB_PATH` to use another file).

## Data, fair use, license

Waystone modifiers (English and Chinese) and the Atlas passive tree come from poe2db.tw (https://poe2db.tw), with thanks; see NOTICE.md.
MIT license (LICENSE). Not affiliated with or endorsed by Grinding Gear Games, poe.ninja, poe2db or the
Path of Building team.

## Repository layout

`skills/` (11 skills, each with its shared modules), `install.py` (install, `--dry-run`, `--doctor`), `使用说明.md` (player guide,
Chinese), `AI安装指引.md` (install guide for an agent, Chinese), `pob-mcp/` (patch), `shared/` (shared module sources; run
`tools/sync_skills.sh` after changing them), `tools/` (data refresh after a game update, packaging, sync, generators).
The acceptance tests use real players' characters and are not published. The full edition (three market skills) is shared in
the community QQ group 1049254540.
