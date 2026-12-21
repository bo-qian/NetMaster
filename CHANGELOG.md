# NetMaster 更新记录

这里记录 Windows 正式版本的变化。[Linux 版](linux/README.md) 独立维护。

## [v2.0.1](https://github.com/bo-qian/NetMaster/releases/tag/v2.0.1) · Windows 商店首发

[发布说明](docs/releases/v2.0.1.md) · [Microsoft Store 安装入口](https://apps.microsoft.com/detail/9NWH2S2M5V80) · [使用说明](windows/README.md) · [对应源码](https://github.com/bo-qian/NetMaster/tree/760bbd64a504f39e3740c423796647a30ac170e8)

- Windows 版改用 WinUI 3。概览页分别显示联网与后台守护状态，支持浅色、深色和跟随系统主题。
- 在应用内完成校园网登录、验证和保存。登录信息按当前 Windows 用户加密保存。
- 断线自动重连与 Windows 登录后启动可以单独设置。关闭窗口后，已启用的后台守护继续运行。
- 可手动测量下载速度、上传速度和延迟。日志支持实时更新、搜索、筛选和导出。

**升级提示**　商店包为 x64，版本号 `2.0.1.0`。旧版配置和日志不会自动导入，请重新配置。`2.0.0.0` 是未公开发布的送审版本。

## [v1.0.0](https://github.com/bo-qian/NetMaster/releases/tag/v1.0.0) · Windows 旧版（2026-01-23）

基于 Python 和 PySide6 的旧版校园网自动登录工具。保留[旧版说明](windows/legacy/README.md)和原下载附件，方便已有用户查阅。
