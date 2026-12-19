# AI 安装指引：流放之路2 技能包

> **精简版推荐安装方式** 已有 Node.js 20+ 时，先用 `npx poe2-skills --dry-run` 预览。按玩家意愿执行 `npx poe2-skills`，再运行 `npx poe2-skills doctor`。自检通过后提醒玩家新开会话，跳过下文。以下是 ZIP 手动安装流程。完整版请使用对应安装包。

升级时请保留原引擎与旧桥接，另用空目录安装第 2 至 4 步。助手环境中设置 `POB_MCP_SOURCE_DIR`、`POB_MCP_DIR` 指向新目录。PoB 固定 3a815eb，旧补丁与新引擎不能混用。安装和自检使用相同的 `--agent` 或 `--dest` 参数，例如 `python3 install.py --doctor --agent claude`。从 Full 改用 Lite 时如出现保留模块提示，请先让用户确认是否备份移出，避免误删。


> **这份文档是写给 AI 助手看的。** 玩家把它交给你（Claude Code、WorkBuddy、DeepSeek Harness 等），请你按下面的步骤，把同一文件夹里的技能包装到玩家电脑上，并配好计算环境。
> 玩家不一定会用命令行或 GitHub。请用简单的中文和玩家沟通，每一步说清楚在做什么。

## 你的任务

1. 把本文件夹 `skills/` 里的技能装进玩家电脑上的 AI 助手。
2. 配好 Path of Building（PoB）计算环境（大部分技能需要它来算 BD）。
3. 运行自检，确认全部可用，再告诉玩家怎么开始用。

“本文件夹”指玩家解压的安装包，或从开源仓库 https://github.com/853948826-bit/poe2-skills 下载的精简版（仓库根目录包含安装包的全部内容，下面的步骤一样适用）。

## 必须遵守

- **先说计划，再动手。** 开始前告诉玩家：要装哪些工具、放在哪些文件夹、大约多久。玩家同意后再执行。
- **不用管理员权限，不碰密码。** 不要运行 `sudo`，不要让玩家把密码发给你。需要管理员权限的步骤（例如安装 Homebrew），把命令给玩家，请玩家自己在终端里执行。
- **只动这些地方**：AI 助手的技能文件夹（由 `install.py` 处理），`~/dev/PathOfBuilding-PoE2`、`~/dev/third_party/luautf8`、`~/dev/pob-mcp`（玩家想放别处就按玩家说的），以及 `~/.poe2-skills`。这些文件夹已经存在时，先问玩家要不要沿用，不要删除或覆盖。
- **不要索要游戏账号、密码或任何登录凭证**，这套技能不需要。
- **出错就停。** 某一步失败时，把错误原文给玩家看，说明可能的原因，不要猜着绕过去。
- **网络问题让玩家决定。** 下载 GitHub 上的代码失败时，告诉玩家可能是网络原因，问玩家是否有代理可用；不要自作主张换成来历不明的镜像。

## 第 0 步：确认环境

在本文件夹里运行：

```bash
python3 --version          # 需要 3.9 或更高
python3 install.py --doctor
```

`--doctor` 只检查、不修改任何东西，会列出哪些已经装好、哪些缺失。根据结果决定后面要做哪几步，已经 `OK` 的步骤直接跳过。

- **操作系统**：macOS（Apple Silicon）已测试；Linux 应同样可用；**Windows 尚未测试**，请如实告诉玩家：第 1 步可以照做，PoB 计算环境可以参考 pob-mcp 项目自己的 Windows 说明（安装 PoB 正式版后设置环境变量 `POB_MCP_INSTALL_DIR`），不保证能用。
- **问玩家想用哪些功能。** 如果只用物品过滤器、画面设置、异界天赋（完整版另有市集囤货、藏身处倒卖），只需要第 1 步，不必配 PoB。

## 第 1 步：把技能装进 AI 助手

```bash
python3 install.py --dry-run    # 先看会装到哪里，给玩家看
python3 install.py              # 装进本机找到的所有 AI 助手
```

- 只装到某一个助手：`python3 install.py --agent claude`（可选 `claude`、`workbuddy`、`dsh`）。
- 已有同名技能时，旧版本会先备份到 `~/.poe2-skills/backup/<时间>/`，其他技能不受影响。

## 第 2 步：工具和 PoB 源码（需要 PoB 的功能才做）

**macOS**（需要已安装 Homebrew；没有的话请玩家先按 brew.sh 的说明自己安装）：

```bash
brew install luajit uv git
```

**Linux**：用系统的包管理器装 `luajit`、`libluajit-5.1-dev`、`git`、编译器（`cc`）；`uv` 按 astral.sh/uv 的说明安装。

