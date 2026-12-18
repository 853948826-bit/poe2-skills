#!/usr/bin/env python3
"""PoE2 graphics settings with the player: read their settings file, propose changes for a goal, apply only with consent.

detect                                   find the settings file and print read-only hardware info commands for this OS
inspect --config FILE                    sections, keys, and which settings this tool understands
plan    --config FILE --goal fps|quality|clarity|battery [--refresh 144] [--problems crash,stutter,input_lag] [--weak-gpu]
apply   --config FILE --plan PLAN.json --yes      back up, refuse while the game runs, change only the planned values
restore --config FILE [--backup PATH] --yes      put a backup back
Only keys already in the player's file are changed, and only when the current value has a recognised format; nothing is added.
Settings whose values are not well understood get in-menu advice instead. Line endings, encoding, order and comments are kept.
"""
import argparse, hashlib, tempfile, json, os, platform, re, shutil, subprocess, sys, time
from pathlib import Path

LANG = "en"


def L(en, zh):
    return zh if LANG == "zh" else en


# ---------------------------------------------------------------- ini that round-trips byte for byte
def read_ini(path):
    raw = Path(path).read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    entries, section = [], ""
    for i, l in enumerate(lines):
        s = l.strip()
        if m := re.fullmatch(r"\[(.+)\]", s):
            section = m.group(1)
        elif "=" in s and not s.startswith((";", "#")):
            k, _, v = l.partition("=")
            entries.append({"line": i, "section": section, "key": k.strip(), "value": v.strip()})
    return {"sha256": hashlib.sha256(raw).hexdigest(), "bom": bom, "nl": nl, "lines": lines, "entries": entries}


def atomic_write(path, data):
    dest = Path(path)
    if dest.is_symlink():
        sys.exit("拒绝写入符号链接")
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        shutil.copymode(dest, temp)
        os.replace(temp, dest)
    finally:
        temp.unlink(missing_ok=True)


def write_ini(path, ini, changes):
    lines = list(ini["lines"])
    for e in ini["entries"]:
        c = changes.get((e["section"], e["key"]))
        if c is not None:
            k, _, _ = lines[e["line"]].partition("=")
            lines[e["line"]] = f"{k}={c}"
    data = ini["nl"].join(lines).encode("utf-8")
    atomic_write(path, (b"\xef\xbb\xbf" if ini["bom"] else b"") + data)


# ---------------------------------------------------------------- settings this tool understands
def kind_of(v):
    if v.lower() in ("true", "false"):
        return "bool"
    if re.fullmatch(r"-?\d+(\.\d+)?", v):
        return "number"
    return "text"


UPSCALE = ["UltraQuality", "Quality", "Balanced", "Performance"]
REFLEX = ["Off", "On", "OnAndBoost"]
KNOWN = [  # concept, key pattern, value kind, why
    ("vsync", r"^(vsync|v_sync|vertical_sync)$", "bool", "VSync caps frames to the monitor and adds at least one frame of input delay"),
    ("dynamic_resolution", r"^(use_)?dynamic_resolution$", "bool", "dynamic resolution lowers the render size in heavy fights: smoother on weak GPUs, blurrier picture"),
    ("dynamic_culling", r"^(use_)?dynamic_culling$", "bool", "dynamic culling skips some effects when the frame rate drops"),
    ("fps_cap", r"^(max_fps|maximum_fps|framerate_limit|frame_rate_limit|foreground_fps)$", "number", "frame-rate cap"),
    ("background_fps", r"^(background_fps|max_background_fps|background_framerate_limit)$", "number", "frame-rate cap while the game is in the background"),
    ("upscale", r"^upscale_resolution$", "text", "upscaling renders below native resolution and scales up"),
    ("reflex", r"^reflex_mode$", "text", "NVIDIA Reflex lowers input latency on supported GPUs"),
    ("render_scaling", r"^render_scaling$", "number", "render scale in percent of the screen resolution"),
    ("renderer", r"^renderer_type$", "text", "graphics API; switching can fix crashes on some systems"),
]
MENU_ONLY = [r"shadow", r"texture", r"light", r"bloom", r"water", r"particle", r"antialias|anti_aliasing|aa_", r"sharpen", r"hdr", r"global_illumination"]


