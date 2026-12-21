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
| macOS | [安装脚本与终端控制面板](macos/README.md) | 社区贡献，使用 launchd 管理后台服务 |

从 [Windows 旧版](windows/legacy/README.md) 升级时，请在新版重新配置登录。旧版的账号配置和日志不会自动导入。GitHub v1.0.0 附件中的 `NetMaster.exe` 仅适用于旧版。

## Windows 首次使用

1. 连接上海大学校园网，打开 **配置 → 开始配置**。如果当前已登录，继续操作可能短暂断网，请先结束依赖网络的任务。
2. 在应用内的学校认证页面登录。若没有自动验证，点击 **测试本次配置**。
3. 验证通过后点击 **保存并启用守护**。回到 **概览**，分别确认校园网连接状态和自动守护状态。

**日常使用**　可以分别设置断网自动重连和 Windows 登录后启动。关闭主窗口后，已启用的后台守护会继续运行。需要测网速时，在概览页点击 **开始测速**，查看下载、上传速度和延迟。

**排查断线**　在日志页按时间、级别或关键词查找网络检测和重连记录。选中一条记录即可查看详情。

![Windows 日志页，包含关键词搜索、级别和日期筛选、实时更新与导出](assets/screenshots/windows-logs.jpg)

## 常见问题

**已能上网，为什么守护还没开启？**

联网和守护是两个独立状态。先确认配置已保存，再检查概览页的 **断网自动重连** 开关。

**为什么在浏览器里登录成功，应用仍提示未配置？**

外部浏览器登录无法完成应用内配置。请回到 **配置** 页，在内嵌的校园网认证页面完成登录、验证和保存。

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