下载 PoB（PoE2）源码，只取需要的部分，不下载图片：

```bash
git clone --filter=blob:none --no-checkout --depth 1 https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2.git ~/dev/PathOfBuilding-PoE2
cd ~/dev/PathOfBuilding-PoE2 && git sparse-checkout init --no-cone
printf '%s\n' '/src/' '/runtime/lua/' '!*.png' '!*.dds' '!*.zst' '!*.jpg' '!*.webp' '!*.dll' > .git/info/sparse-checkout && git fetch --depth 1 origin 3a815eba6c5cf38433e148e19cd2fc90b2a5112b && git checkout --detach 3a815eba6c5cf38433e148e19cd2fc90b2a5112b
```

检查：`ls ~/dev/PathOfBuilding-PoE2/src/Launch.lua` 能看到文件。

## 第 3 步：编译 lua-utf8 小模块

```bash
git clone --depth 1 https://github.com/starwing/luautf8.git ~/dev/third_party/luautf8
# macOS：
cc -O2 -fPIC -bundle -undefined dynamic_lookup -I"$(brew --prefix luajit)/include/luajit-2.1" \
   ~/dev/third_party/luautf8/lutf8lib.c -o ~/dev/PathOfBuilding-PoE2/runtime/lua-utf8.so
# Linux：把上面的 "-bundle -undefined dynamic_lookup" 换成 "-shared"，头文件目录用 /usr/include/luajit-2.1
```

检查：`ls ~/dev/PathOfBuilding-PoE2/runtime/lua-utf8.so` 能看到文件。

## 第 4 步：pob-mcp，并打上本包自带的补丁

先回到本文件夹（有 `install.py` 的那个），记下它的路径：

```bash
PKG="$PWD"
git clone https://github.com/juddisjudd/pob-mcp.git ~/dev/pob-mcp
cd ~/dev/pob-mcp && git checkout "$(cat "$PKG/pob-mcp/BASE_COMMIT")" && git apply "$PKG/pob-mcp/pob-mcp-fixes.patch" && uv sync
```

补丁修正了分享码读写、随机崩溃、数值不刷新等问题，并加了这套技能要用的功能，必须打上。`git apply` 报错时停下，把错误给玩家看。

## 第 5 步：自检

回到本文件夹：

```bash
python3 install.py --doctor
```

全部显示 `OK`、最后一行是 `All set` 才算完成。最后一项"Path of Building runs"会真的启动一次 PoB，可能要半分钟；电脑很忙时会更久。

## 第 6 步：告诉玩家

用简单的话告诉玩家：

1. 装到了哪些 AI 助手、一共几个技能；
2. **要新开一个对话**，技能才会生效；
3. 准备好自己的 BD（PoB 分享码、构筑链接或 `.pob` 文件），直接用自己的话问，比如：
   - "我玩流放之路2，BD 是 <分享码>，刷图老是暴毙，从哪开始改？"
   - "帮我做一个半严格的物品过滤器。"
4. 详细用法看本文件夹里的 `使用说明.md`；
5. 有问题可以到游戏交流 QQ 群 **1049254540** 反馈，也可以在精简版开源仓库 https://github.com/853948826-bit/poe2-skills 提 Issue。

## 常见问题

| 现象 | 处理 |
|---|---|
| `git clone` 很慢或失败 | 多半是网络原因。告诉玩家，问是否有代理；不要换成来历不明的镜像 |
| `brew: command not found` | 玩家没装 Homebrew，请玩家按 brew.sh 的说明自己安装（需要电脑密码），装好后继续 |
| 之前装过旧版技能包，自检提示 `older patch` | 在新目录执行第 4 步，设置 `POB_MCP_DIR` 后重跑自检，保留旧目录 |
| PoB 是很早以前下载的 | 在新目录按第 2、3 步安装指定提交，设置 `POB_MCP_SOURCE_DIR` 后重跑自检 |
| `git apply` 失败 | 确认第 4 步先执行了 `git checkout <BASE_COMMIT>`；`~/dev/pob-mcp` 原本就存在时，先问玩家能否另放一个位置，再设置 `POB_MCP_DIR` |
| 自检最后一项超时 | 电脑太忙。请玩家关掉占资源的大程序后再跑一次 `python3 install.py --doctor` |
| 装在了别的位置 | 设置环境变量 `POB_MCP_DIR`（pob-mcp 的位置）和 `POB_MCP_SOURCE_DIR`（PoB 源码的位置），再跑自检 |
| 沙盒类助手提示没有写入权限 | 把需要写入的文件夹告诉玩家，由玩家决定是否放开权限，或请玩家在自己的终端里执行该命令 |
