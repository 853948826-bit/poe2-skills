"""Build the public lite repository from this project: python3 tools/export_lite_repo.py <repo dir>

The repo gets the lite package (12 skills, install.py, 使用说明, AI安装指引, NOTICE, LICENSE, pob-mcp patch) plus the
maintenance tools (data refresh, packaging, sync, name and graph generators), with a Chinese README first. Never exported:
the market skills and trade modules, tests (they hold other players' characters), downloads, backups and staging.
Everything in <repo dir> except .git, .github and the separately versioned npm/ project is replaced, so re-running after an update gives a clean diff to commit.
"""
import importlib.util, re, shutil, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("package", ROOT / "tools/package.py")
PK = importlib.util.module_from_spec(spec); spec.loader.exec_module(PK)
TOOLS = ["tools/package.py", "tools/install.py", "tools/sync_skills.sh", "tools/gen_filter_names.py", "tools/gen_skilltree.py",
         "tools/export_lite_repo.py", "docs/quickstart.zh-CN.md", "docs/quickstart.en.md", "tools/refresh/refresh.py", "tools/refresh/README.md", "tools/refresh/manifest.json"]
GITIGNORE = "__pycache__/\n*.pyc\n.DS_Store\ndist/\ntests/out/\ntools/refresh/cache/\ntools/refresh/backup/\ntools/refresh/staging/\n"

ZH_REPO = """
## 仓库结构

| 路径 | 内容 |
|---|---|
| `skills/` | 12 个技能，每个文件夹自带所需的共享模块，可以单独复制使用 |
| [`npm/`](https://github.com/853948826-bit/poe2-skills/tree/main/npm) | npx 安装器、运行环境清单与重建工具 |
| `install.py` | 安装到本机的 AI 助手（`--dry-run` 先预览，`--doctor` 自检） |
| `使用说明.md` / `AI安装指引.md` | 给玩家的使用说明 / 交给 AI 助手代为安装的指引 |
| `pob-mcp/` | pob-mcp 的修复补丁和基准版本 |
| `shared/` | 共享模块源码（改完运行 `tools/sync_skills.sh` 复制进各技能） |
| `tools/` | 维护工具：游戏更新后的数据刷新（`tools/refresh/`）、打包、同步、生成过滤器名单和天赋连线表 |

## 维护

- 改了 `shared/` 里的模块：`bash tools/sync_skills.sh`（校验每个技能并复制到本机三个助手的技能目录）。
- 游戏更新后刷新数据：见 `tools/refresh/README.md`，每一步都有检查，可以回滚。
- 打包：`python3 tools/package.py`。
- 验收测试用到了真实玩家的角色数据，暂不随仓库公开。

## 完整版

完整版另有三个市场类技能（市集囤货、藏身处倒卖、预算内配装），物品检查还能给出挂价，安装包在 QQ 群文件里。

## 交流

游戏交流 QQ 群：**1049254540**。问题和建议也可以在本仓库提 Issue。
"""

EN_REPO = """
## Repository layout

[`npm/`](https://github.com/853948826-bit/poe2-skills/tree/main/npm) (npx installer and build tools),
`skills/` (12 skills, each with its shared modules), `install.py` (install, `--dry-run`, `--doctor`), `使用说明.md` (player guide,
Chinese), `AI安装指引.md` (install guide for an agent, Chinese), `pob-mcp/` (patch), `shared/` (shared module sources; run
`tools/sync_skills.sh` after changing them), `tools/` (data refresh after a game update, packaging, sync, generators).
The acceptance tests use real players' characters and are not published. The full edition (three market skills) is shared in
the community QQ group 1049254540.
"""


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__.splitlines()[0])
    dst = Path(sys.argv[1]).expanduser().resolve()
    dst.mkdir(parents=True, exist_ok=True)
    for p in dst.iterdir():
        if p.name not in (".git", ".github", "npm"):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    out = Path(tempfile.mkdtemp()) / "pkg"; out.mkdir()
    PK.stage("lite", time.strftime("%Y.%m.%d"), out)
    bad = PK.check(out, "lite")
    if bad:
        sys.exit("\n".join(bad))
    shutil.copytree(out, dst, dirs_exist_ok=True)
    zh = (dst / "README.zh-CN.md").read_text(encoding="utf-8").replace(
        "步骤见英文 README.md 的 Requirements 一节（命令相同）。", "步骤见 `AI安装指引.md` 第 2–4 步（命令可直接复制），或 `README.en.md` 的 Requirements 一节。")
    en = (out / "README.md").read_text(encoding="utf-8")
    for filename, body, nav, extra in (
        ("README.md", zh, "[English](README.en.md)", ZH_REPO),
        ("README.en.md", en, "[简体中文](README.md)", EN_REPO),
    ):
        title, rest = body.strip().split("\n", 1)
        (dst / filename).write_text(f"{title}\n\n{nav}\n{rest}\n{extra}", encoding="utf-8")
    (dst / "README.zh-CN.md").unlink()
    for rel in TOOLS:
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, dst / rel)
    shutil.copytree(ROOT / "tools/refresh/manual", dst / "tools/refresh/manual")
    shutil.copytree(ROOT / "tools/pob-mcp", dst / "tools/pob-mcp")
    (dst / "shared").mkdir()
    for p in (ROOT / "shared").iterdir():
        if p.suffix in (".py", ".lua", ".json") and p.stem not in PK.TRADE_MODULES:
            shutil.copy2(p, dst / "shared" / p.name)
    (dst / "docs").mkdir(exist_ok=True)  # the lite texts, as package.py reads them
    shutil.copy2(dst / "使用说明.md", dst / "docs/使用说明.md")
    shutil.copy2(dst / "AI安装指引.md", dst / "docs/AI安装指引.md")
    (dst / ".gitignore").write_text(GITIGNORE)
    # Only scan files managed by this exporter. npm/ has a separate release audit.
    exported = [p for d in dst.iterdir() if d.name not in (".git", ".github", "npm")
                for p in (d.rglob("*") if d.is_dir() else [d])]
    leaks = [str(p.relative_to(dst)) for p in exported if p.is_file() and ".git" not in p.parts and p.name != "export_lite_repo.py" and p.suffix in (".py", ".md", ".json", ".lua", ".txt", ".sh")
             and re.search(r"/Users/[A-Za-z]|C:\\\\Users\\\\[A-Za-z]|@gmail|@qq\.com", p.read_text(encoding="utf-8", errors="ignore"))]
    market = [str(p.relative_to(dst)) for p in exported if any(m in p.name for m in PK.MARKET + PK.TRADE_MODULES)]
    if leaks or market:
        sys.exit(f"stopped: private paths in {leaks}; market or trade files {market}")
    n = sum(1 for _ in (dst / "skills").iterdir())
    print(f"{dst}: {n} skills, {sum(1 for p in exported if p.is_file())} files")


if __name__ == "__main__":
    main()
