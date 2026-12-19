# poe2-skills 2026.12.21 (lite)

[简体中文](README.md)

12 AI skills for Path of Exile 2. Check why your character dies, compare gear swaps and flag dangerous waystone mods in Claude Code, Codex, WorkBuddy or DeepSeek Harness.

## Install with one command

Install [Node.js 20 or later](https://nodejs.org/en/download) and one of the local assistants above. Open a terminal or Windows Command Prompt and run

```sh
npx poe2-skills
```

If npm prompts you, check that the package is [poe2-skills](https://www.npmjs.com/package/poe2-skills) and enter `y`. The installer detects your assistants, sets up Python 3.12, LuaJIT and the local Path of Building (PoB) engine, then tests weapon swapping and share codes. The first run needs internet access and may take a few minutes. If you have a build code, you can skip the PoB desktop app.

After installation, restart your assistant or open a new session. Send your build from the steps below along with a question like this one.

> Use poe2-coach to check my build. Verify my main skill and weapon sets first. Why do I lose life when I stop attacking a boss? Which three changes should I make first?

## Look up screenshot stats

Ask a vision assistant to use poe2-ocr on a cropped panel, or run `npx poe2-skills ocr --image "panel.png" --query "fire resistance"` locally after installation. Windows x64 users can install or update with `npx poe2-skills@latest`. Simplified Chinese and English OCR run locally, with no separate installation or PATH changes. Look for `OCR OK` during setup or run `npx poe2-skills doctor` to check both languages. Other platforms can use macOS Swift with Vision or Tesseract on PATH. Use `--stdin` instead of `--image "panel.png"` for pasted lines. The default response fits 3 hits and 1200 bytes. Check uncertain signs against the image. Images already sent to an assistant can still incur charges.

No automatic storage. Crop out personal information before adding `--save tank-panel --set 1` to store filtered lines locally in `~/.poe2-skills/ocr.sqlite`. This replaces the same alias and weapon set. Query with `npx poe2-skills ocr --recall tank-panel --set 1 --query "cold resistance"`. Delete with `npx poe2-skills ocr --forget tank-panel --set 1`.

## Import your own character on the global servers

### Option 1 · Your character is on poe.ninja

1. Open [poe.ninja PoE2 Builds](https://poe.ninja/poe2/builds), select your league and mode, then enter your character's name in the **Name** field above the character list. Open your character.
2. Check the level and **Last fetched** time. Find **Import Code for Path of Building** and copy the entire code in the box. The copy buttons on equipment only copy individual items.
3. Paste the code into your assistant. You can also copy the `pob2://poeninja/…` link there or use a `https://poe.ninja/poe2/pob/…` build link. Keep all query parameters. The `/builds/…/character/…` address in the browser opens a profile and cannot be used directly by the calculator.

**You can skip pobb.in.** If your character is missing, the snapshot is stale, or the assistant cannot open the site, use the next option.

### Option 2 · Import from your game account

1. Open [Path of Building Community for PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest), create a new build and open **Import/Export Build**.
2. Under **Character Import**, click **Authorize with Path of Exile** and sign in on the official game site yourself. Select your realm, click **Start**, then choose your league and character.
3. Click **Passive Tree and Jewels**, then **Items and Skills**. Leave **Ignore weapon swap** unchecked to include both sets. Verify your main skill, weapon sets, gear and passives.
4. Under **Build Sharing**, click **Generate → Copy** and send the code to your assistant. You can also save the build and give your local assistant the path to its `.xml` file.

### Optional short link

In PoB, go to **Build Sharing**, click **Generate**, select **pobb.in** in the dropdown and click **Share**. Copy the resulting `https://pobb.in/…` link. Alternatively, paste the entire code into [pobb.in](https://pobb.in/) and click **Create**. This uploads your build to a third party. Anyone with the link can view it. Check your notes for personal information first. Never send passwords, cookies, tokens or login authorization URLs to the assistant.

## WeGame characters in China

Send the WeGame character share link to `poe2-coach` for a snapshot of gear, skills and passives. Include in-game stats for both weapon sets when troubleshooting deaths. Calculating maximum hits and gear swaps requires a PoB build.

## Check and update

| Task | Terminal command |
|---|---|
| Preview install locations | `npx poe2-skills --dry-run` |
| Check skills and PoB | `npx poe2-skills doctor` |
| Update | `npx poe2-skills@latest` |
| Pick one assistant | `npx poe2-skills --agent codex` or use `claude`, `workbuddy` or `dsh` |

If you selected an assistant, pass the same `--agent` option to `doctor`. This release expects the PoE2 1.0 passive tree. Convert older builds in PoB, verify them and export again. Tested on Apple Silicon and [Windows Server 2022 x64](https://github.com/853948826-bit/poe2-skills/actions/runs/50528883552). Use Node.js x64 on Windows. Linux x64/arm64 and Intel Macs still need on-device testing.

## Skills

| Skill | Needs | What it does |
|---|---|---|
| `poe2-atlas-tree` | - | PoE2 Atlas passive paths and farming. |
| `poe2-campaign` | PoB | PoE2 Leveling routes, rewards and early gems. |
| `poe2-coach` | PoB | PoE2 Build checkup, deaths and WeGame shares. |
| `poe2-gear-system` | PoB | PoE2 Build around uniques and balance gear. |
| `poe2-graphics` | - | PoE2 FPS, stutter, crashes and graphics settings. |
| `poe2-item-check` | PoB | PoE2 copied item tiers, open affixes and PoB swaps. |
| `poe2-loot-filter` | - | PoE2 Create or adjust loot filters. |
| `poe2-map-mods` | PoB | PoE2 Waystone risks, regex and sustain. |
| `poe2-meta-builds` | PoB | PoE2 Popular builds and poe.ninja comparisons. |
| `poe2-ocr` | - | PoE2 screenshot OCR and stat lookup. |
| `poe2-passive-optimize` | PoB | PoE2 PoB passive tree respec and weapon sets. |
| `poe2-skill-gems` | PoB | PoE2 Skill links, supports and Spirit reservation. |

**[Manual ZIP installation](https://github.com/853948826-bit/poe2-skills/releases/latest)** is optional. The npm installer already sets up PoB. If you use the ZIP instead, skills marked PoB need the manual setup below. Other skills need Python 3.9+.

## Manual ZIP installation

```bash
unzip poe2-skills-lite-2026.12.21.zip && cd poe2-skills-lite-2026.12.21
python3 install.py              # every agent found: ~/.claude/skills, ~/.workbuddy/skills, ~/.agents/skills
python3 install.py --dry-run    # see first what it would change
```
An installed skill with the same name is first moved to `~/.poe2-skills/backup/<time>/`; other skills are not touched.
Not used to a terminal? Give `AI安装指引.md` (agent install guide, in Chinese) to your agent and ask it to install from it; it asks
before each change and runs `python3 install.py --doctor` at the end. Player community (QQ group): 1049254540.
Lite edition source: https://github.com/853948826-bit/poe2-skills
Then ask your agent in plain words, for example "my build keeps getting one-shot in maps" or "make me a loot filter".

## Requirements for manual PoB setup

```bash
# Run from the unzipped directory
PKG="$PWD"
# 1. tools
brew install luajit uv            # Linux: luajit libluajit-5.1-dev, and uv from astral.sh

# 2. Path of Building (PoE2) source; a sparse checkout without images is enough
git clone --filter=blob:none --no-checkout --depth 1 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2.git ~/dev/PathOfBuilding-PoE2
cd ~/dev/PathOfBuilding-PoE2 && git sparse-checkout init --no-cone
printf '%s\n' '/src/' '/runtime/lua/' '!*.png' '!*.dds' '!*.zst' '!*.jpg' '!*.webp' '!*.dll' > .git/info/sparse-checkout && git fetch --depth 1 origin 3a815eba6c5cf38433e148e19cd2fc90b2a5112b && git checkout --detach 3a815eba6c5cf38433e148e19cd2fc90b2a5112b

# 3. lua-utf8 native module
git clone --depth 1 https://github.com/starwing/luautf8.git ~/dev/third_party/luautf8
cc -O2 -fPIC -bundle -undefined dynamic_lookup -I"$(brew --prefix luajit)/include/luajit-2.1" \
   ~/dev/third_party/luautf8/lutf8lib.c -o ~/dev/PathOfBuilding-PoE2/runtime/lua-utf8.so   # Linux: -shared instead of -bundle -undefined dynamic_lookup

# 4. pob-mcp with the fixes shipped in this package
git clone https://github.com/juddisjudd/pob-mcp.git ~/dev/pob-mcp
cd ~/dev/pob-mcp && git checkout "$(cat "$PKG/pob-mcp/BASE_COMMIT")" && git apply "$PKG/pob-mcp/pob-mcp-fixes.patch" && uv sync
```
Other locations: set `POB_MCP_DIR` and `POB_MCP_SOURCE_DIR`. Tested on macOS (Apple Silicon); Linux should work the same way; Windows is not tested yet.

## Game version

PoE2 1.0 launched on 2026-12-11 (PST). Calculations use Path of Building's PoE2 1.0 data (passive tree, gems, items; PoB 3a815eb) and loot filter names follow NeverSink's 1.0.0 filter. A build saved before 1.0 keeps its old passive tree in PoB until
it is converted. Reimport and verify before running calculations. The Atlas tree is the 1.0 tree (poe2db) and the waystone mod table was checked against
1.0 (no changes in 1.0).

## Memory

The skills keep a small local memory in `~/.poe2-skills/kb.sqlite` (set `POE2_KB_PATH` to use another file).

## Data, fair use, license

Waystone modifiers (English and Chinese) and the Atlas passive tree come from poe2db.tw (https://poe2db.tw), with thanks; see NOTICE.md.
MIT license (LICENSE). Not affiliated with or endorsed by Grinding Gear Games, poe.ninja, poe2db or the
Path of Building team.

## Repository layout

[`npm/`](https://github.com/853948826-bit/poe2-skills/tree/main/npm) (npx installer and build tools),
`skills/` (12 skills, each with its shared modules), `install.py` (install, `--dry-run`, `--doctor`), `使用说明.md` (player guide,
Chinese), `AI安装指引.md` (install guide for an agent, Chinese), `pob-mcp/` (patch), `shared/` (shared module sources; run
`tools/sync_skills.sh` after changing them), `tools/` (data refresh after a game update, packaging, sync, generators).
The acceptance tests use real players' characters and are not published. The full edition (three market skills) is shared in
the community QQ group 1049254540.
