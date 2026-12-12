#!/usr/bin/env python3
"""Install the PoE2 skills in this package into your AI agents' skill folders.

  python3 install.py                       every agent found on this computer
  python3 install.py --agent claude dsh    only these (claude | workbuddy | dsh)
  python3 install.py --dest DIR            any other skills folder
  python3 install.py --dry-run             show what would change, change nothing
  python3 install.py --doctor              check what is installed and whether Path of Building works (changes nothing)

A skill that is already installed under the same name is first moved to ~/.poe2-skills/backup/<time>/<folder>/ (outside
every skills folder, so no agent loads an old copy). Other skills in the folder are never touched.
"""
import argparse, os, re, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGENTS = {  # agent -> (folder that shows the agent is installed, its user skills folder)
    "claude": ("~/.claude", "~/.claude/skills"),
    "workbuddy": ("~/.workbuddy", "~/.workbuddy/skills"),
    "dsh": ("~/.agents", "~/.agents/skills"),  # DeepSeek Harness reads ~/.agents/skills
}


POB_TEST = """
import asyncio
from pob_mcp.bridge import BridgeProcess
from pob_mcp.locate import locate_luajit, locate_pob
async def go():
    b = BridgeProcess(locate_pob(), locate_luajit()); await b.start()
    try:
        await b.call("new_build", {}, timeout=120)
        st = (await b.call("get_stats", {"fields": ["Life"]}, timeout=120))["stats"]
        print("PoB OK, new build life", st.get("Life"))
    finally:
        await b.stop()
asyncio.run(go())
"""


def doctor():
    """Check every requirement; print OK / MISSING with the next step. Exit 1 if something needed is missing."""
    rows, home = [], Path.home()
    def row(ok, name, detail, fix=""):
        rows.append(ok); print(f"[{'OK' if ok else 'MISSING'}] {name}: {detail}" + ("" if ok else f"\n          -> {fix}"))
    row(sys.version_info >= (3, 9), "Python", sys.version.split()[0], "install Python 3.9 or newer")
    skills = sorted(d.name for d in (HERE / "skills").iterdir() if (d / "SKILL.md").is_file())
    found = {n: sum((Path(t).expanduser() / s / "SKILL.md").is_file() for s in skills) for n, (_, t) in AGENTS.items() if Path(AGENTS[n][0]).expanduser().is_dir()}
    row(any(v == len(skills) for v in found.values()), "skills installed", ", ".join(f"{n} {v}/{len(skills)}" for n, v in found.items()) or "no agent found",
        "run: python3 install.py")
    pob = Path(os.environ.get("POB_MCP_SOURCE_DIR", home / "dev/PathOfBuilding-PoE2")).expanduser()
    mcp = Path(os.environ.get("POB_MCP_DIR", home / "dev/pob-mcp")).expanduser()
    luajit = shutil.which("luajit") or next((p for p in ("/opt/homebrew/bin/luajit", "/usr/local/bin/luajit") if Path(p).is_file()), None)
    row(bool(luajit), "LuaJIT", luajit or "not found", "macOS: brew install luajit   Linux: install luajit and libluajit-5.1-dev")
    row(bool(shutil.which("uv")), "uv", shutil.which("uv") or "not found", "macOS: brew install uv   Linux: see astral.sh/uv")
    row((pob / "src/Launch.lua").is_file(), "Path of Building (PoE2) source", pob, "step 2 of AI安装指引.md (or set POB_MCP_SOURCE_DIR)")
    utf8 = next((p for p in (pob / "runtime").glob("lua-utf8.*")), None) if (pob / "runtime").is_dir() else None
    row(bool(utf8), "lua-utf8 module", utf8 or "not found", "step 3 of AI安装指引.md")
    bridge = mcp / "lua/pob_bridge.lua"
    text = bridge.read_text(encoding="utf-8", errors="ignore") if bridge.is_file() else ""
    patched = "methods.set_weapon_set" in text and "latestTreeVersion = latestTreeVersion" in text  # markers of this package's patch
    row(patched, "pob-mcp with this package's fixes", mcp if bridge.is_file() else "not found",
        "step 4 of AI安装指引.md (or set POB_MCP_DIR)" if not bridge.is_file() else
        f"older patch: cd {mcp} && git stash && git apply <this folder>/pob-mcp/pob-mcp-fixes.patch (the old changes stay in git stash)" if "methods.set_weapon_set" in text
        else "apply pob-mcp/pob-mcp-fixes.patch (step 4)")
    venv = mcp / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    if all(rows[-5:]) and venv.is_file():
        shim = next((HERE / "skills").glob("*/scripts/lua_init.lua"), None)
        env = dict(os.environ, POB_MCP_SOURCE_DIR=str(pob), **({"LUA_INIT": f"@{shim}"} if shim and os.name != "nt" else {}))
        r = subprocess.run([str(venv), "-c", POB_TEST], capture_output=True, text=True, env=env, timeout=300)
        row(r.returncode == 0 and "PoB OK" in r.stdout, "Path of Building runs", (r.stdout.strip() or r.stderr.strip()[-300:]),
            "send this message to the agent / the QQ group")
    else:
        row(False, "Path of Building runs", "not tried (fix the items above first)" if not venv.is_file() or not all(rows[-5:]) else "",
            f"run: cd {mcp} && uv sync" if bridge.is_file() and not venv.is_file() else "fix the items above")
    print("\n" + ("All set: start a new conversation with your agent." if all(rows) else
                  "Skills that need no PoB already work (loot filter, graphics, atlas tree); the rest need the items above."))
    return 0 if all(rows) else 1


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--agent", nargs="+", choices=sorted(AGENTS))
    p.add_argument("--dest", nargs="+", help="other skills folders")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--doctor", action="store_true", help="check the install and Path of Building, change nothing")
    a = p.parse_args()
    if a.doctor:
        sys.exit(doctor())
    skills = sorted(d for d in (HERE / "skills").iterdir() if (d / "SKILL.md").is_file())
    if a.dest:
        targets = [Path(x).expanduser() for x in a.dest]
    else:
        names = a.agent or [n for n, (marker, _) in AGENTS.items() if Path(marker).expanduser().is_dir()]
        targets = [Path(AGENTS[n][1]).expanduser() for n in names]
    if not targets:
        sys.exit("No agent found (~/.claude, ~/.workbuddy or ~/.agents). Use --agent or --dest.")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for t in targets:
        print(f"{'[dry run] ' if a.dry_run else ''}{t}")
        for s in skills:
            dst = t / s.name
            note = "new"
            if dst.exists():
                slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(t.resolve()).strip("/\\:"))
                bak = Path("~/.poe2-skills/backup").expanduser() / stamp / slug / s.name
                note = f"replaced (old copy in {bak})"
                if not a.dry_run:
                    bak.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(bak))
            if not a.dry_run:
                t.mkdir(parents=True, exist_ok=True)
                shutil.copytree(s, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
            print(f"  {s.name}: {note}")
    print("\nDone. Skills that compute with Path of Building need it set up once: see README (Requirements).")


if __name__ == "__main__":
    main()