def recognise(entries):
    out = {}
    for e in entries:
        if e["section"].upper() not in ("DISPLAY","GRAPHICS"):
            continue
        for concept, pat, kind, why in KNOWN:
            if re.fullmatch(pat, e["key"], re.I) and kind_of(e["value"]) == kind:
                if concept == "upscale" and e["value"] not in UPSCALE:
                    continue
                if concept == "reflex" and e["value"] not in REFLEX:
                    continue
                if concept == "renderer" and e["value"] not in ("DirectX11", "DirectX12", "Vulkan"):
                    continue
                out.setdefault(concept, e)
    return out


def fmt_bool(old, new):
    return ("True" if new else "False") if old[0].isupper() else ("true" if new else "false")


def propose(a, ini):
    rec = recognise(ini["entries"])
    goal, probs = a.goal, set(a.problems or [])
    ch = []

    def put(concept, value, why):
        e = rec.get(concept)
        if not e:
            return
        v = fmt_bool(e["value"], value) if isinstance(value, bool) else str(value)
        if v != e["value"]:
            ch.append({"section": e["section"], "key": e["key"], "from": e["value"], "to": v, "why": why, "label": "Experience-based"})

    if goal != "quality":  # quality: keep the player's choice (VSync on avoids tearing)
        put("vsync", goal == "battery", L("off for the lowest input delay; on to save power on battery", "关闭以降低输入延迟；用电池时打开以省电"))
    if goal in ("quality", "clarity"):
        put("dynamic_resolution", False, L("keeps the picture sharp in big fights", "大场面时保持画面清晰"))
    elif goal in ("fps", "battery") and a.weak_gpu:
        put("dynamic_resolution", True, L("holds the frame rate on a weak GPU at the cost of blur", "弱显卡上保帧数，代价是画面变糊"))
    if goal in ("fps", "battery"):
        put("dynamic_culling", True, L("drops some effects when the frame rate falls", "掉帧时自动省略部分特效"))
    if a.refresh:
        cap = 60 if goal == "battery" else a.refresh
        put("fps_cap", cap, L(f"cap at {cap} fps: {'saves power' if goal == 'battery' else 'matches the monitor and keeps frame pacing even'}",
                              f"限制在 {cap} 帧：{'省电' if goal == 'battery' else '与显示器刷新率一致，帧时间更稳'}"))
    put("background_fps", 30, L("less power and heat while the game is in the background", "切到后台时降低功耗和发热"))
    if "upscale" in rec:
        target = {"fps": "Quality" if not a.weak_gpu else "Balanced", "battery": "Balanced", "quality": "UltraQuality", "clarity": "UltraQuality"}[goal]
        put("upscale", target, L(f"{target}: the usual balance for this goal", f"{target}：这个目标下常用的取舍"))
    if "reflex" in rec and goal in ("fps", "clarity") and "input_lag" in probs:
        put("reflex", "On", L("lower input delay on NVIDIA GPUs (no effect elsewhere)", "N 卡上降低输入延迟（其他显卡无效）"))
    if "render_scaling" in rec and goal == "fps" and a.weak_gpu:
        put("render_scaling", 85, L("render at 85% of the screen for more fps", "按屏幕 85% 渲染换取帧数"))
    if "renderer" in rec and "crash" in probs:
        cur = rec["renderer"]["value"]
        alt = {"DirectX12": "Vulkan", "Vulkan": "DirectX11", "DirectX11": "Vulkan"}[cur]
        put("renderer", alt, L(f"players report fewer crashes after switching from {cur}; switch back if it gets worse",
                               f"有玩家反馈从 {cur} 切换后崩溃减少；如果更糟就切回来"))
    menu = sorted({e["key"] for e in ini["entries"] if any(re.search(p, e["key"], re.I) for p in MENU_ONLY)})
    advice = {"fps": L("in the game menu, lower shadows and global illumination first: they cost the most", "在游戏菜单里先降阴影和全局光照：它们最吃性能"),
              "quality": L("raise texture quality as far as your VRAM allows, then shadows", "在显存允许的范围内先提高贴图质量，再提高阴影"),
              "clarity": L("lower bloom and particle density so monster skills stay readable", "降低泛光和粒子密度，让怪物技能更容易看清"),
              "battery": L("lower everything one step and cap at 60 fps", "所有画质降一档并限制 60 帧")}[goal]
    return {"config_sha256": ini["sha256"], "refresh": a.refresh, "weak_gpu": a.weak_gpu, "goal": goal, "problems": sorted(probs), "recognised": {c: f"[{e['section']}] {e['key']}={e['value']}" for c, e in rec.items()},
            "changes": ch, "menu_only_keys": menu, "menu_advice": advice,
            "note": L("values follow community experience for game 0.5.x; check again after 1.0 (2026-12-11)",
                      "数值依据 0.5.x 版本的玩家经验；1.0（2026-12-11）上线后需复核")}


