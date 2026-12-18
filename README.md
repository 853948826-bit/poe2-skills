# poe2-skills 2026.12.18（精简版）

给 AI 助手用的《流放之路2》skill，支持 Claude Code、WorkBuddy、DeepSeek Harness（dsh）。每个 skill 都和玩家一起完成：
先问情况，能算的用真实的 Path of Building 引擎算，每条结论标明来源，最后由玩家决定。skill 从不替玩家交易、购买或登录。

精简版：除市场与交易类（市集囤货、藏身处倒卖、预算买装备）以外的全部 skill。

## 包含的 skill

| Skill | 依赖 | 用途 |
|---|---|---|
| `poe2-atlas-tree` | - | 流放之路2（PoE2）异界地图天赋：按已有点数和玩法偏好规划异界天赋树路线、分阶段加点、与地图词缀联动、对比参考天赋树。 |
| `poe2-campaign` | PoB | 流放之路2（PoE2）剧情攻略：按目标 BD 定制升级路线、任务奖励怎么选、主技能前用什么过渡、升华点先后。 |
| `poe2-coach` | PoB | 流放之路2（PoE2）总入口教练：支持 WeGame 国服角色分享链接和双武器组生存排查。玩家用自己的话描述情况（BD 很弱、老是死、下一步干什么），先问关键问题、记住玩家档案、做一次 BD 快速体检，再交给合适的专项 skill。 |
| `poe2-gear-system` | PoB | 流放之路2（PoE2）BD 装备体系组合：暗金怎么搭、换哪件、预算内怎么配装、剩下的稀有装备要补哪些属性。 |
| `poe2-graphics` | - | 流放之路2（PoE2）画面设置优化：提高帧数、降低延迟、看清战场、笔记本省电、解决卡顿和崩溃。 |
| `poe2-item-check` | PoB | 流放之路2（PoE2）物品检查：复制的装备对我的 BD 提升多少、词缀第几档、还有几个空位、留着还是换掉。 |
| `poe2-loot-filter` | - | 流放之路2（PoE2）物品过滤器：按 BD 定制过滤器、选严格度、检查过滤器报错、某件物品为什么被隐藏或没高亮。 |
| `poe2-map-mods` | PoB | 流放之路2（PoE2）异界地图词缀收益：哪些词缀对我的 BD 危险、盛怒扣血和减回复地图、地图石正则、先跑哪张图、怎么在扛得住的前提下堆收益。 |
| `poe2-meta-builds` | PoB | 流放之路2（PoE2）热门 BD 分析：poe.ninja 热门构筑、某个 BD 的高玩都怎么配、我的 BD 和主流差在哪、该玩什么 BD。 |
| `poe2-passive-optimize` | PoB | 流放之路2（PoE2）天赋树诊断与优化，和玩家一起完成，用于天赋优化、洗点、加点、天赋树怎么改、BD 哪里不行、打 Boss 和清图两套天赋、武器切换天赋。 |
| `poe2-skill-gems` | PoB | 流放之路2（PoE2）技能宝石搭配：每个技能该配哪些辅助宝石、现在的辅助值不值、换哪个提升最大、精魂和属性够不够。 |

「PoB」表示需要先装一次 Path of Building 和 pob-mcp（见下文）；「PoB data」表示只有制作部分读取 PoB 的数据文件。其余只需 Python 3.9+。

## 安装

```bash
unzip poe2-skills-lite-2026.12.18.zip && cd poe2-skills-lite-2026.12.18
python3 install.py              # 装到本机找到的所有助手：~/.claude/skills、~/.workbuddy/skills、~/.agents/skills
python3 install.py --dry-run    # 先看会改什么
```
同名的旧版本会先移到 `~/.poe2-skills/backup/<时间>/`，其他 skill 不受影响。
装好后直接用大白话问助手，比如「我的 BD 刷图老被秒」「帮我做个物品过滤器」。

**不会用命令行？** 把本文件夹里的 `AI安装指引.md` 交给你的 AI 助手，说「按这个文档帮我安装」，它会征得你同意后一步步装好并自检。
玩家使用说明见 `使用说明.md`。游戏交流 QQ 群：1049254540。精简版开源仓库：https://github.com/853948826-bit/poe2-skills

## 运行环境（标了 PoB 的 skill）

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
| `skills/` | 11 个技能，每个文件夹自带所需的共享模块，可以单独复制使用 |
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
