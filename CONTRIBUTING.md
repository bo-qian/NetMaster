# 参与 NetMaster 开发

欢迎提交可复现的问题、文档修正和代码改进。请先看[文档导航](docs/README.md)，确认所涉及的平台和版本。涉及账号、凭据或隐私的问题请先读[安全报告说明](SECURITY.md)。

## 提交问题

先搜索[现有 Issues](https://github.com/bo-qian/NetMaster/issues)。报告故障时说明系统和应用版本、安装来源、校园网环境、最短复现步骤、预期与实际结果。描述自动重连问题时，分别记录联网状态和后台守护状态。请勿附上完整配置、登录请求或原始日志。

## 提交修改

1. 从最新的 `main` 新建主题分支，使用简短的英文名称，例如 `docs/windows-setup`、`fix/worker-resume`。没有写入权限时可在个人 Fork 中开发。
2. 每个 PR 解决一个明确的问题。保留项目现有格式和依赖版本，行为变化同时更新对应平台的说明。使用虚构数据补充回归测试。
3. Windows 变更按[开发指南](docs/development/windows.md)和[测试清单](docs/development/testing.md)验证。Linux 变更说明发行版、Python 版本、服务环境和测试范围。文档变更检查链接、图片和命令所在的工作目录。
4. 提交前运行 `git diff --check`，暂存后用 `git diff --cached` 复核。排除构建产物、个人环境、证书和账号信息。
5. 向 `main` 发起 PR。说明影响范围、验证结果和未覆盖场景。界面变化可附脱敏后的截图。保留原作者身份和真实共同贡献者署名。

日常贡献无需修改商店身份、执行正式打包或创建版本标签。维护者负责[发布流程](docs/development/release.md)。