# ---------------------------------------------------------------- safety
GAME_PROCS = ("pathofexile", "pathofexile_x64", "pathofexilesteam", "pathofexile_x64steam", "path of exile 2", "pathofexile2")


def game_running():
    """Names of running game processes; None when the process list cannot be read (for example inside an agent sandbox)."""
    fake = os.environ.get("POE2_FAKE_PROCESSES")  # tests; "UNAVAILABLE" simulates a sandbox
    try:
        if fake == "UNAVAILABLE":
            raise PermissionError("process list blocked")
        if fake is not None:
            names = [n.strip().lower() for n in fake.split(",") if n.strip()]
        elif os.name == "nt":
            p = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True)
            names = [l.split(",")[0].strip('"').lower() for l in p.stdout.splitlines() if l]
        else:
            p = subprocess.run(["ps", "-axo", "comm"], capture_output=True, text=True, check=True)
            names = [Path(l.strip()).name.lower() for l in p.stdout.splitlines()[1:]]
    except (OSError, subprocess.SubprocessError):
        return None
    return [n for n in names if any(n.removesuffix(".exe") == g for g in GAME_PROCS)]


def check_closed(a):
    running = game_running()
    if running is None and not a.game_closed:
        sys.exit(L("cannot read the process list here (sandbox?): ask the player to close the game, then pass --game-closed",
                   "这里读不到进程列表（可能在沙箱里）：请玩家确认游戏已完全关闭，再加 --game-closed"))
    if running:
        sys.exit(L(f"the game is running ({', '.join(running)}): close it first, it rewrites the file on exit",
                   f"游戏正在运行（{', '.join(running)}）：请先关闭游戏，游戏退出时会覆盖这个文件"))


def backup(path):
    b = Path(str(path) + time.strftime(".backup-%Y%m%d-%H%M%S"))
    if b.exists():
        b = Path(str(b) + f"-{time.time_ns()}")
    shutil.copy2(path, b)
    return b


def detect():
    home = Path.home()
    cands = [home / "Documents/My Games/Path of Exile 2", home / "OneDrive/Documents/My Games/Path of Exile 2",
             home / ".local/share/Steam/steamapps/compatdata/2694490/pfx/drive_c/users/steamuser/My Documents/My Games/Path of Exile 2",
             home / "Library/Application Support/Path of Exile 2"]
    found = [str(p) for d in cands if d.is_dir() for p in d.glob("*production_Config*.ini")]
    sysname = platform.system()
    hw = {"Darwin": "system_profiler SPHardwareDataType SPDisplaysDataType",
          "Windows": "powershell -NoProfile \"Get-CimInstance Win32_VideoController | Select Name,AdapterRAM,CurrentRefreshRate; Get-CimInstance Win32_Processor | Select Name\"",
          "Linux": "lspci | grep -i vga; nproc; free -h"}.get(sysname, "")
    return {"os": sysname, "config_files": found, "searched": [str(c) for c in cands],
            "hardware_command": hw, "note": L("ask the player before running the hardware command (read-only)", "运行硬件查询命令前先征得玩家同意（只读）")}


def brief(cmd, r):
    out = []
    if cmd == "plan":
        out.append(L("recognised settings: ", "识别到的设置: ") + ", ".join(r["recognised"].values()))
        for c in r["changes"]:
            out.append(f"  [{c['section']}] {c['key']}: {c['from']} -> {c['to']} | {c['why']}")
        if not r["changes"]:
            out.append(L("  nothing to change in the file for this goal", "  这个目标下文件里没有需要改的项"))
        if r["menu_only_keys"]:
            out.append(L("change in the game menu, not the file: ", "请在游戏菜单里改，不改文件: ") + ", ".join(r["menu_only_keys"][:10]))
        out.append(r["menu_advice"]); out.append(r["note"])
    else:
        out.append(json.dumps(r, ensure_ascii=False, indent=1))
    return "\n".join(out)


