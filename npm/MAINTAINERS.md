# 重建 npm 版 Lite

`cli.js`、安装自检、平台清单、锁文件和打包工具在此目录。玩家的一键安装和国际服导入步骤见[中文首页](../README.md)和[英文首页](../README.en.md)。本目录的 README 保留 npm 2026.12.21 发布时的原文，便于复现安装包。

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

## Windows OCR

`prepare.py` 还会从 npm 获取固定版本的 WebAssembly 引擎和中英文模型。由 `tools/prepare_ocr.py` 比对 SHA-512，仅提取指定文件。已有三个 npm 原始 tgz 时，设置 `POE2_OCR_ARCHIVES` 为所在目录即可离线恢复这些资源。运行时只使用随包资源。修改模型或引擎时重新核对上游许可、更新摘要，并在 Windows 测试安装、自检、离线读图和修复。
