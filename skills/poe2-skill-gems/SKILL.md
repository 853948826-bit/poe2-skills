---
name: poe2-skill-gems
description: Path of Exile 2 (PoE2) skill gem and support gem setup with the player, on the Path of Building engine. For every skill group it measures what each current support is worth, lists the supports that group can take (PoB's own compatibility check), and finds the swaps that gain the most - damage skills on their own DPS, buffs and auras on the main skill's DPS and EHP - while keeping Spirit within the total, lineage supports once per character and no duplicates in a group. Supports PoB cannot value (triggers, energy, mana, utility) are kept and put to the player. Use for which supports to use, best support gems for a skill, gem links, or whether a support is doing anything. 流放之路2（PoE2）技能宝石搭配：每个技能该配哪些辅助宝石、现在的辅助值不值、换哪个提升最大、精魂和属性够不够。
---

# PoE2 skill gem setup (human in the loop)

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **The player decides; you bring evidence.** Show what each current support is worth and the best swaps; the player chooses what to change.
2. **Label every claim:** [PoB-calculated] for the script's numbers; [Experience-based] for anything else (why a support matters in play, trigger and energy behaviour, how a swap feels).
3. **Never swap out what PoB cannot see.** A support whose removal changes nothing in PoB is listed under `pob_blind_supports` (triggers such as Boundless Energy, mana supports such as Efficiency or Clarity, remnant and utility supports). It is kept unless the player says it does nothing for them; only then run again with `--replace-blind`.
4. **Check suggestions that touch other parts of the build** before recommending them: a support that consumes minions, changes the skill's targeting, or costs a lot more mana may break something PoB does not score. Say so as [Experience-based].
5. **Game rules as PoB models them:** a lineage support once per character, no gem twice in a group, no two tiers of one support family in a group, Spirit reserved within the total. If the game says otherwise for a case, the game wins; tell the player.
6. **Game version and language.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China). Path of Building has 1.0 (passive tree and game data, PoB dev 2026-12-11), so numbers follow 1.0 rules. A build saved before 1.0 keeps its old passive tree in PoB until it is converted: when a report gives `tree_version` other than `1_0`, say the tree part is computed on the old tree and suggest re-importing the character or converting the tree in PoB. Reply in the player's language (`--lang zh`); keep English gem names when unsure of the official translation.

## Requirements

Same as the other PoB-based poe2 skills (pob-mcp with this repo's fixes, the PoB PoE2 source, `uv`). Scripts in `scripts/`: `skill_gems.py` (`$G`) and the memory tool `poe2kb.py` (`$KB`).

## Workflow

### 1. Learn the situation (recall first)

Run `python3 $KB search "<build or skill>"`. Then ask, in one message, only what is missing:
- the build source (PoB code, link, file);
- which skills they care about (all, or the main skill; a group number from the report also works);
- what to favour: damage, survival or balanced;
- any support they want to keep regardless (it then stays: do not suggest removing it).

### 2. Analyse

```bash
python3 $G analyse --build <source> [--groups 5 6] [--focus dps|ehp|balanced] [--max-swaps 2] [--lang zh] --brief --out /tmp/gems.json
```

About 2-3 minutes for a whole build on six workers; the same inputs again come from the cache. For each group the digest shows: how it is scored (its own DPS for a damage skill, the main skill's DPS and EHP for buffs, auras and other persistent skills), what each current support is worth (the score lost if it is removed), the supports PoB cannot value, the swaps found with their gain, the best single replacements when no swap gains enough, and what one more socket would add (that needs an extra socket on the gem in game). The last line is all accepted swaps together, on the main skill, with any gap they open.

### 3. Walk the player through it

- Start with the main skill, then the other damage skills, then buffs and auras.
- For each suggested swap: the gain, why it plausibly works for this skill, and anything [Experience-based] that could make it worse in play.
- Put every `pob_blind_supports` entry to the player as a question, not as a recommendation.
- Gaps opened (attributes, Spirit) must be covered by gear or passives: point to `poe2-gear-system` or `poe2-passive-optimize`.
- A damage group is scored on its own DPS, but its supports can also feed the main skill (crits that trigger it, debuffs it uses). `main_skill_dps_pct` gives what a group's swaps do to the main skill; when the digest warns that it drops, ask the player before taking those swaps.
- Spirit over the total: never call a buff or persistent skill useless because PoB shows it adds nothing. PoB cannot value mana, remnants, triggers and many utility effects (Mana Remnants, for example). List the reserving skills with their Spirit and let the player choose which one to turn off.
- `combined.pob_code` in the JSON lets the player check the final setup in PoB.

### 4. Remember

`python3 $KB add --kind decision --build <build_id> --title "gems" "<swaps chosen or rejected, and why>"`.

## Report fields

`baseline`, `baseline_gaps`, `groups` [`group`, `skills`, `role`, `scored_on`, `current`, `contribution` (`gem`, `loss_if_removed`, `pob_blind`), `pob_blind_supports`, `valid_supports`, `tried`, `best_single_replacements`, `swaps` (`remove`, `add`, `gain`, `dps_pct`, `ehp_pct`, `gaps_after`), `extra_socket`; or `pob_blind` with a `note`], `combined` (`dps_pct`, `ehp_pct`, `gaps_after`, `pob_code`).