def main():
    global LANG
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", choices=["detect", "inspect", "plan", "apply", "restore"])
    p.add_argument("--config"); p.add_argument("--goal", choices=["fps", "quality", "clarity", "battery"], default="fps")
    p.add_argument("--refresh", type=int); p.add_argument("--problems", nargs="*", choices=["crash", "stutter", "input_lag"])
    p.add_argument("--weak-gpu", action="store_true"); p.add_argument("--plan"); p.add_argument("--backup")
    p.add_argument("--yes", action="store_true", help="the player approved this exact change")
    p.add_argument("--game-closed", action="store_true", help="the player confirmed the game is closed (only when the process list cannot be read)")
    p.add_argument("--lang", default="en", choices=["en", "zh"]); p.add_argument("--brief", action="store_true"); p.add_argument("--out")
    a = p.parse_args()
    LANG = a.lang
    if a.cmd == "detect":
        r = detect()
    else:
        if not a.config or not Path(a.config).is_file():
            sys.exit(L("give --config: the player's settings file (see detect)", "请用 --config 指定玩家的设置文件（见 detect）"))
        ini = read_ini(a.config)
        if a.cmd == "inspect":
            r = {"sections": sorted({e["section"] for e in ini["entries"]}), "keys": len(ini["entries"]),
                 "recognised": {c: f"[{e['section']}] {e['key']}={e['value']}" for c, e in recognise(ini["entries"]).items()},
                 "line_endings": "CRLF" if ini["nl"] == "\r\n" else "LF", "bom": ini["bom"]}
        elif a.cmd == "plan":
            r = propose(a, ini)
        elif a.cmd == "apply":
            plan = json.loads(Path(a.plan).read_text())
            check_closed(a)
            if not a.yes:
                sys.exit(L("show the player the changes and pass --yes only after they agree", "先把改动给玩家看，玩家同意后再加 --yes"))
            if plan.get("config_sha256") != ini["sha256"]:
                sys.exit("配置已变化，请重新生成方案")
            hz = plan.get("refresh")
            if hz is not None and (type(hz) is not int or not 1 <= hz <= 1000):
                sys.exit("刷新率无效")
            if plan.get("goal") not in ("fps","battery","quality","clarity"):
                sys.exit("未知画面目标")
            approved = propose(argparse.Namespace(goal=plan["goal"], problems=plan.get("problems"),
                                                 refresh=hz, weak_gpu=plan.get("weak_gpu")), ini)
            def values(data):
                return [(c["section"],c["key"],c["from"],c["to"]) for c in data["changes"]]
            if values(approved) != values(plan):
                sys.exit("配置项或目标值未通过复核，请重新生成方案")
            current = {(e["section"], e["key"]): e["value"] for e in ini["entries"]}
            stale = [c for c in plan["changes"] if current.get((c["section"], c["key"])) != c["from"]]
            if stale or len(current) != len(ini["entries"]):
                sys.exit(L("the file changed since the plan was made: plan again", "生成方案后文件已变化：请重新生成方案"))
            b = backup(a.config)
            write_ini(a.config, ini, {(c["section"], c["key"]): c["to"] for c in plan["changes"]})
            after = {(e["section"], e["key"]): e["value"] for e in read_ini(a.config)["entries"]}
            ok = all(after[(c["section"], c["key"])] == c["to"] for c in plan["changes"])
            r = {"applied": len(plan["changes"]), "verified": ok, "backup": str(b),
                 "restore": f"python3 {Path(__file__).name} restore --config \"{a.config}\" --backup \"{b}\" --yes"}
        else:  # restore
            check_closed(a)
            if not a.yes:
                sys.exit(L("confirm with the player, then pass --yes", "与玩家确认后再加 --yes"))
            b = Path(a.backup) if a.backup else max(Path(a.config).parent.glob(Path(a.config).name + ".backup-*"), default=None)
            if not b or not b.is_file():
                sys.exit(L("no backup found", "没有找到备份"))
            content = b.read_bytes()
            atomic_write(a.config, content)
            if Path(a.config).read_bytes() != content:
                sys.exit("恢复校验失败")
            r = {"restored_from": str(b)}
    if a.out:
        Path(a.out).write_text(json.dumps(r, ensure_ascii=False, indent=1))
    print(brief(a.cmd, r) if a.brief else json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
