#!/usr/bin/env python3
"""Build the distributable packages: lite (without the market / trading skills) and full (every skill).

  python3 tools/package.py [--version 2026.12.10]

Writes dist/poe2-skills-lite-<version>.zip, dist/poe2-skills-full-<version>.zip and dist/SHA256SUMS.
Each zip holds skills/, install.py, README.md, README.zh-CN.md, 使用说明.md, AI安装指引.md, NOTICE.md, LICENSE, VERSION and the pob-mcp patch.
Shared modules are copied fresh from shared/; poe2market.py, poe2trade.py and poe2planner.py (with skilltree_*.json) go only into
skills whose scripts import them.
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKET = ("poe2-budget-upgrade", "poe2-hideout-flip", "poe2-market-stockpile")  # trading, prices, exchange rates
NEEDS_POB = ("poe2-budget-upgrade", "poe2-campaign", "poe2-coach", "poe2-item-check", "poe2-skill-gems", "poe2-gear-system", "poe2-map-mods", "poe2-meta-builds", "poe2-passive-optimize")
POB_DATA_ONLY = ("poe2-hideout-flip",)  # crafting reads PoB's mod data files; the rest of it needs nothing
TRADE_MODULES = ("poe2market", "poe2trade")  # never in the lite edition
LITE_DESC = {  # lite-edition descriptions of skills whose full version also trades
    "poe2-item-check": "Path of Exile 2 (PoE2) item check with the player. Reads an item the player copied in game (Ctrl+C, or "
                       "Ctrl+Alt+C with tiers), swaps it into their build in Path of Building and shows what it changes (DPS, EHP, max "
                       "hit, resistances, attributes, Spirit, mods lost), rates every mod by tier on that base and counts open affix "
                       "slots. Use for is this item good, is it an upgrade, what tier is this mod, or how many affixes are open. "
                       "流放之路2（PoE2）物品检查：复制的装备对我的 BD 提升多少、词缀第几档、还有几个空位、留着还是换掉。",
}
SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")
EDITIONS = {
    "lite": ("Lite: every skill except the market and trading ones (stockpiling, flipping, budget gear purchases).",
             "精简版：除市场与交易类（市集囤货、藏身处倒卖、预算买装备）以外的全部 skill。"),
    "full": ("Full: every skill, including the market and trading ones.", "全量版：全部 skill，包括市场与交易类。"),
}


def frontmatter(md):
    fm = re.search(r"^---\n(.*?)\n---", md.read_text(encoding="utf-8"), re.S).group(1)
    desc = re.search(r"^description: (.*)$", fm, re.M).group(1)
    en, _, zh = desc.partition(" 流放之路2")
    return en.strip(), ("流放之路2" + zh).strip() if zh else ""


def stage(edition, version, out):
    names = sorted(d.name for d in (ROOT / "skills").iterdir() if (d / "SKILL.md").is_file())
    names = [n for n in names if edition == "full" or n not in MARKET]
    shared = sorted(p for p in (ROOT / "shared").iterdir() if p.suffix in (".py", ".lua"))
    shared_names = {p.name for p in shared}
    for n in names:
        src, dst = ROOT / "skills" / n, out / "skills" / n
        shutil.copytree(src, dst, ignore=lambda d, fs: [f for f in fs if f in shared_names and Path(d).name == "scripts"] + list(SKIP(d, fs)))
        (dst / "scripts").mkdir(exist_ok=True)
        own = " ".join(p.read_text(encoding="utf-8") for p in (dst / "scripts").glob("*.py"))
        for p in shared:
            mod = p.stem
            if mod in ("poe2market", "poe2trade", "poe2planner") and not re.search(rf"^\s*(import|from) {mod}\b", own, re.M):
                continue
            if mod in TRADE_MODULES and edition == "lite":  # trading code stays out of the lite edition
                continue
            shutil.copy2(p, dst / "scripts" / p.name)
            if mod == "poe2planner":  # its 1.0 passive-tree graph travels with it
                for g in (ROOT / "shared").glob("skilltree_*.json"):
                    shutil.copy2(g, dst / "scripts" / g.name)
        if edition == "lite":  # drop the full-only parts of SKILL.md (e.g. selling help in poe2-item-check)
            md = dst / "SKILL.md"
            s = re.sub(r"\n?<!-- full-only -->.*?<!-- /full-only -->", "", md.read_text(encoding="utf-8"), flags=re.S)
            if n in LITE_DESC:
                s = re.sub(r"^description: .*$", "description: " + LITE_DESC[n], s, count=1, flags=re.M)
            s = re.sub(r"^   - \[Trade site\].*\n", "", s, flags=re.M)
            md.write_text(s, encoding="utf-8")
        else:
            md = dst / "SKILL.md"
            md.write_text(re.sub(r"<!-- /?full-only -->\n?", "", md.read_text(encoding="utf-8")), encoding="utf-8")
    shutil.copy2(ROOT / "tools/install.py", out / "install.py")
    shutil.copy2(ROOT / "LICENSE", out / "LICENSE")
    shutil.copytree(ROOT / "tools/pob-mcp", out / "pob-mcp", ignore=SKIP)
    (out / "VERSION").write_text(f"{version} ({edition}); game data: PoE2 1.0 (Path of Building 3a815eb, NeverSink 1.0, Atlas tree and waystone mods checked 2026-12-12)\n")
    rows = [(n, *frontmatter(out / "skills" / n / "SKILL.md")) for n in names]
    need = lambda n: "PoB" if n in NEEDS_POB else "PoB data" if n in POB_DATA_ONLY else "-"
    (out / "README.md").write_text(readme_en(edition, version, rows, need), encoding="utf-8")
    (out / "README.zh-CN.md").write_text(readme_zh(edition, version, rows, need), encoding="utf-8")
    guide = (ROOT / "docs/使用说明.md").read_text(encoding="utf-8")  # player guide; market parts are full-only
    guide = (re.sub(r"\n?<!-- full-only -->.*?<!-- /full-only -->", "", guide, flags=re.S) if edition == "lite"
             else re.sub(r"<!-- /?full-only -->\n?", "", guide))
    guide = guide.replace("本包提供多个技能", f"本包提供 {len(names)} 个技能")
    (out / "使用说明.md").write_text(guide.replace("poe2-skills-<版本>", f"poe2-skills-{edition}-{version}"), encoding="utf-8")
    shutil.copy2(ROOT / "docs/AI安装指引.md", out / "AI安装指引.md")  # handed to the player's agent to do the install
    man = json.loads((ROOT / "tools/refresh/manifest.json").read_text()) if (ROOT / "tools/refresh/manifest.json").exists() else {}
    data = "".join(f"\n  - `{k.split('skills/', 1)[-1]}`: {v.get('source')} (read {v.get('read')}, game {v.get('game_version')})"
                   for k, v in man.items() if any(k.startswith(f"skills/{n}/") for n in names)
                   or (k.startswith("shared/") and any(out.rglob(Path(k).name))))  # shared data travels with the skills that use it
    (out / "NOTICE.md").write_text(NOTICE + ("\n- **Bundled game data and where it came from:**" + data + "\n" if data else ""), encoding="utf-8")
    manifest = {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((out/"skills").rglob("*")) if p.is_file()}
    (out/"skills.sha256.json").write_text(json.dumps(manifest, indent=2, sort_keys=True)+"\n")
    return names


SETUP = """```bash
# Run from the unzipped directory
PKG="$PWD"
# 1. tools
brew install luajit uv            # Linux: luajit libluajit-5.1-dev, and uv from astral.sh

# 2. Path of Building (PoE2) source; a sparse checkout without images is enough
git clone --filter=blob:none --no-checkout --depth 1 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2.git ~/dev/PathOfBuilding-PoE2
cd ~/dev/PathOfBuilding-PoE2 && git sparse-checkout init --no-cone
printf '%s\\n' '/src/' '/runtime/lua/' '!*.png' '!*.dds' '!*.zst' '!*.jpg' '!*.webp' '!*.dll' > .git/info/sparse-checkout && git fetch --depth 1 origin 3a815eba6c5cf38433e148e19cd2fc90b2a5112b && git checkout --detach 3a815eba6c5cf38433e148e19cd2fc90b2a5112b

# 3. lua-utf8 native module
git clone --depth 1 https://github.com/starwing/luautf8.git ~/dev/third_party/luautf8
cc -O2 -fPIC -bundle -undefined dynamic_lookup -I"$(brew --prefix luajit)/include/luajit-2.1" \\
   ~/dev/third_party/luautf8/lutf8lib.c -o ~/dev/PathOfBuilding-PoE2/runtime/lua-utf8.so   # Linux: -shared instead of -bundle -undefined dynamic_lookup

# 4. pob-mcp with the fixes shipped in this package
git clone https://github.com/juddisjudd/pob-mcp.git ~/dev/pob-mcp
cd ~/dev/pob-mcp && git checkout "$(cat "$PKG/pob-mcp/BASE_COMMIT")" && git apply "$PKG/pob-mcp/pob-mcp-fixes.patch" && uv sync
```
Other locations: set `POB_MCP_DIR` and `POB_MCP_SOURCE_DIR`. Tested on macOS (Apple Silicon); Linux should work the same way; Windows is not tested yet."""


def readme_en(edition, version, rows, need):
    table = "\n".join(f"| `{n}` | {need(n)} | {en} |" for n, en, _ in rows)
    intro = (ROOT / "docs/quickstart.en.md").read_text(encoding="utf-8").strip() if edition == "lite" else f"""Path of Exile 2 skills for AI agents: Claude Code, WorkBuddy and DeepSeek Harness (dsh). Each skill works with the player:
