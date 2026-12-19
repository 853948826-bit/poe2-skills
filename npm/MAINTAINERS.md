# 重建 npm 版 Lite

`cli.js`、安装自检、平台清单、锁文件和打包工具在此目录。玩家的一键安装和国际服导入步骤见[中文首页](../README.md)和[英文首页](../README.en.md)。本目录的 README 保留 npm 2026.12.20 发布时的原文，便于复现安装包。

从干净的仓库根目录执行以下命令。使用 Python 3.9+、Node.js 22 和 npm 10。重新打包不需要发布权限。

```sh
cd npm
python3 tools/prepare.py
npm ci --ignore-scripts
mkdir -p dist
npm pack --ignore-scripts --pack-destination dist
python3 tools/audit.py
bash tools/acceptance.sh
```

- `prepare.py` 从固定的 npm 正式包恢复 PoB 引擎、桥接层和各平台运行库，校验包的 SHA-512 和每个文件的 SHA-256。也可传入已下载的原始 tgz 路径。它只读取归档里的运行时文件。CLI 和安装自检来自 Git，12 个技能由 `tools/sync_lite.py` 从仓库根目录的 Lite 清单生成。
- `tools/acceptance.sh` 仅在临时 HOME 中运行。首次执行需要联网获取依赖。
- 升级引擎时检查 `NOTICE.md` 中的上游版本、`tools/adapt.py` 的 Lua 语法兼容改写和 `tools/repack_pob.py` 的平台文件名单。更新对应的校验值，保留第三方许可。对照合成构筑复核结果后再发布新版本。
- 生成的技能、运行库、依赖、测试记录和 tgz 不入 Git。请勿提交角色资料、账号配置或登录凭据。
