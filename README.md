<p align="center">
  <img src="assets/branding/netmaster-icon.png" width="88" alt="NetMaster">
</p>

<h1 align="center">NetMaster 校园网助手</h1>

<p align="center">上海大学校园网断线后，自动尝试重新登录。随时查看连接状态、测速结果和重连记录。</p>

<p align="center">
  <a href="https://github.com/bo-qian/NetMaster/releases/latest"><img src="https://img.shields.io/github/v/release/bo-qian/NetMaster?label=Windows&amp;color=0969da" alt="Windows 最新版本"></a>
  <a href="https://github.com/bo-qian/NetMaster/actions/workflows/windows.yml"><img src="https://github.com/bo-qian/NetMaster/actions/workflows/windows.yml/badge.svg?branch=main" alt="Windows 自动验证"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-238636" alt="MIT 开源协议"></a>
</p>

<p align="center">
  <a href="https://apps.microsoft.com/detail/9NWH2S2M5V80"><img src="https://get.microsoft.com/images/zh-cn%20dark.svg" width="196" alt="从 Microsoft Store 获取 NetMaster"></a>
</p>

<p align="center">
  <a href="windows/README.md">Windows 使用说明</a> ·
  <a href="linux/README.md">Linux 安装指南</a> ·
  <a href="macos/README.md">macOS 安装指南</a> ·
  <a href="CHANGELOG.md">更新记录</a> ·
  <a href="https://github.com/bo-qian/NetMaster/issues">问题反馈</a>
</p>

## 适用范围与使用限制

NetMaster 适合**长期通过网线接入上海大学校园网、校园网 IP 地址相对稳定**的设备。当网络接入环境不变、校园网认证失效时，NetMaster 会尝试用已保存的认证信息重新登录。无需手动设置静态 IP。

- **固定工位**：实验室、办公室或宿舍里长期接网线的台式机、笔记本和工作站。
- **服务器与集群**：长期在线的 Linux 服务器，以及服务器集群中需要独立进行校园网认证的节点。若集群通过统一网关认证，内部节点无需逐台配置。
- **不推荐的场景**：经常移动或切换网络的笔记本，以及通过 Wi-Fi 接入的台式机等设备。

校园网 IP 地址或接入环境变化后，原先保存的认证信息可能失效。如果自动重连失败，请在当前网络下重新配置登录信息。

## 选择版本

