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
