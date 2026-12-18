"""poe2pob: shared runtime for poe2 skill scripts that drive Path of Building through pob-mcp.

- ensure_runtime(): re-exec the calling script inside pob-mcp's environment (venv python first,
  uv as fallback with a writable cache), with the bundled LuaJIT first-line shim on macOS/Linux.
- Pool: lazily started PoB worker processes and a simple parallel job runner.
- Metric helpers shared by all skills (DPS, weakest max hit, mana sustain).
"""
import asyncio, base64, errno, hashlib, json, os, sys, tempfile, zlib
import xml.etree.ElementTree as ET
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
    os.environ.setdefault("POB_MCP_SOURCE_DIR", str(Path.home() / "dev/PathOfBuilding-PoE2"))
    if os.name != "nt":
        os.environ.setdefault("LUA_INIT", "@" + str(Path(__file__).with_name("lua_init.lua")))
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
    """Read local files once per request. Cache identity must follow the contents."""
    src = src.strip().lstrip("\ufeff")
    if src.startswith("pob2://poeninja/"):
        return "https://poe.ninja/poe2/pob/" + src.split("pob2://poeninja/", 1)[1]
    if not src.startswith(("<", "http://", "https://")) and len(src) < 4096:
        try:
            f = user_path(src)
            if f.is_file():
                return f.read_text(encoding="utf-8-sig").strip()
        except OSError as e:
            if e.errno != errno.ENAMETOOLONG:
                raise
    return src


def cache_key(a, src, *extra):
    """Include all calculation flags. Never reuse a live URL or a dynamic peer list."""
    opts = {k: v for k, v in vars(a).items() if k not in ("build", "out", "brief", "workers", "no_cache")}
    if any(isinstance(v, str) and v.lower().startswith(("http://", "https://", "pob2://"))
           for v in [src, *extra]) or opts.get("peers"):
        return None
    data = [Path(sys.argv[0]).stem, src, opts, extra]
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def build_xml(src):
    if src.startswith("<"):
        return src
    raw = base64.b64decode("".join(src.split()) + "===", altchars=b"-_")
    decoder = zlib.decompressobj(47)
    data = decoder.decompress(raw, 32 * 1024 * 1024)
    if not decoder.eof:
        raise ValueError("incomplete or oversized build")
    return data.decode("utf-8-sig")


async def load_build(bridge, source, name):
    """Verify the active PoB spec before using any stats or exporting suggestions."""
    from pob_mcp.sites import fetch_code_for_url, is_supported_url
    src = normalize_source(source)
    if src.lower().startswith(("http://", "https://")):
        if not is_supported_url(src):
            raise PobCalcError("请提供支持的 PoB 分享链接、分享码或 XML 文件")
        src = await fetch_code_for_url(src)
    try:
        xml = build_xml(src)
        root = ET.fromstring(xml)
        tree = root.find("Tree")
        index = int(tree.get("activeSpec", "1")) if tree is not None else 0
        if index < 1 or root.tag != "PathOfBuilding2" or root.find("Build") is None:
            raise ValueError()
        spec = tree.findall("Spec")[index - 1]
        version = spec.get("treeVersion")
        def ids(e):
            return {int(i) for i in e.get("nodes", "").split(",") if i} if e is not None else set()
        expected = [ids(spec), ids(spec.find("WeaponSet1")), ids(spec.find("WeaponSet2"))]
        items = root.find("Items")
        active = 1
        if items is not None:
            selected = next((x for x in items.findall("ItemSet") if x.get("id") == items.get("activeItemSet","1")), items)
            active = int(items.get("weaponSet") or selected.get("weaponSet") or
                         ("2" if items.get("useSecondWeaponSet", selected.get("useSecondWeaponSet")) == "true" else "1"))
            if int(selected.get("weaponSet", active)) != active:
                raise PobCalcError("武器组与物品组不一致，请在 PoB 中重新保存")
    except (ValueError, ET.ParseError, IndexError, zlib.error) as e:
        raise PobCalcError("PoB 构筑解析失败，请重新导出 PoE2 分享码或 XML") from e
    if version != "1_0" or "nodes" not in spec.attrib:
        raise PobCalcError(f"旧树或缺少节点清单 ({version or 'unknown'} → 1_0)。请在 PoB 1.0 导入角色、确认天赋后重新导出，已停止计算。")
    if active not in (1, 2) or ids(spec.find("WeaponSet3")):
        raise PobCalcError("暂不支持第三套武器配置，请在 PoB 中检查，已停止计算。")
    await bridge.call("load_build_xml", {"xml": xml, "name": name})
    t = await bridge.call("get_tree_state")
    if t.get("treeVersion") != version or t.get("latestTreeVersion") != version or "weaponSet3Nodes" not in t:
        raise PobCalcError("PoB 版本或桥接补丁不兼容，请按 AI安装指引更新引擎和补丁")
    if t.get("activeWeaponSet") != active or t["weaponSet3Nodes"]:
        raise PobCalcError("活动武器组校验失败，已停止计算")
    actual = [set(map(int,t[k])) for k in ("allocatedNodes", "weaponSet1Nodes", "weaponSet2Nodes")]
    lost = [sorted(x-y) for x,y in zip(expected,actual)]
    added = [sorted(y-x) for x,y in zip(expected,actual)]
    if any(lost) or any(added[1:]):
        raise PobCalcError(f"导入差异（全树、武器1、武器2）缺失 {lost}，新增 {added}。请在 PoB 重新核对后导出。")
    char = await bridge.call("get_character")
    group = root.find("Build").get("mainSocketGroup")
    if group and int(group) > 0 and char.get("mainSocketGroup") != int(group):
        raise PobCalcError("主技能组发生变化，请在 PoB 重新选择主技能并导出")
    return {"tree": version, "active_weapon_set": active, "node_counts": list(map(len, actual)),
            "auto_added": added[0], "main_group": char.get("mainSocketGroup")}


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
