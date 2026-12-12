---
name: poe2-coach
description: Path of Exile 2 (PoE2) coach and starting point for the poe2 skills. When a player describes a situation in their own words (my build feels weak, I keep dying, what should I do next, help me with PoE2), it asks the few questions that matter, keeps a short player profile, runs a quick Path of Building checkup of the build (damage, EHP, max hit per damage type, resistances, attributes, Spirit, mana, speed) and hands over to the right specialist skill - or a chain of them - among those installed. Use when the request is broad, mixes several topics, or names no specific tool. 流放之路2（PoE2）总入口教练：玩家用自己的话描述情况（BD 很弱、老是死、下一步干什么），先问关键问题、记住玩家档案、做一次 BD 快速体检，再交给合适的专项 skill。
---

# PoE2 coach (human in the loop)

## Rules

1. **Ask before routing.** One message, at most five questions, only what is missing: what is going wrong or what they want; where they are (campaign, early maps, endgame, which content); the build source (PoB code, link, file); trade league or SSF and a rough budget; what they enjoy (fast clearing, bossing, crafting, trading).
2. **Route, do not replace.** The specialist skills do the work. Name the skill you hand over to and why, pass on what the player already said so they are not asked twice, and keep to the installed skills (`skills`).
3. **The player's experience comes first.** The checkup is PoB's view with the build's own settings; if the player says they die to something the numbers do not show, believe them and dig there.
4. **Labels** as in the other poe2 skills: [PoB-calculated] for the checkup, [Experience-based] for your reading of it.
5. **Game version and language.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China). Path of Building has 1.0 (passive tree and game data, PoB dev 2026-12-11), so numbers follow 1.0 rules. A build saved before 1.0 keeps its old passive tree in PoB until it is converted: when a report gives `tree_version` other than `1_0`, say the tree part is computed on the old tree and suggest re-importing the character or converting the tree in PoB. When the checkup's `planner` has a `url`, you may offer it to show the player's tree in the online 1.0 planner. Reply in the player's language.

## Requirements

`skills` needs Python 3 only. `checkup` needs pob-mcp and the PoB PoE2 source, as in the other PoB-based poe2 skills. Scripts in `scripts/`: `coach.py` (`$C`) and the memory tool `poe2kb.py` (`$KB`).

## Workflow

### 1. Recall, then ask

`python3 $KB search "<player's words>"` and `python3 $KB profile --build <id>` if a build is known: do not ask again what the profile already says. Then ask what is missing (Rule 1).

### 2. Quick checkup (when there is a build)

```bash
python3 $C checkup --build <source> [--lang zh] --brief --out /tmp/checkup.json
```

About 10 seconds. The digest lists the main skill, damage, EHP, max hit per damage type, resistances, Spirit, mana sustain and speed, then the issues ranked, each with the installed skills that handle it. A main skill with almost no damage comes first: the build's PoB file may have the wrong main skill set, and every damage answer depends on it.

### 3. Hand over

| The player says or the checkup shows | Skill |
|---|---|
| keeps dying, one-shot, which map mods to avoid, waystone regex | `poe2-map-mods`, then `poe2-passive-optimize` (survive) and `poe2-gear-system` |
| weak damage, which passives to change, respec, bossing tree, weapon-set loadout | `poe2-passive-optimize` |
| which support gems, gem links, Spirit over-reserved | `poe2-skill-gems` |
| which uniques, what to build gear around, resistances or attributes missing | `poe2-gear-system` |
| is this item good, what tier, how much to sell it for | `poe2-item-check` |
| what is popular, which build to play, how my build compares | `poe2-meta-builds` |
| leveling, campaign route, quest rewards, gems before the main skill | `poe2-campaign` |
| loot filter, items hidden | `poe2-loot-filter` |
| Atlas tree, which mechanic to farm | `poe2-atlas-tree` |
| FPS, stutter, crashes, settings | `poe2-graphics` |

Chains that come up often: dying in maps → `poe2-map-mods` (what kills them) → `poe2-passive-optimize` with a survival focus → `poe2-gear-system` for the rest; new league → `poe2-meta-builds` → `poe2-campaign` → `poe2-loot-filter`; boss wall → `poe2-passive-optimize` boss loadout → `poe2-skill-gems` with a damage focus. Offer the next step; do not run a chain without the player's go-ahead.

### 4. Remember

`python3 $KB add --kind profile --build <id or "player"> --title "<short>" "<stage, trade/SSF, budget, play style, what they want>"`. Keep it short and current: replace outdated facts instead of piling up new ones.

## Report fields

`checkup`: `summary` (`class`, `ascendancy`, `level`, `main_skill`, `dps`, `ehp`, `life`, `es`, `max_hit`, `resistances`, `spirit_free`, `mana_sustain`, `move_speed`), `issues` [`issue`, `why`, `detail`, `use`], `installed`. `skills`: `installed` (name: what it is for).