it asks first, computes with the real Path of Building engine where it can, labels every claim by source, and lets the
player decide. The skills never trade, buy or log in for the player.

{EDITIONS[edition][0]}"""
    install = """**[Manual ZIP installation](https://github.com/853948826-bit/poe2-skills/releases/latest)** is optional. The npm installer already sets up PoB. If you use the ZIP instead, skills marked PoB need the manual setup below. Other skills need Python 3.9+.

## Manual ZIP installation""" if edition == "lite" else """PoB = needs Path of Building and pob-mcp set up once (below). "PoB data" = only its crafting part reads PoB's data files.
The others need only Python 3.9+.

## Install"""
    return f"""# poe2-skills {version} ({edition})

{intro}

## Skills

| Skill | Needs | What it does |
|---|---|---|
{table}

{install}

```bash
unzip poe2-skills-{edition}-{version}.zip && cd poe2-skills-{edition}-{version}
python3 install.py              # every agent found: ~/.claude/skills, ~/.workbuddy/skills, ~/.agents/skills
python3 install.py --dry-run    # see first what it would change
```
An installed skill with the same name is first moved to `~/.poe2-skills/backup/<time>/`; other skills are not touched.
Not used to a terminal? Give `AI安装指引.md` (agent install guide, in Chinese) to your agent and ask it to install from it; it asks
before each change and runs `python3 install.py --doctor` at the end. Player community (QQ group): 1049254540.
Lite edition source: https://github.com/853948826-bit/poe2-skills
Then ask your agent in plain words, for example "my build keeps getting one-shot in maps" or "make me a loot filter".

## Requirements for manual PoB setup

{SETUP}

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
"""


def readme_zh(edition, version, rows, need):
    table = "\n".join(f"| `{n}` | {need(n)} | {zh} |" for n, _, zh in rows)
    intro = (ROOT / "docs/quickstart.zh-CN.md").read_text(encoding="utf-8").strip() if edition == "lite" else f"""给 AI 助手用的《流放之路2》skill，支持 Claude Code、WorkBuddy、DeepSeek Harness（dsh）。每个 skill 都和玩家一起完成：
先问情况，能算的用真实的 Path of Building 引擎算，每条结论标明来源，最后由玩家决定。skill 从不替玩家交易、购买或登录。

{EDITIONS[edition][1]}"""
    install = """**已用 npx 安装的玩家可以跳过以下两节。** 如果选用 [Lite ZIP 安装包](https://github.com/853948826-bit/poe2-skills/releases/latest)，标注 PoB 的技能需要手动配置计算环境，其余技能只需 Python 3.9+。

## 手动安装 ZIP""" if edition == "lite" else """「PoB」表示需要先装一次 Path of Building 和 pob-mcp（见下文）；「PoB data」表示只有制作部分读取 PoB 的数据文件。其余只需 Python 3.9+。

## 安装"""
    return f"""# poe2-skills {version}（{ "精简版" if edition == "lite" else "全量版"}）

{intro}

## 包含的 skill

| Skill | 依赖 | 用途 |
|---|---|---|
{table}

{install}

```bash
unzip poe2-skills-{edition}-{version}.zip && cd poe2-skills-{edition}-{version}
python3 install.py              # 装到本机找到的所有助手：~/.claude/skills、~/.workbuddy/skills、~/.agents/skills
python3 install.py --dry-run    # 先看会改什么
```
同名的旧版本会先移到 `~/.poe2-skills/backup/<时间>/`，其他 skill 不受影响。
装好后直接用大白话问助手，比如「我的 BD 刷图老被秒」「帮我做个物品过滤器」。

**不会用命令行？** 把本文件夹里的 `AI安装指引.md` 交给你的 AI 助手，说「按这个文档帮我安装」，它会征得你同意后一步步装好并自检。
玩家使用说明见 `使用说明.md`。游戏交流 QQ 群：1049254540。精简版开源仓库：https://github.com/853948826-bit/poe2-skills

## 手动安装的 PoB 环境

步骤见英文 README.md 的 Requirements 一节（命令相同）。已在 macOS（Apple Silicon）上测试；Linux 应同样可用；Windows 尚未测试。

## 游戏版本

PoE2 1.0 于北京时间 2026-12-12 凌晨上线。计算用 Path of Building 的 PoE2 1.0 数据（天赋树、宝石、物品；PoB 3a815eb），
过滤器类别和基底名按 NeverSink 1.0.0 版。1.0 之前保存的构筑在 PoB 里仍是旧天赋树，专项会暂停计算，请先转换、核对并重新导出。
异界天赋树已是 1.0 的新树（poe2db），地图石词缀表已按 1.0 核对（1.0 没有改动）。

## 记忆

skill 会在本机 `~/.poe2-skills/kb.sqlite` 记一份小记忆（可用 `POE2_KB_PATH` 指定别的文件）。

## 数据与许可

地图石词缀（中英文）和异界天赋树的数据来自 poe2db.tw（https://poe2db.tw），在此致谢，详见 NOTICE.md。
MIT 许可（LICENSE）。与 Grinding Gear Games、poe.ninja、poe2db、Path of Building 团队均无关联。
"""


NOTICE = """# Notices

- **Path of Building (PoE2)** and **pob-mcp** are MIT-licensed by their authors. They are not bundled; `pob-mcp/` holds a
  patch with fixes to pob-mcp at the commit in `pob-mcp/BASE_COMMIT`.
- **NeverSink's PoE2 loot filter** (MIT, NeverSinkDev) is downloaded by `poe2-loot-filter` from NeverSink's GitHub when a
  filter is built; generated filters keep NeverSink's credit. `poe2_filter_names.json` lists item class and base names taken
  from that filter and from Path of Building's base data.
- **poe2db.tw** (https://poe2db.tw), with thanks: the waystone modifier list in English and Simplified Chinese
  (`poe2-map-mods/data/waystone_mods.json`, read 2026-12-09, checked against game 1.0 on 2026-12-12) and the Atlas passive tree
  (`poe2-atlas-tree/data/atlas_tree.json`, game 1.0, read 2026-12-12) come from poe2db and are included with credit to poe2db.
- **Grinding Gear Games' passive tree export** (github.com/grindinggear/poe2-skilltree-export, 1.0.0): `skilltree_1_0_0.json`
  is a compact graph of it, used to check links to the online planner. The game data itself belongs to Grinding Gear Games.
- Game names and text belong to **Grinding Gear Games**. This project is not affiliated with or endorsed by Grinding Gear
  Games, poe.ninja, poe2db or the Path of Building team.
- Online data is read the way a visitor reads it: poe.ninja pages and its public PoB export, the official trade site in a
  browser. The skills never call the trade site's API or other undocumented endpoints.
"""


def check(out, edition):
    names = [d.name for d in (out / "skills").iterdir()]
    problems = []
    if edition == "lite":
        problems += [f"market skill in lite: {n}" for n in names if n in MARKET]
        problems += [f"trade module in lite: {p}" for m in TRADE_MODULES for p in out.rglob(m + ".py")]
        problems += [f"full-only section left in lite: {md}" for md in [*out.glob("skills/*/SKILL.md"), out / "使用说明.md"] if "full-only" in md.read_text(encoding="utf-8")]
        problems += [f"使用说明.md mentions a market skill: {m}" for m in MARKET if m in (out / "使用说明.md").read_text(encoding="utf-8")]
        for md in out.glob("skills/*/SKILL.md"):
            for line in md.read_text(encoding="utf-8").splitlines():
                if any(m in line for m in MARKET) and "if installed" not in line:
                    problems.append(f"{md.parent.name} points at a market skill: {line[:80]}")
    for p in out.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".md", ".json", ".lua", ".txt") and re.search(r"/Users/|C:\\\\Users\\\\", p.read_text(encoding="utf-8", errors="ignore")):
            problems.append(f"local path in {p.relative_to(out)}")
    return problems


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--version", default=time.strftime("%Y.%m.%d"))
    v = a.parse_args().version
    subprocess.run(["bash", str(ROOT / "tools/sync_skills.sh"), "--check"], check=True, capture_output=True)
    dist = ROOT / "dist"; dist.mkdir(exist_ok=True)
    sums = []
    market = {name for name in MARKET if (ROOT / "skills" / name / "SKILL.md").is_file()}
    if market and market != set(MARKET):
        sys.exit("Incomplete Full source tree")
    for edition in (("lite", "full") if market else ("lite",)):
        tmp = Path(tempfile.mkdtemp()); out = tmp / f"poe2-skills-{edition}-{v}"; out.mkdir()
        names = stage(edition, v, out)
        bad = check(out, edition)
        if bad:
            sys.exit("\n".join(bad))
        z = dist / f"poe2-skills-{edition}-{v}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(out.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(tmp))
        h = hashlib.sha256(z.read_bytes()).hexdigest(); sums.append(f"{h}  {z.name}")
        print(f"{z.name}: {len(names)} skills, {z.stat().st_size // 1024} KB")
        shutil.rmtree(tmp)
    (dist / "SHA256SUMS").write_text("\n".join(sums) + "\n")


if __name__ == "__main__":
    main()
