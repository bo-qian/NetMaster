# NetMaster 开发规范

本仓库维护 Windows 和 Linux 版本。先阅读[文档入口](docs/README.md)及本次改动对应的平台说明。执行 `git status --short --branch`，保留已有改动和分支。默认分支为 `main`，不改写已发布历史。

## 代码与数据

- Windows 使用 WinUI 3、.NET 8 和独立 Worker。改动前核对[架构](docs/development/architecture.md)和实际工程。保持 UI、Core 和 Worker 的职责边界，不随本机工具升级自动更换目标框架。
- 保持概览、配置、日志三项导航和独立设置。区分联网、守护、登录后启动以及测试和保存配置。界面修改同时考虑主题、缩放、键盘操作和错误提示。
- Linux 独立维护。保留 `windows/legacy/` 和原有用户入口，避免跨平台的无关改写。品牌资源以 [assets/branding](assets/branding/README.md) 为准。
- 使用虚构测试数据。禁止提交真实配置、登录请求、凭据、账号截图、证书私钥、运行日志和生成物。涉及安全风险时遵循 [SECURITY.md](SECURITY.md)。

## 验证与交付

- 修改 C# 或 XAML 后运行对应测试和 x64 开发构建。网页脚本变化运行 Node 测试。界面、认证和后台行为按[测试清单](docs/development/testing.md)安排实机核查，分别报告构建、自动测试和实际运行结果。
- 连接真实校园网、改变登录或启动设置、安装、打包和发布均需对应授权。常规 CI 只测试和构建开发版。正式发布遵循[发布流程](docs/development/release.md)。
- 保持用户说明、开发文档和相对链接与代码一致。公开仓库只保留可复用的技术说明和版本变化。个人交接、逐轮对话记录和本机调试路径留在仓库外。
- 使用现有 Git 身份。只提交本次工作，保留真实贡献者署名，不追加助手署名。推送前检查暂存差异和敏感内容。
