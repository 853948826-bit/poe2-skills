---
name: poe2-meta-builds
description: Path of Exile 2 (PoE2) meta build analysis with the player. Reads what poe.ninja shows for a class and skill, loads 10-20 real characters into the Path of Building engine, and reports what the archetype has in common (keystones, notables, support gems, uniques and bases per slot, DPS / EHP / max hit / mana / movement speed spread). Can compare the player's own build against it. Use when the player asks what is popular or strong, which build to play, what top players of a build use, or how their build differs from others. 流放之路2（PoE2）热门 BD 分析：poe.ninja 热门构筑、某个 BD 的高玩都怎么配、我的 BD 和主流差在哪、该玩什么 BD。
---

# PoE2 meta build analysis (human in the loop)

Use --main-skill with the exact active skill name when comparing a particular build. Report input, valid and matched counts. Incompatible characters contribute no statistics.

For PoB calculations use the pinned 1.0 engine and bundled bridge patch. If the script rejects an old tree, missing points, a third weapon set or a mismatched group, stop. Ask the player to verify and re-export in PoB. Never edit the version label or use a previous result to bypass the check.


## Rules

1. **The player decides; you bring evidence.** First learn what they want the analysis for, then show data and let them choose.
2. **Label every claim with its source, and keep them apart:**
   - [poe.ninja aggregate]: the percentages poe.ninja shows for all characters matching the filters (wide but shallow).
   - [PoB sample, N builds]: what the script computed from N real characters loaded into Path of Building (deep but a sample). Always say N.
   - [Experience-based]: your interpretation (why a unique is popular, cheaper substitutes, play style), not verified by PoB.
3. **Say the biases out loud.** Top-ladder characters are rich (Mageblood, Headhunter and the like are expensive), so "core" gear may be out of the player's budget. DPS is as each player configured PoB, so compare medians, not single builds. A small sample (under 10) is a hint, not a rule.
4. **Game version.** PoE2 1.0 launched on 2026-12-11 (PST; 12-12 in China). Path of Building has 1.0 (passive tree and game data, PoB dev 2026-12-11), so numbers follow 1.0 rules. A build saved before 1.0 keeps its old passive tree in PoB until it is converted: when a report gives `tree_version` other than `1_0`, say the tree part is computed on the old tree and suggest re-importing the character or converting the tree in PoB. poe.ninja needs a few days of a new league before its samples mean much: say so in the first days.
5. **Reply in the player's language.** Pass `--lang zh` when replying in Chinese and use official in-game terms. If you are not sure of the official name of an item or node, keep the English name and never make one up.
6. **Use poe.ninja the way a normal visitor does.** Read pages with a browser tool, and use the public PoB export links (below). Never call `/api/protected/` endpoints and never try to get around Cloudflare, the trade site's API (`pathofexile.com/api/trade2/...`) or other undocumented APIs, and never send a made-up User-Agent.

## Requirements

Same as the `poe2-passive-optimize` skill: pob-mcp, the PoB PoE2 source and `uv` installed locally. The scripts sit in this skill's `scripts/` folder: `meta_builds.py` (`$M` below) and the memory tool `poe2kb.py` (`$KB`).

## Workflow

### 1. Learn what the player wants (and recall first)

Run `python3 $KB search "<class or skill or the player's words>"` first. A previous analysis of the same archetype may already answer the question.

Then ask whatever is still missing, in one message of at most four questions:
- **Purpose**: pick a build to play (league start, bossing, mapping, hardcore, low budget?), understand one archetype, or compare their own build against it?
- **League and mode**: softcore, hardcore or SSF, and which league.
- **Archetype**: ascendancy and/or main skill, if they already have one in mind.
- **Their build** (to compare): a PoB code, link, poe.ninja character or file.

### 2. Get the data

**[poe.ninja aggregate]** With a browser tool, open `https://poe.ninja/poe2/builds/<league>` and narrow it down with `?class=<Ascendancy>&skills=<Skill>` (English names, e.g. `?class=Pathfinder&skills=Comet`). The page shows "Found N characters" plus section lists with percentages: ITEMS, MAIN SKILLS, SPIRIT SKILLS, MAIN SKILL TRAITS, PASSIVES (with a Keystone tab), ALL SKILLS, ANOINTED PASSIVES and WEAPON CONFIGURATION. If you can run JavaScript on the page, this returns the sections and the first 20 characters compactly:

```js
const t = document.body.innerText, out = {found: (t.match(/Found [\d,]+ characters/) || [''])[0]};
for (const h of ["ITEMS","MAIN SKILLS","SPIRIT SKILLS","PASSIVES","ALL SKILLS","ANOINTED PASSIVES","WEAPON CONFIGURATION"]) {
  const i = t.indexOf("\n" + h + "\n"); if (i >= 0) out[h] = t.slice(i + h.length + 2, i + h.length + 400).replace(/\n/g, " | "); }
out.characters = [...document.querySelectorAll('tr')].filter(r => r.querySelector('a[href*="/character/"]')).slice(0, 20)
  .map(r => r.querySelector('a[href*="/character/"]').getAttribute('href').split('/character/')[1].split('#')[0]);
out
```

**[PoB sample]** Turn 10–20 of those characters (`<account>/<name>`) into one line each in a text file:
`https://poe.ninja/poe2/pob/overview/code?account=<account>&name=<name>&overview=<league slug, e.g. forbidden-rites>`
The league slug is the `overview=` value in the character page's "PoB" link. Without a browser tool, ask the player for links or codes of builds they want to compare against.

### 3. Run the analysis

```bash
python3 $M --peers <file> [--compare <player build>] --label "<Ascendancy Skill>" [--lang zh] --brief --out /tmp/meta.json
```

It takes about 20–60 seconds; the same inputs again are served from the cache instantly. Read the printed digest; open the JSON only for a specific detail.

### 4. Walk the player through it

- **What the archetype is built on**: core (≥ 60%) and flex (30–60%) keystones, notables, ascendancy notables, support gems and gear, from both sources.
- **Gear**: popular uniques per slot. Flag the expensive ones and give [Experience-based] cheaper substitutes when the budget is low.
- **Defence and numbers**: life vs energy shield vs CI split, resistance cap rate, and the p25/median/p75 of DPS, EHP, weakest max hit, mana sustain and movement speed.
- **Against their build** (`compare`): missing core items, uncommon picks (often deliberate, e.g. movement speed, so ask), gear differences per slot, and their percentile on each metric.

Then let the player decide what to do next, and hand over:
- passive changes → the `poe2-passive-optimize` skill (pass the nodes they want as `--exclude-add` / `--protect`, or the metric as `--focus`);
- gear changes → the `poe2-gear-system` skill (pass this report as `--meta-report`; `poe2-budget-upgrade` plans purchases within a budget, if installed).

### 5. Remember

Record what the player decided: `python3 $KB add --kind profile --build "meta:<label>" --title "<short>" "<fact>"` (chosen archetype, budget, mode), and `--kind insight` for findings worth reusing (for example "Pathfinder Comet: 100% run Rite of Passage; Mageblood 67%").

## Report fields

`aggregate`: `builds`, `ascendancy`, `main_skill`, `keystones` / `notables` / `ascendancy_notables` / `supports` / `other_skills` (each `core` / `flex`), `gear` (per slot `uniques`, `rare_bases`; jewels and charms pooled), `defence_type`, `res_capped_pct`, `stats` (p25 / median / p75). `compare`: per category "missing core" and "uncommon picks", `gear`, `percentile`. `failures`: builds that did not load (private or deleted characters).
