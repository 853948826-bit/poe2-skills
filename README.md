# poe2-skills 2026.12.21（精简版）

[English](README.en.md)

给《流放之路 2》玩家的 12 个 AI 技能。用自己的角色做生存体检、比较换装收益、筛掉危险地图词缀。支持 Claude Code、Codex、WorkBuddy 和 DeepSeek Harness。

## 一键安装

先装好 [Node.js 20 或更高版本](https://nodejs.org/zh-cn/download) 和上面任一款本地助手。在电脑终端或 Windows 命令提示符中运行

```sh
npx poe2-skills
```

首次若 npm 询问是否安装，核对包名为 [poe2-skills](https://www.npmjs.com/package/poe2-skills) 后输入 `y`。安装器会检测助手目录，配置 Python 3.12、LuaJIT 和本地 Path of Building（PoB）计算引擎，再实测双武器切换与分享码导入。首次下载需要联网，可能要等几分钟。已有构筑码的玩家无需安装 PoB 桌面版。

看到「安装完成」后，重启助手或新开会话。按下文准备好构筑，把它和这句话一起发给助手。

> 用 poe2-coach 给我的 BD 做生存体检。先核对主技能和武器组，再看我打 Boss 停手时为什么掉血，列出最值得改的三项。

## 截图查数与节省上下文

把裁剪过的装备、地图或面板图发给支持看图的助手，问「用 poe2-ocr 只查武器组 1 的火抗，保留正负号」。一项清楚的数值可直接回答，多行文字按问题检索，默认最多 3 行、1200 字节。地图词缀可对照本地词库。识别有疑问时核对原图。已发到对话的图片仍按助手规则计费。

安装后也可直接在本地查图，避免向模型发送整张截图。

```sh
npx poe2-skills ocr --image "panel.png" --query "火抗"
```

**Windows x64** 运行 `npx poe2-skills@latest` 即可安装或升级。首次安装需要联网，自动配置简体中文和英文 OCR。看到 `OCR OK` 后即可本地读图，无需安装 Tesseract 或配置 PATH。用 `npx poe2-skills doctor` 检查，文件损坏时重跑安装命令。截图不会发送到 OCR 服务。

macOS 可用 Swift 和 Vision，Linux 可用 PATH 中的 Tesseract 及对应语言包。缺少时可用助手看图，或用 `--stdin` 代替 `--image "panel.png"` 传入复制的文字。

工具默认不留存。仅在已裁掉账号、聊天等内容后，按需追加 `--save tank-panel --set 1`，把符合筛选条件的属性行存到本机 `~/.poe2-skills/ocr.sqlite`，不存图片。同代号同组覆盖，换装后需更新。保存后可追问和删除。

```sh
npx poe2-skills ocr --recall tank-panel --set 1 --query "冰抗"
npx poe2-skills ocr --forget tank-panel --set 1
```

## 国际服如何导入自己的角色

### 方法一 · 在 poe.ninja 找得到角色

1. 打开 [poe.ninja 的 PoE2 Builds](https://poe.ninja/poe2/builds)，选对应赛季和模式，在角色列表的 **Name** 栏输入角色名，打开自己的角色页。
2. 核对等级和 **Last fetched** 时间。找到 **Import Code for Path of Building**，在输入框内全选并复制整段长码。装备旁的复制按钮只会复制单件物品。
3. 把长码发给助手即可。也可复制该区域的 `pob2://poeninja/…` 链接，或使用 `https://poe.ninja/poe2/pob/…` 构筑链接。请保留完整参数。浏览器地址栏里的 `/builds/…/character/…` 是角色展示页，不能直接给计算脚本使用。

**无需先转成 pobb.in。** 如果搜不到角色、刚换过装备，或助手无法访问网站，请用下面的方法。

### 方法二 · 从自己的游戏账号导入最新角色

1. 打开 [Path of Building Community 的 PoE2 桌面版](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/releases/latest)，新建构筑，进入 **Import/Export Build**。
2. 在 **Character Import** 中点 **Authorize with Path of Exile**，自己在游戏官方网页完成授权。选择对应平台，点 **Start**，再选赛季和角色。
3. 依次点 **Passive Tree and Jewels** 和 **Items and Skills**。要分析两套武器，请取消勾选 **Ignore weapon swap**。核对主技能、武器组、装备和天赋。
4. 在 **Build Sharing** 点 **Generate → Copy**，把构筑码发给助手。也可保存构筑，直接把本地 `.xml` 文件路径交给能读取该文件的助手。

### 需要短链接时

在 PoB 的 **Build Sharing** 点 **Generate**，在下拉框选 **pobb.in**，再点 **Share**，复制生成的 `https://pobb.in/…` 链接。也可将长码粘贴到 [pobb.in](https://pobb.in/) 并点 **Create**。这一步会把构筑上传至第三方，持链接的人可以查看。分享前检查备注等个人信息。不要把密码、Cookie、令牌或登录授权链接发给助手。

## 国服 WeGame

把 WeGame 游戏助手生成的角色分享链接发给 `poe2-coach`。分享页能用于查看装备、技能与天赋快照。分析暴毙时请补充两套武器各自的战斗面板。精确计算最大承伤和换装收益还需要 PoB 构筑。

## 检查与更新

| 想做什么 | 终端命令 |
|---|---|
| 预览安装位置 | `npx poe2-skills --dry-run` |
| 检查技能和 PoB | `npx poe2-skills doctor` |
| 更新到最新版 | `npx poe2-skills@latest` |
| 只装到指定助手 | `npx poe2-skills --agent codex`，也可选 `claude`、`workbuddy`、`dsh` |

指定助手后，自检也要带上相同的 `--agent`。这版计算使用 PoE2 1.0 天赋树，旧构筑请先在 PoB 中转换、核对并重新导出。已在 macOS Apple Silicon 和 [Windows Server 2022 x64](https://github.com/853948826-bit/poe2-skills/actions/runs/50528883552) 实测。Windows 使用 Node.js x64。Linux x64/arm64 和 Intel Mac 尚待真机验证。

## 包含的 skill

| Skill | 依赖 | 用途 |
|---|---|---|
| `poe2-atlas-tree` | - | 流放之路2 异界天赋、刷图机制与点数路线。 |
| `poe2-campaign` | PoB | 流放之路2 剧情路线、任务奖励、开荒练级。 |
| `poe2-coach` | PoB | 流放之路2 BD 体检、暴毙排查、国服分享与下一步。 |
| `poe2-gear-system` | PoB | 流放之路2 暗金搭配、装备体系、补抗和属性。 |
| `poe2-graphics` | - | 流放之路2 画质、帧率、卡顿与闪退。 |
| `poe2-item-check` | PoB | 流放之路2 复制装备查词缀档位、空位与换装收益。 |
| `poe2-loot-filter` | - | 流放之路2 掉落过滤器、物品显示与隐藏。 |
| `poe2-map-mods` | PoB | 流放之路2 地图词缀避坑、正则、盛怒扣血与减回复。 |
| `poe2-meta-builds` | PoB | 流放之路2 赛季热门 BD、流派选择与角色对比。 |
| `poe2-ocr` | - | 流放之路2 截图识别、面板查数、装备和地图词缀取证。 |
| `poe2-passive-optimize` | PoB | 流放之路2 天赋优化、洗点、双武器和打王配置。 |
| `poe2-skill-gems` | PoB | 流放之路2 技能宝石、辅助搭配与精魂保留。 |

**已用 npx 安装的玩家可以跳过以下两节。** 如果选用 [Lite ZIP 安装包](https://github.com/853948826-bit/poe2-skills/releases/latest)，标注 PoB 的技能需要手动配置计算环境，其余技能只需 Python 3.9+。

## 手动安装 ZIP

```bash
unzip poe2-skills-lite-2026.12.21.zip && cd poe2-skills-lite-2026.12.21
python3 install.py              # 装到本机找到的所有助手：~/.claude/skills、~/.workbuddy/skills、~/.agents/skills
python3 install.py --dry-run    # 先看会改什么
```
同名的旧版本会先移到 `~/.poe2-skills/backup/<时间>/`，其他 skill 不受影响。
装好后直接用大白话问助手，比如「我的 BD 刷图老被秒」「帮我做个物品过滤器」。

**不会用命令行？** 把本文件夹里的 `AI安装指引.md` 交给你的 AI 助手，说「按这个文档帮我安装」，它会征得你同意后一步步装好并自检。
玩家使用说明见 `使用说明.md`。游戏交流 QQ 群：1049254540。精简版开源仓库：https://github.com/853948826-bit/poe2-skills

## 手动安装的 PoB 环境

步骤见 `AI安装指引.md` 第 2–4 步（命令可直接复制），或 `README.en.md` 的 Requirements 一节。已在 macOS（Apple Silicon）上测试；Linux 应同样可用；Windows 尚未测试。

## 游戏版本

PoE2 1.0 于北京时间 2026-12-12 凌晨上线。计算用 Path of Building 的 PoE2 1.0 数据（天赋树、宝石、物品；PoB 3a815eb），
过滤器类别和基底名按 NeverSink 1.0.0 版。1.0 之前保存的构筑在 PoB 里仍是旧天赋树，专项会暂停计算，请先转换、核对并重新导出。
异界天赋树已是 1.0 的新树（poe2db），地图石词缀表已按 1.0 核对（1.0 没有改动）。

## 记忆

skill 会在本机 `~/.poe2-skills/kb.sqlite` 记一份小记忆（可用 `POE2_KB_PATH` 指定别的文件）。

## 数据与许可

地图石词缀（中英文）和异界天赋树的数据来自 poe2db.tw（https://poe2db.tw），在此致谢，详见 NOTICE.md。
MIT 许可（LICENSE）。与 Grinding Gear Games、poe.ninja、poe2db、Path of Building 团队均无关联。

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
