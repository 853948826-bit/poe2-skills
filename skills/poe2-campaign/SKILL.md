---
name: poe2-campaign
description: Path of Exile 2 (PoE2) campaign and leveling guide tailored to the player's target build, using Path of Building's data and engine. Lists every permanent campaign reward per act (resistances, Spirit, life, passive points, choice rewards) and tries each choice reward in PoB to say which suits this build; gives the character level each of the build's gems first works at (gem tier) with same-element stand-ins before that; orders ascendancy points and key notables by how much the build loses without them; tracks passive points and resistance penalty by act; and from the player's current level gives the next steps. Use for leveling, campaign route, what to pick from quest rewards, which skill to use before the main one, or ascendancy order. 流放之路2（PoE2）剧情攻略：按目标 BD 定制升级路线、任务奖励怎么选、主技能前用什么过渡、升华点先后。
---

# PoE2 campaign guide (human in the loop)

Use --area-level for the current zone, --level-now for the character and --act-now for the chapter. Pass confirmed quest names with --completed. Earlier rewards are a checklist to verify with the player. An unknown zone has no current resistance estimate.

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **Ask first**, in one message: the target build (PoB code, link or file; for a planned build, the guide's PoB), class, first campaign or a speed run, trade or SSF, and where they are now (level and act).
2. **Next steps, not a wall of text.** With `--level-now` / `--act-now` the report adds "next steps"; give the player those plus whatever they ask about, and remember progress (`$KB add --kind profile --title "campaign" "level N, act M, ..."`).
3. **Labels:** [PoB data] for rewards, gem tiers and level requirements (PoB's game data); [PoB-calculated] for choice rewards and node values; [Experience-based] for route advice, which stand-in levels best, trial timing and boss tips. Choice values are measured against the choices already saved in the build's PoB settings; equal options are reported as "no difference in PoB": then ask how they play.
4. **Version.** Data comes from the PathOfBuilding-PoE2 files installed with pob-mcp. PoE2 1.0 launched on 2026-12-11 (six acts, no interludes); PoB has 1.0 data since 2026-12-11. Keep PoB up to date (`git pull` in the PoB folder) and say which data you used.

## Requirements

Same as the other PoB-based poe2 skills. Scripts: `scripts/campaign.py` (`$C`), memory tool `poe2kb.py` (`$KB`).

## Workflow

1. **Rewards overview** (no build needed): `python3 $C rewards [--act 4] [--lang zh] --brief`.
2. **Tailored plan**:

```bash
python3 $C plan --build <target build> [--focus survive|damage|balanced] [--level-now 35] [--act-now 3] [--lang zh] --brief --out /tmp/campaign.json
```

   - **Gems**: each gem's tier and the character level it first works at (`*` = PoB's main skill). If the main skill comes late, the report lists same-type, same-element, lower-tier stand-ins (curses, buffs and minions excluded); which one levels best is your experience, so say so.
   - **Choice rewards**: each option set in PoB in turn; the best for the build with DPS / EHP / max hit changes, or "no difference" (rule 3).
   - **Ascendancy order**: each allocated ascendancy node removed in PoB; largest loss first. Nodes PoB cannot value (extra points, movement, utility) are listed last: decide with the player.
   - **Notables worth reaching early**: the loss includes the nodes that depend on each notable (its branch), so it shows which branches carry the build.
   - **Passive points and resistance penalty by act**: level points (about one per level) plus quest points as PoB words them, against the nodes the build uses; resistance penalty by area level (0 / −10 / −20 / −30 / −40 / −50 / −60 from area level 1 / 16 / 33 / 45 / 54 / 60 / 65).
3. **Explain** in the player's words: what to pick up in the current act, when to switch to the main skill, which ascendancy node first, and where resistances will start to hurt.
4. **Before endgame**, hand over to `poe2-passive-optimize` (tree), `poe2-gear-system` (gear; `poe2-budget-upgrade` for a budget, if installed) and `poe2-map-mods` (maps).
