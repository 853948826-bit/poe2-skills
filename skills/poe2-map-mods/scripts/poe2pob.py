"""poe2pob: shared runtime for poe2 skill scripts that drive Path of Building through pob-mcp.

- ensure_runtime(): re-exec the calling script inside pob-mcp's environment (venv python first,
  uv as fallback with a writable cache), with the bundled LuaJIT first-line shim on macOS/Linux.
- Pool: lazily started PoB worker processes and a simple parallel job runner.
- Metric helpers shared by all skills (DPS, weakest max hit, mana sustain).
"""
import asyncio, os, sys, tempfile
from pathlib import Path

POB_MCP_DIR = Path(os.environ.get("POB_MCP_DIR", "~/dev/pob-mcp")).expanduser()
CWD = Path(os.environ.get("_POE2_SKILL_CWD", os.getcwd()))  # caller's cwd survives the re-exec
DT = ["Physical", "Fire", "Cold", "Lightning", "Chaos"]


def user_path(p):
    return (CWD / Path(p).expanduser()).resolve()


def _longer_timeout():
    """pob-mcp waits 30 s per call; a busy machine (or the game running) can need longer. POE2_POB_TIMEOUT seconds, default 120."""
    from pob_mcp import bridge
    if getattr(bridge.BridgeProcess.call, "_poe2", False):
        return
    orig, limit = bridge.BridgeProcess.call, float(os.environ.get("POE2_POB_TIMEOUT", 120))

    async def call(self, method, params=None, timeout=None):
        return await orig(self, method, params, timeout=max(timeout or 0, limit))
    call._poe2 = True
    bridge.BridgeProcess.call = call


def ensure_runtime(script):
    """Re-exec `script` inside pob-mcp's environment unless pob_mcp is already importable."""
    try:
        import pob_mcp  # noqa: F401
        _longer_timeout()
        return
    except ImportError:
        if os.environ.get("_POE2_SKILL_REEXEC"):
            sys.exit(f"error: cannot import pob_mcp from {POB_MCP_DIR} (set POB_MCP_DIR)")
    env = dict(os.environ, _POE2_SKILL_REEXEC="1", _POE2_SKILL_CWD=os.getcwd())
    env.setdefault("POB_MCP_SOURCE_DIR", str(Path("~/dev/PathOfBuilding-PoE2").expanduser()))
    shim = Path(script).resolve().parent / "lua_init.lua"
    if shim.is_file() and os.name != "nt":
        env.setdefault("LUA_INIT", f"@{shim}")
    venv_py = POB_MCP_DIR / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    args = [os.path.abspath(script), *sys.argv[1:]]
    if venv_py.is_file():
        os.execve(str(venv_py), [str(venv_py), *args], env)
    env.setdefault("UV_CACHE_DIR", os.path.join(tempfile.gettempdir(), "uv-cache-poe2-skills"))
    os.execvpe("uv", ["uv", "run", "--quiet", "--directory", str(POB_MCP_DIR), "python", *args], env)


def normalize_source(src):
    """PoB code / URL / pob2:// link / .xml path / file holding a code -> what load_build accepts."""
    src = src.strip()
    if src.startswith("pob2://poeninja/"):
        return "https://poe.ninja/poe2/pob/" + src.split("pob2://poeninja/", 1)[1]
    if len(src) < 1024 and user_path(src).is_file():
        f = user_path(src)
        return str(f) if f.suffix.lower() == ".xml" else f.read_text().strip()
    return src


def num(st, k):
    v = st.get(k)
    return float(v) if isinstance(v, (int, float)) else 0.0


def dps(st):
    """PoB's headline Combined DPS (what poe.ninja shows); hit-only TotalDPS as fallback; minions count."""
    return max(num(st, "CombinedDPS") or num(st, "TotalDPS"), num(st, "Minion.CombinedDPS"))


def min_hit(st):
    vals = [num(st, t + "MaximumHitTaken") for t in DT]
    vals = [v for v in vals if v > 0]  # 0 = immune (e.g. Chaos Inoculation)
    return min(vals) if vals else 0.0


def mana_sustain(st):
    cost = num(st, "ManaPerSecondCost")
    gain = num(st, "ManaRegenRecovery") + num(st, "ManaLeechGainRate") + num(st, "ManaOnHitRate") + num(st, "ManaRecovery")
    return min(1.5, gain / cost) if cost > 0 else None


class PobCalcError(RuntimeError):
    """PoB calculations kept failing; partial results would mislead, so the script stops with this message."""


class Pool:
    """PoB worker processes, started on first use."""

    def __init__(self, n):
        from pob_mcp.bridge import BridgeProcess
        from pob_mcp.locate import locate_luajit, locate_pob
        pob, luajit = locate_pob(), locate_luajit()
        self.ws = [BridgeProcess(pob, luajit) for _ in range(max(1, n))]

    async def map(self, jobs, fn):
        """Run fn(bridge, job) over jobs on all workers; returns results in job order."""
        await asyncio.gather(*(w.start() for w in self.ws))
        queue, out = list(enumerate(jobs)), {}

        async def run(b):
            while queue:
                i, job = queue.pop(0)
                try:
                    out[i] = await fn(b, job)
                except Exception as e:  # noqa: BLE001 - one bad build must not stop the batch
                    out[i] = {"error": str(e)[:200]}
                    if not b.running:
                        await b.start()
        await asyncio.gather(*(run(b) for b in self.ws))
        return [out[i] for i in range(len(jobs))]

    async def map_strict(self, jobs, fn):
        """map, then retry the failed jobs once; if any still fails, raise PobCalcError instead of returning partial results."""
        res = await self.map(jobs, fn)
        bad = [i for i, r in enumerate(res) if isinstance(r, dict) and "error" in r]
        if bad:
            for i, r in zip(bad, await self.map([jobs[i] for i in bad], fn)):
                res[i] = r
            left = [r["error"] for r in res if isinstance(r, dict) and "error" in r]
            if left:
                raise PobCalcError(f"{len(left)} of {len(jobs)} PoB calculations failed after a retry (first: {left[0]}). "
                                   "If it says 'timed out', the computer is busy: close heavy programs and run again.")
        return res

    async def close(self):
        await asyncio.gather(*(w.stop() for w in self.ws if w.running))