| 平台 | 安装与使用 | 支持情况 |
| --- | --- | --- |
| Windows x64 | [从 Microsoft Store 安装](https://apps.microsoft.com/detail/9NWH2S2M5V80) | v2.0.1，图形界面，随商店更新 |
| Linux | [安装脚本与终端控制面板](linux/README.md) | 独立维护，使用 systemd 管理后台服务 |
| macOS | [安装脚本与终端控制面板](macos/README.md) | 支持钥匙串多账号、唤醒与换网检测、自动重连及今日概览 |

从 [Windows 旧版](windows/legacy/README.md) 升级时，请在新版重新配置登录。旧版的账号配置和日志不会自动导入。GitHub v1.0.0 附件中的 `NetMaster.exe` 仅适用于旧版。

## Windows 首次使用

1. 连接上海大学校园网，打开 **配置 → 开始配置**。如果当前已登录，继续操作可能短暂断网，请先结束依赖网络的任务。
2. 在应用内的学校认证页面登录。若没有自动验证，点击 **测试本次配置**。
3. 验证通过后点击 **保存并启用守护**。回到 **概览**，分别确认校园网连接状态和自动守护状态。

**日常使用**　可以分别设置断网自动重连和 Windows 登录后启动。关闭主窗口后，已启用的后台守护会继续运行。需要测网速时，在概览页点击 **开始测速**，查看下载、上传速度和延迟。

**排查断线**　在日志页按时间、级别或关键词查找网络检测和重连记录。选中一条记录即可查看详情。

![Windows 日志页，包含关键词搜索、级别和日期筛选、实时更新与导出](assets/screenshots/windows-logs.jpg)

## Linux 安装与首次使用

Linux 版通过终端面板管理自动重连，后台守护使用 systemd 用户服务。首次配置需要能打开 Firefox 的图形环境，操作时可能短暂断网。

```bash
git clone https://github.com/bo-qian/NetMaster.git
cd NetMaster/linux
./install.sh
```

安装完成后，新开终端运行 `netmaster`。如果提示找不到命令，可直接运行 `python3 ~/.netmaster/netmaster_tui.py`。

1. 按 **[6] 抓取凭证**，在程序打开的 Firefox 中登录自己的校园网账号。请妥善保管本机配置文件，不要上传或分享。
2. 按 **[5] 测试登录**。如果显示“账号已在线”，本次测试无法验证断线后能否重新登录。
3. 按 **[1] 启动守护**。默认每 20 秒检测一次网络，按 **[4] 实时日志** 查看重连记录。

通过 SSH 部署时，若安装脚本提示 systemd 用户服务不可用，请按脚本提示检查用户会话。更多命令和卸载步骤见 [Linux 安装指南](linux/README.md)。

## macOS 安装与首次使用

macOS 版在终端中显示校园网账号、网络连接、守护状态和最近三条实时日志。首次配置可以直接保存账号，无需断开当前连接。启用守护后，合盖再打开或切换网络时会重新检测连接，按当前线路获取校园网认证参数。关闭终端面板后，守护仍会运行。

在访达中打开 `~/Applications/NetMaster.app` 或运行 `netmaster` 即可进入终端面板。守护运行时，活动监视器中只有一个常驻的 `NetMaster` 进程，负责网络检测、自动认证、唤醒监听和系统通知。

### Homebrew 安装（推荐）

已安装 Homebrew 的用户可通过 [Bo Qian 的 Tap](https://github.com/bo-qian/homebrew-tap) 安装当前测试版。新版配方会校验对应标签的源码包，再在本机编译并进行本地签名。需要 Python 3.9 或更高版本，以及带 Swift 的 Xcode 或命令行工具（可运行 `xcode-select --install`）。首次编译可能需要几分钟。

```bash
brew install --cask bo-qian/tap/netmaster
```

新开终端运行 `netmaster`。通过 Homebrew 安装后，请用 Homebrew 管理升级和卸载，避免与应用内更新混用。

### DMG 安装

[下载 macOS 1.0.0 Beta 2](https://github.com/bo-qian/NetMaster/releases/tag/macos-v1.0.0-beta.2)（目标系统为 macOS 13 及以上）。Apple 芯片选 arm64，Intel 芯片选 x86_64。打开镜像后双击 NetMaster，选择「安装并打开」。发行包内置 Python，使用临时签名，未经 Apple 公证。若系统拦截，请使用下面的源码安装方式。详见 [macOS 安装与更新](macos/README.md#安装与升级)。

### 源码安装

请准备 Python 3.9 或更高版本，以及包含 Swift 编译器的 Xcode 或 Command Line Tools。尚未安装命令行工具时，可先运行 `xcode-select --install`，等待安装完成。

打开终端，依次运行以下命令。应用安装到 `~/Applications`，配置与日志保存在 `~/.netmaster`，无需 `sudo`。

```bash
git clone https://github.com/bo-qian/NetMaster.git
cd NetMaster/macos
./install.sh
~/.netmaster/netmaster
```

已经下载源码的用户可直接进入仓库的 `macos` 目录，从 `./install.sh` 开始执行。安装后，新开的 zsh 或 bash 终端可直接运行 `netmaster`。

### 配置自动重连

启动后直接进入主页。按 **[4] 账号管理** 添加或切换账号。在 **[5] 偏好设置 → [7] 权限管理** 中检查通知、定位和认证窗口控制。

在 **[5] 偏好设置 → [6] 可信网络** 中确认当前校园网，守护才会使用钥匙串自动认证。切换网络、网关变化或无法读取 Wi-Fi 名称时，守护会暂停在未识别线路上自动登录。请先核实网络，再检查 **[5] → [7] 权限管理** 中的定位权限。通知和自动关窗可选。

**macOS Beta 3（源码版）** 改进了开盖和换网后的自动重连。授权辅助功能后，NetMaster 可在可信校园网上提前关闭已核实的系统认证窗口，再重新检测并登录。[查看触发条件](macos/README.md#唤醒与换网)

**请在可信的校园网内操作。** 学校认证门户使用 HTTP，钥匙串只保护本机存储的凭据。重新配置和重连测试都可能短暂断网，请先结束重要传输。

1. 进入 **[4] 账号管理**，首次使用可选 **[2] 先保存账号**，保留当前连接并推迟验证。需要立即验证时选 **[1] 登录并添加账号**。如果已有账号，选 **[2] 添加账号**。
2. 在原生窗口输入账号和密码，保留 **保存到 macOS 钥匙串** 的勾选。若校园网已在线，程序会在你确认后注销当前连接。立即验证模式下，只有认证成功且网络恢复，程序才会保存新凭据。
3. 首次保存后可按提示启动守护并启用登录启动。要单独控制两者，用主菜单 **[1]** 启动或暂停当前守护，用 **[5] 偏好设置** 控制登录后是否自动启动。按 **[q]** 退出面板不会停止守护。

### 日常使用

| 想做什么 | 从主菜单进入 |
| --- | --- |
| 验证凭据能否自动重连 | **[2] 测试重连**。确认下线后，用当前账号重新认证并检测网络连接。 |
| 查看今天重连了几次 | **[3] 运行记录**。今日概览显示自动重连次数、成功和失败次数，以及成功重连的平均耗时。手动测试不计入统计。 |
| 切换账号或更新密码 | **[4] 账号管理**。每个账号单独保存在钥匙串中，守护只使用标有 ● 的账号。 |
| 调整检测频率和日志保留时间 | **[5] 偏好设置**。默认每 20 秒检测一次，日志保留 7 天。 |

网络检测异常时，守护会在 3 秒后复查。短暂波动只写入调试日志。若检测到校园网明确要求认证，守护会直接进入重连流程。详见 [macOS 使用指南](macos/README.md)。

![NetMaster macOS 终端面板，显示网络和守护状态、最近日志及操作菜单](assets/screenshots/macos-terminal.png)

*macOS 原生终端截图（132 列 × 30 行），校园网账号已遮挡。*

## 常见问题

**已能上网，为什么守护还没开启？**

联网和守护是两个独立状态。先确认配置已保存。Windows 用户请检查概览页的 **断网自动重连** 开关，Linux 和 macOS 用户可在主菜单按 **[1]** 启动守护。

**为什么在浏览器里登录成功，应用仍提示未配置？**

浏览器登录只恢复当前网络连接。Windows 用户请在 **配置** 页完成登录、验证和保存。Linux 用户请从终端面板按 **[6]** 打开 Firefox 完成登录。macOS 用户请在终端按 **[4] → [1]**，在原生登录窗口勾选保存到钥匙串。

**怎样报告问题？**

请在 [Issues](https://github.com/bo-qian/NetMaster/issues) 中说明系统、应用版本、操作步骤和实际结果。公开截图或日志前，请移除账号、密码、登录请求、令牌和其他个人信息。详见 [Windows 版隐私说明](docs/privacy-policy.md)。

NetMaster 由个人开发，与上海大学和 Microsoft 均无官方隶属关系。

## 参与开发

[开发文档](docs/README.md) · [贡献指南](CONTRIBUTING.md) · [安全问题报告](SECURITY.md)

## Star History

<a href="https://www.star-history.com/?repos=bo-qian%2FNetMaster&amp;type=date&amp;legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=bo-qian/NetMaster&amp;type=date&amp;theme=dark&amp;legend=top-left" />
    <img alt="NetMaster Star History" src="https://api.star-history.com/chart?repos=bo-qian/NetMaster&amp;type=date&amp;legend=top-left" />
  </picture>
</a>

## 开源协议

本项目采用 [MIT License](LICENSE)。使用、修改和分发时请保留版权声明和许可声明。
