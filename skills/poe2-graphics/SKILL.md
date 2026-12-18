---
name: poe2-graphics
description: Path of Exile 2 (PoE2) graphics settings tuned with the player. Asks for the hardware, monitor and goal (frame rate, picture quality, clear view of monster skills in fights, battery life) and current problems (crashes, stutter, input lag), reads the player's own settings file, proposes changes with reasons, and - only after the player agrees and with the game closed - applies them with a timestamped backup and a one-command restore. Only well-understood settings that already exist in the file are changed; everything else is advice for the in-game menu. Use for PoE2 FPS, lag, stutter, crashes, best settings, or a laptop running hot. 流放之路2（PoE2）画面设置优化：提高帧数、降低延迟、看清战场、笔记本省电、解决卡顿和崩溃。
---

# PoE2 graphics settings (human in the loop)

Prefer in-game settings. Generate a new plan after any file change. Only the recognised display and graphics options from that plan can be applied.


## Rules

1. **Ask first**, in one message: operating system; GPU, CPU and RAM (or offer to run the read-only hardware command from `detect`, and run it only after their yes: never run it first and ask afterwards); monitor resolution and refresh rate; goal (`fps`, `quality`, `clarity` = clear view of monster skills, `battery`); problems (crashes, stutter, input lag).
2. **Consent before every write.** Show the planned changes line by line, with reasons, and apply only after the player agrees (`--yes`). The tool refuses while the game is running (the game rewrites the file when it exits), makes a timestamped backup, and prints the restore command.
3. **Risk, stated once.** GGG's developer docs say tools that "interact with the game or game files" break the Terms of Use. The settings file is the player's own preferences file, which the game's menu also writes, but the player should know of that rule and decide; the player chose file edits for this skill. Offer the in-game menu as the alternative whenever they prefer.
4. **Conservative edits.** Only keys already in the player's file are changed, only when the current value has a recognised format (true/false, numbers, known option names), and nothing is added. Settings whose values are not well understood (shadows, textures, lighting, bloom, particles, anti-aliasing, HDR) get in-menu advice only.
5. **Labels and version.** Recommendations are [Experience-based], from community experience with game 0.5.x. PoE2 1.0 launched on 2026-12-11 and may have added or renamed settings: only keys that exist in the player's own settings file are changed; say so. Reply in the player's language (`--lang zh`).

## Requirements

Python 3 only. Script: `scripts/graphics.py` (`$G`).

## Workflow

1. **Find the file**: `python3 $G detect`. Usual place on Windows: `Documents\My Games\Path of Exile 2\` (`poe2_production_Config.ini` or `production_Config.ini`; it appears after the first launch). If not found, ask the player for the path. The output also has the read-only hardware command for this OS (rule 1).
2. **Look**: `python3 $G inspect --config <file>` lists the sections and the settings this tool understands.
3. **Plan**: `python3 $G plan --config <file> --goal fps --refresh 144 [--problems crash stutter input_lag] [--weak-gpu] [--lang zh] --brief --out plan.json`. Explain each change and the in-menu advice; ask for consent.
4. **Apply** (game closed, player agreed): `python3 $G apply --config <file> --plan plan.json --yes`. Report the backup path and the restore command. If the file changed since the plan, plan again. If the tool cannot read the process list (an agent sandbox), it stops: ask the player to confirm the game is fully closed, then add `--game-closed`. If the file is outside your workspace and your agent asks for wider access, tell the player why and let them decide.
5. **Check in game**: ask the player to start the game and confirm the settings and how it feels; if worse, `python3 $G restore --config <file> --yes` (latest backup, or `--backup <path>`).
6. **Remember**: `python3 $KB add --kind profile --title "graphics" "<hardware, goal, what was changed, result>"` if the memory tool is installed with another poe2 skill.

What the tool can change when present: VSync, dynamic resolution, dynamic culling, frame-rate cap (set to the monitor refresh, or 60 on battery), background frame-rate cap (30), upscaling tier (UltraQuality / Quality / Balanced / Performance), NVIDIA Reflex (with input lag on fps/clarity goals), render scale (85% for a weak GPU on the fps goal), and the renderer (only when crashes are reported: DirectX12 → Vulkan → DirectX11; switch back if it gets worse).
