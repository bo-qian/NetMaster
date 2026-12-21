# NetMaster 软件架构

Windows 版由 WinUI 3 界面和独立的后台进程组成。两者共用 Core 库，通过当前用户的命名管道传递命令和状态。Linux 版由独立的 Python 程序和 systemd 服务组成。

## Windows 运行路径

```text
NetMaster.exe
  主窗口 → WorkerClient ── 命名管道 ──→ NetMaster.Worker.exe
         ← 状态快照与命令结果 ←──────── GuardianEngine
                                         ├─ 网络检测及认证
                                         └─ 配置、凭据与日志
```

| 关注点 | 实现入口 | 调整时要保留的行为 |
| --- | --- | --- |
| 概览、配置、日志和设置 | [主窗口](../../windows/NetMaster/MainWindow.xaml) · [状态刷新](../../windows/NetMaster/MainWindow.Business.cs) | 联网状态和守护状态分别展示。关闭窗口后，已启用的后台守护继续运行。 |
| 网页认证与配置 | [配置页](../../windows/NetMaster/MainWindow.Configuration.cs) · [配置状态机](../../windows/NetMaster.Core/ConfigurationSession.cs) · [网页事件判定](../../windows/NetMaster.Core/PortalCapture.cs) | 本次配置只能验证本次获取的信息。状态轮询不能覆盖配置过程。 |
| 进程通信 | [WorkerClient](../../windows/NetMaster.Core/WorkerClient.cs) · [协议模型](../../windows/NetMaster.Core/Models.cs) · [后台入口](../../windows/NetMaster.Worker/Program.cs) | 客户端按需启动后台。同一数据主目录对应的后台通过互斥量避免重复启动。 |
| 自动重连 | [GuardianEngine](../../windows/NetMaster.Core/GuardianEngine.cs) · [网络服务](../../windows/NetMaster.Core/NetworkServices.cs) | 区分断网、等待校园网认证和凭据被拒。手动配置和测速时临时暂停后台重连。 |
| 测速 | [SpeedService](../../windows/NetMaster.Core/SpeedService.cs) | 用户主动发起，先确认联网，支持取消，保留时间和流量上限。 |
| 存储与日志 | [AppStorage、LogStore、LogReader](../../windows/NetMaster.Core/Storage.cs) | 凭据按当前 Windows 用户加密。日志和诊断信息不得写入登录请求或凭据。 |

## 三个容易混淆的行为

**测试、保存和自动重连。** 用户确认重新配置后，旧登录信息会清除，自动重连会暂停。只有本次信息验证通过，才允许保存。保存失败时保留已验证信息供重试。取消配置不会恢复旧账号。外部浏览器登录只能用于访问网页。

**登录后启动和断线重连。** 商店版通过 [包清单](../../windows/NetMaster/Package.appxmanifest) 中的 `NetMasterGuardian` 启动后台。未打包版本使用 [Windows 任务计划](../../windows/NetMaster.Core/StartupRegistration.cs)。断线时是否尝试登录由守护设置决定。测试一种启动方式不能覆盖另一种。

**迁移和首次配置。** 数据默认保存在 `%LOCALAPPDATA%\NetMaster` 下，可在设置中更改配置和日志目录。代码中对早期 WinUI 目录的迁移与 [Python 旧版](../../windows/legacy/README.md) 无关。从 Python 版切换时需要重新配置。数据处理范围见[隐私说明](../privacy-policy.md)。

## Linux 运行路径

[安装脚本](../../linux/install.sh) 部署 [systemd 服务](../../linux/netmaster.service)、[守护程序](../../linux/netmaster_daemon.py) 和[终端控制面板](../../linux/netmaster_tui.py)。修改时同时检查 [卸载逻辑](../../linux/uninstall.sh) 与 [Linux 使用说明](../../linux/README.md)。Windows 的 DPAPI 和启动任务机制只适用于 Windows。
