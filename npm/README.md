# poe2-skills

流放之路 2 AI 助手 Lite，包含 12 个技能和本地 Path of Building 计算引擎。支持 PoE2 1.0 天赋树。

## 一键安装

在已安装 Node.js 20 或以上版本（含 npm 和 npx）的电脑上，打开终端或 Windows 命令提示符运行

```sh
npx poe2-skills
```

首次如果 npm 询问是否安装，核对名称为 poe2-skills 后输入 y。看到「安装完成」后重启助手或新开会话，发送「用 poe2-coach 给我的 BD 做生存体检，先看生命回复能否覆盖盛怒扣血」。请提供自己的 PoB 分享码、XML 文件或 WeGame 角色分享链接。缺少战斗面板时请另补数值。

适用于 Claude Code、Codex、DeepSeek Harness 和 WorkBuddy。需要先安装其中一种支持 SKILL.md 的助手。只使用网页对话的用户需要有本机执行脚本的环境。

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

## 安装行为

- 检测 ~/.claude、~/.workbuddy、~/.codex 和 ~/.agents。Claude Code 与 WorkBuddy 使用各自的 skills 子目录。Codex 与 DeepSeek Harness 使用 ~/.agents/skills。未检测到助手时使用 ~/.agents/skills。
- 在 ~/.poe2-skills/runtime/ 下按版本配置独立环境，包含 Python 3.12 虚拟环境、pob-mcp、LuaJIT 和 PoB 无界面计算引擎。无需手动安装 Git 或 PoB 桌面版。保留系统 Python 和现有 PoB，不注册全局 MCP 服务。
- 首次安装需联网。没有相应版本的 uv 时从 PyPI 获取并校验 SHA-256，使用 uv 按锁文件安装依赖。缺少 Python 时由 uv 自动获取，可能需要访问 GitHub。网络中断可重试。
- 本地验证创建构筑、生命值、两套武器切换、分享码导出及重新导入，通过后才安装技能。安装过程不读取或上传角色资料。分析在线角色或查询在线数据时，相关脚本需要联网。
- 相同内容跳过，同名技能升级前备份到 skills 同级的 .poe2-backup 目录。发现 Full 时停止，避免降级。自定义目录须为独立技能目录。
- 适配 macOS arm64/x64、Windows x64、Linux glibc x64/arm64。已在 macOS arm64、Windows Server 2022 x64 验证，Windows 请用 Node.js x64。保留系统运行库。Windows 需要现代 Windows 的通用运行库与 VC 运行库，Linux 需要系统 zlib。

## 检查与使用

```sh
npx poe2-skills --dry-run
npx poe2-skills doctor
npx poe2-skills --agent claude
npx poe2-skills --agent codex
npx poe2-skills --dest "./skills"
npx poe2-skills doctor --dest "./skills" --json
npx poe2-skills run poe2-coach coach.py skills
npx poe2-skills run poe2-coach coach.py checkup --lang zh --build "./build.xml"
npx poe2-skills@latest
```

安装到指定助手或目录后，检查时请带上相同的 --agent 或 --dest。升级使用最后一条命令。运行 --help 查看完整选项。不要把登录凭据、Cookie 或账号密码发给助手。

## 范围

截图查数、教练、剧情、装备系统、物品检查、技能宝石、天赋优化、流派参考、地图词缀、异界天赋、掉落过滤器和画面设置。资料版本见 VERSION。旧版天赋树请先在 PoB 中转换并核对。PoB 模拟取决于构筑设置，无法自动获取游戏实时面板。

第三方组件和来源见 NOTICE.md、POB-LICENSE.md、bridge/LICENSE.md 及 ocr/LICENSE 和 native 下的版权声明。本工具与 Grinding Gear Games 或 Path of Building 团队无隶属关系。
