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
import argparse, json, hashlib, os, re, shutil, subprocess, sys, time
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
        assert st.get("Life", 0)>0
        for n in (2,1):
            await b.call("set_weapon_set", {"set":n})
            tree = await b.call("get_tree_state")
            import xml.etree.ElementTree as ET
            assert tree["activeWeaponSet"] == n and int(ET.fromstring(await b.snapshot()).find("Items").get("weaponSet")) == n
        print("PoB OK, new build life", st.get("Life"))
    finally:
        await b.stop()
asyncio.run(go())
"""


def doctor(targets):
    """Check every requirement; print OK / MISSING with the next step. Exit 1 if something needed is missing."""
    rows, home = [], Path.home()
    def row(ok, name, detail, fix=""):
        rows.append(ok); print(f"[{'OK' if ok else 'MISSING'}] {name}: {detail}" + ("" if ok else f"\n          -> {fix}"))
    row(sys.version_info >= (3, 9), "Python", sys.version.split()[0], "install Python 3.9 or newer")
    skills = sorted(d.name for d in (HERE / "skills").iterdir() if (d / "SKILL.md").is_file())
    manifest = json.loads((HERE / "skills.sha256.json").read_text())
    for t in targets:
        wrong = []
        for path, digest in manifest.items():
            f = t / Path(path).relative_to("skills")
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != digest:
                wrong.append(str(f.relative_to(t)))
        extras = [d for d in ("poe2-budget-upgrade", "poe2-hideout-flip", "poe2-market-stockpile")
                  if d not in skills and (t/d).exists()]
        row(bool(manifest) and not wrong, f"skills at {t}", f"{len(manifest)-len(wrong)}/{len(manifest)} files {wrong[:3]}",
            "reinstall this edition to the selected target")
        if extras:
            row(False, "Full-only skills still installed", ", ".join(extras), "review and back up before moving them out")
    pob = Path(os.environ.get("POB_MCP_SOURCE_DIR", home / "dev/PathOfBuilding-PoE2")).expanduser()
    mcp = Path(os.environ.get("POB_MCP_DIR", home / "dev/pob-mcp")).expanduser()
    luajit = shutil.which("luajit") or next((p for p in ("/opt/homebrew/bin/luajit", "/usr/local/bin/luajit") if Path(p).is_file()), None)
    row(bool(luajit), "LuaJIT", luajit or "not found", "macOS: brew install luajit   Linux: install luajit and libluajit-5.1-dev")
    row(bool(shutil.which("uv")), "uv", shutil.which("uv") or "not found", "macOS: brew install uv   Linux: see astral.sh/uv")
    row((pob / "src/Launch.lua").is_file(), "Path of Building (PoE2) source", pob, "step 2 of AI安装指引.md (or set POB_MCP_SOURCE_DIR)")
    utf8 = next((p for p in (pob / "runtime").glob("lua-utf8.*")), None) if (pob / "runtime").is_dir() else None
    row(bool(utf8), "lua-utf8 module", utf8 or "not found", "step 3 of AI安装指引.md")
    bridge = mcp / "lua/pob_bridge.lua"
    pin = "3a815eba6c5cf38433e148e19cd2fc90b2a5112b"
    head = subprocess.run(["git","-C",str(pob),"rev-parse","HEAD"], text=True, capture_output=True).stdout.strip() if shutil.which("git") and pob.is_dir() else ""
    row(head == pin, "PoB revision", head or "unknown", "install revision " + pin)
    patch = (HERE / "pob-mcp/pob-mcp-fixes.patch").read_text()
    def matches(path, digest):
        if not path.is_file():
            return False
        data = path.read_bytes()
        return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest
    digests = re.findall(r"^index [a-f0-9]+\.\.([a-f0-9]{40}) ", patch, re.M)
    patched = len(digests) == 2 and all(matches(f,h) for f,h in zip((bridge, mcp/"src/pob_mcp/importers.py"), digests))
    row(patched, "pob-mcp patch", mcp, "older patch or modified files. Follow step 4 in a clean directory")
    venv = mcp / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    if all(rows[-6:]) and venv.is_file():
        shim = next((HERE / "skills").glob("*/scripts/lua_init.lua"), None)
        env = dict(os.environ, POB_MCP_SOURCE_DIR=str(pob), **({"LUA_INIT": f"@{shim}"} if shim and os.name != "nt" else {}))
        r = subprocess.run([str(venv), "-c", POB_TEST], capture_output=True, text=True, env=env, timeout=300)
        row(r.returncode == 0 and "PoB OK" in r.stdout, "Path of Building runs", (r.stdout.strip() or r.stderr.strip()[-300:]),
            "send this message to the agent / the QQ group")
    else:
        row(False, "Path of Building runs", "not tried (fix the items above first)" if not venv.is_file() or not all(rows[-6:]) else "",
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
    skills = sorted(d for d in (HERE / "skills").iterdir() if (d / "SKILL.md").is_file())
    if a.dest:
        targets = [Path(x).expanduser() for x in a.dest]
    else:
        names = a.agent or [n for n, (marker, _) in AGENTS.items() if Path(marker).expanduser().is_dir()]
        targets = [Path(AGENTS[n][1]).expanduser() for n in names]
    if not targets:
        sys.exit("No agent found (~/.claude, ~/.workbuddy or ~/.agents). Use --agent or --dest.")
    if a.doctor:
        sys.exit(doctor(targets))
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-" + str(time.time_ns())
    for t in targets:
        for old in ("poe2-budget-upgrade", "poe2-market-stockpile", "poe2-hideout-flip"):
            if old not in {s.name for s in skills} and (t/old).exists():
                print(f"WARNING Full-only skill retained: {t/old}")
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
