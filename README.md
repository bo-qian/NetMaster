# NetMaster

上海大学校园网连接管理工具。支持 Windows、Linux 和 macOS。

Windows 版提供校园网登录信息配置、断线自动恢复、登录后启动、网络测速和日志查看。联网状态与后台守护状态分别显示；登录信息按当前 Windows 用户加密保存。

## 使用说明

| 版本 | 说明 | 状态 |
| --- | --- | --- |
| [Windows 版](windows/README.md) | 配置校园网、查看连接与守护状态、测速、查阅日志 | v2.0.1 认证通过、正在发布，公开入口尚待验证 |
| [Windows 旧版](windows/legacy/README.md) | Python 版本的使用说明 | 保留供旧用户参考 |
| [Linux 版](linux/README.md) | systemd 守护与终端界面 | 独立维护 |
| [macOS 版](#macos-终端版) | launchd 定时检查与自动重连 | 终端版 |

Windows 新版不会自动导入 Python 旧版的登录信息或日志，切换时需要重新配置。此前通过认证的 v2.0.0 旧构建已撤回；当前构建 v2.0.1 已通过认证，正在由 Microsoft Store 发布，公开安装入口尚待验证。仓库历史 Release 中的 `NetMaster.exe` 属于 Python 旧版，下载时请核对版本说明。

## macOS 终端版

在仓库根目录执行以下命令。仅使用系统自带的 zsh、curl、plutil 和 launchd。

```sh
./macos/netmaster init
nano ~/.netmaster/daemon_config.json
```

将 `login_payload` 替换为本人已有的校园网登录请求体，也可复用 Linux 版配置。仅使用 `login_payload` 和 `check_interval`（正整数秒，默认 20）。不要直接填密码。配置文件仅本人可读写，内容未加密。此版本不提供凭证采集或图形界面。

```sh
./macos/netmaster check    # 立即检查一次
./macos/netmaster start    # 启用定时检查，修改间隔或升级后再次执行
./macos/netmaster status   # 查看定时任务是否已加载
./macos/netmaster stop     # 停用并移除登录启动项，保留配置
```

启用时，脚本复制到 `~/.netmaster/netmaster`，启动项写入 `~/Library/LaunchAgents`。launchd 立即检查一次，以后按设定间隔和每次登录时执行，检查后退出。仅当联网探测被重定向到 `http://10.10.9.9/` 时才提交认证。超时和其他门户不会触发登录。学校接口使用 HTTP，请仅在可信校园网内启用。卸载时先停用，再移除上述脚本和不再需要的配置文件。

## Star History

<a href="https://www.star-history.com/?repos=bo-qian%2FNetMaster&amp;type=date&amp;legend=top-left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=bo-qian/NetMaster&amp;type=date&amp;theme=dark&amp;legend=top-left" />
    <img alt="NetMaster Star History" src="https://api.star-history.com/chart?repos=bo-qian/NetMaster&amp;type=date&amp;legend=top-left" />
  </picture>
</a>

## 开源协议

本项目采用 [MIT License](LICENSE) 开源。使用、修改和分发本项目时，请保留协议中的版权声明和许可声明。
