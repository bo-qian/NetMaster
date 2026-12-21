# NetMaster macOS 版

上海大学校园网自动登录守护程序。终端面板和管理命令沿用 Linux 版的操作习惯，由 macOS 的用户级 LaunchAgent 管理后台进程。

## 安装与升级

准备 Python 3.9 或更新版本。在仓库根目录运行以下命令，无需 sudo。

```bash
cd macos
./install.sh
~/.netmaster/netmaster
```

新开 zsh 或 bash 终端也可输入 `netmaster`。重复安装保留配置、日志和原来已启动的守护。旧版 `macos/netmaster` 用户也请先执行安装脚本。程序安装到用户主目录，安装后可断开存放源码的外置硬盘。

浏览器登录直接使用系统自带的 Safari。安装不需要第三方 Python 包或浏览器驱动。旧版浏览器配置在升级后使用 Safari，原来的浏览器资料不会迁移。

## 首次配置

1. 按 **[6] 配置登录**，选择以下一种方式。
   - **[1] Safari 登录**。需要认证时自动在 Safari 打开校园网门户。完成登录后回到终端，按 Enter 检测联网状态并确认保存。已经联网时可直接保存，不会强制下线。守护在每次断线需要认证时只打开一次 Safari，登录仍需在网页上完成。若关闭了页面，可按 **[5]** 再次打开。NetMaster 不读取 Safari 的密码或浏览记录。
   - **[2] 导入 Linux 配置**。如需无人值守自动重连，输入本人 `daemon_config.json` 的完整路径，确认后替换当前配置。导入时检查格式，保留登录请求、检测间隔、日志期限和常用请求头。文件未加密，仅当前用户可读写，切勿上传或分享。
2. 按 **[5] 测试登录**。请在校园网需要认证时测试。当前已联网时不会主动注销或将在线状态当成验证成功。测试其他配置前可先按 **[2]** 停止守护，在门户自行下线。
3. 按 **[1] 启动守护**。登录 macOS 后自动启动，默认每 20 秒检查一次。确认需要认证后，根据配置打开 Safari 或执行自动重连。只在可信校园网内启用。
4. 按 **[3] 重启守护** 使修改后的 `check_interval`（秒）或 `max_log_days`（天）生效。按 **[q]** 退出面板，后台继续运行。按 **[2]** 停止并取消登录启动。

## 已绑定的本机脚本

面板显示“本机脚本 · 校园网自动登录”时，保持守护运行即可。按 **[q]** 关闭面板不会停止守护。**[6]** 中保存其他配置会替换现有绑定。旧面板需要退出后重新打开。

此模式适用于已有兼容脚本、固定使用同一校园网线路的用户，需要手动启用。安装程序不会查找登录脚本。只有选用此模式后，守护才会读取脚本中的常量。

1. 确认本人已有的 `~/Documents/shunetreLogin.py` 在 `login_shunet_auto` 函数内用字符串常量定义了 `USERNAME`、`PASSWORD` 和学校门户的 `POST_URL`。文件必须归当前用户所有，且不能是符号链接或允许其他用户写入。请勿把该文件放入仓库。
2. 在可信的有线校园网下核对网卡、网关与子网。停止守护，编辑本机 `~/.netmaster/daemon_config.json`。下面仅为格式示例，三个网络字段都要换成本机实际值。

   ```json
   {
     "mode": "shunet",
     "interface": "en1",
     "router": "192.0.2.1",
     "subnet": "192.0.2.0/24",
     "check_interval": 20,
     "max_log_days": 7
   }
   ```

3. 按 **[1]** 启动守护，按 **[4]** 查看是否读到登录信息。当前已联网时不会主动注销，需在下一次需要认证时验证自动登录。

请保留文稿目录的文件读取权限。NetMaster 只解析脚本中的登录常量，不执行脚本，配置文件只保留模式、线路及时间设置。无需另行启动旧脚本。学校门户使用 HTTP，请仅在可信校园网使用。

- 未接入绑定线路时不发送登录信息。接回原网卡、网关和子网后会继续检查。换网卡或网段后须重新核对绑定。
- 需要认证时，守护从学校门户获取与本机地址匹配的本次参数。认证成功后再次检查外网。门户可达但无法确认需要登录时会继续检测。
- 认证被拒后暂停重复提交。请检查脚本中的登录信息，修正后按 **[3]** 重启守护。按 **[4]** 查看重连结果。

## 日志与管理命令

按 **[4]** 查看最近 10 条日志。按 **[f]** 实时追踪，**[a]** 完整浏览，**[g]** 搜索关键词，**[q]** 返回。日志默认保留 7 天，单文件达到 1 MiB 时轮换，保留一份旧日志。

```bash
~/.netmaster/ctl.sh start
~/.netmaster/ctl.sh stop
~/.netmaster/ctl.sh restart
~/.netmaster/ctl.sh status     # 守护进程及登录启动状态
~/.netmaster/ctl.sh logs       # Ctrl+C 返回
~/.netmaster/ctl.sh configure
~/.netmaster/ctl.sh test
~/.netmaster/ctl.sh check      # 单次检测，必要时重连
```

## 文件结构

```text
~/.netmaster/
├── netmaster                  # 终端入口
├── netmaster_tui.py           # 控制面板
├── netmaster_daemon.py        # 网络检测、认证与日志
├── capture_payload.py         # Safari 登录与 Linux 配置导入
├── daemon_config.example.json # 配置示例
├── daemon_config.json         # 个人配置
├── netmaster.plist            # LaunchAgent 模板
├── ctl.sh                     # 启停与管理
├── uninstall.sh
├── .venv/                     # 私有 Python 环境
└── logs/netmaster.log
```

启用时生成 `~/Library/LaunchAgents/io.github.bo-qian.NetMaster.plist`，停止时移除。请保留用户主目录下的安装文件。

## 卸载

执行 `~/.netmaster/uninstall.sh`。输入 `yes` 移除程序和启动项并保留个人数据，输入 `purge` 同时删除登录配置、旧版独立浏览器资料和程序日志，其他输入取消。

## 离线测试

在仓库的 `macos` 目录执行 `python3 -B -m unittest -v test_netmaster`。测试在本机模拟门户，使用虚构配置，不连接学校或改动已安装的服务。
