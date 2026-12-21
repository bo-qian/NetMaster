# 测试与验收

Windows 验证分为自动化测试、开发构建和现场验收。记录结果时注明提交、平台、包类型及实际执行的项目，未运行的项目标为未测。

## 自动化测试

在[准备好环境](windows.md)的 Windows 电脑上，从仓库根目录运行以下命令。每条命令应以退出码 0 结束。

```powershell
dotnet test windows/NetMaster.Core.Tests/NetMaster.Core.Tests.csproj --logger trx -v:minimal
node --test tools/tests/portal-capture.test.cjs tools/tests/portal-layout.test.cjs
```

接着按 [Windows 开发指南](windows.md#构建未打包的开发版) 构建 x64 预览版。检查输出中同时存在界面和 Worker。若要复查失败用例，可打开 `windows/NetMaster.Core.Tests/TestResults/` 下的 TRX 文件。

| 修改范围 | 对应测试 |
| --- | --- |
| 配置、保存和读取 | [配置状态机](../../windows/NetMaster.Core.Tests/ConfigurationSessionTests.cs)、[存储和日志](../../windows/NetMaster.Core.Tests/StorageTests.cs) |
| 后台、联网判断和启动 | [守护](../../windows/NetMaster.Core.Tests/GuardianTests.cs)、[网络](../../windows/NetMaster.Core.Tests/NetworkTests.cs)、[启动项](../../windows/NetMaster.Core.Tests/StartupRegistrationTests.cs) |
| 网页事件与布局 | [Core 网页测试](../../windows/NetMaster.Core.Tests/PortalCaptureTests.cs)、[网页事件脚本](../../tools/tests/portal-capture.test.cjs)、[页面适配脚本](../../tools/tests/portal-layout.test.cjs) |
| 网速与取消 | [测速测试](../../windows/NetMaster.Core.Tests/SpeedTests.cs) |

### 测速测试

模拟下载的首个请求会等待第二个请求进入，直接检查并发行为。用例覆盖正常预热和首次下载延迟 150 毫秒两种情况。每个方向最多传输 1,000,000 字节，包含预热流量。预热字节不计入测量结果。测试使用模拟 HTTP 响应，不需要连接测速服务器。

在仓库根目录执行以下命令可单独运行测速用例。

```powershell
dotnet test windows/NetMaster.Core.Tests/NetMaster.Core.Tests.csproj --filter "FullyQualifiedName~SpeedTests" -v:minimal
```

## GitHub Actions 触发规则

[Windows validation](../../.github/workflows/windows.yml) 运行自动化测试、构建开发版并上传测试报告。它不会安装应用或发布商店包。

| 事件 | 何时执行 |
| --- | --- |
| 推送到 `main` | 只改 `.md` 文件、`docs/` 中的文件或 `assets/screenshots/` 下的截图时跳过。如果同一次推送还包含其他文件，则正常执行。 |
| Pull Request | 修改 `windows/`、`tools/`、`assets/branding/` 下的非 Markdown 文件，或修改工作流自身时执行。 |
| 手动运行 | 需要单独复查时，在 [Actions](https://github.com/bo-qian/NetMaster/actions/workflows/windows.yml) 选择 **Run workflow**。 |

## 现场验收清单

使用获准的测试环境和账号。在远程会话或重要传输期间避免重新认证。配置测试可能清除旧登录信息、暂停守护或短暂断网。以下各项按改动范围选取，发布前逐项确认结果或记录未覆盖的原因。

| 场景 | 操作和预期结果 |
| --- | --- |
| 首次配置 | 在应用内完成登录和验证，保存后重启。确认配置可读、账号已脱敏，联网和守护状态分别显示。 |
| 重新配置 | 分别检查取消、已在线、认证被拒和保存失败。切换账号时不得复用旧账号进行验证。保存失败后可以重试。 |
| 后台恢复 | 分别观察校园网断线、非校园网、休眠唤醒和关闭窗口后的行为。确认后台实例不重复，暂停时不会自动登录。 |
| 登录后启动 | 分别测试打包版和未打包版。切换登录启动和自动重连两个开关，重新登录 Windows 后核对行为。 |
| 配置与日志 | 在隔离环境中测试移动目录、重开、清除和失败恢复。核对日志筛选、自动滚动、复制与导出，检查是否含敏感内容。 |
| 界面与测速 | 复测浅色、深色、窄窗口和缩放。离线时应阻止测速，在线时检查取消、结果单位及守护恢复。 |
| 安装与升级 | 在可恢复的环境中核对新装、覆盖升级和卸载。检查启动项、后台和数据去留，区分早期 WinUI 数据与 Python 旧版。 |

Linux 变更请在对应发行版单独记录安装、服务启停、终端交互与卸载结果。不要把 Windows CI 的结果套用到 Linux。

## 如何记录

在 PR 中写明测试命令及通过、失败、跳过的项目。实机结果补充 Windows 版本、是否打包、重现步骤和观察结果。请勿上传原始配置、未脱敏日志或包含个人信息的截图。
