# Windows 开发指南

从仓库根目录构建 x64 开发版即可验证界面工程和后台组件能否一起编译。日常开发无需生成商店包。只想使用软件时，请直接查看[安装说明](../../windows/README.md)。

## 环境与工程

- Windows x64，安装 .NET 8 运行时、支持 .NET 8 的 SDK、Visual Studio 的 WinUI 应用程序开发工作负载及 WebView2 Runtime。网页脚本测试需要支持 `node --test` 的 Node.js。
- 用支持 `.slnx` 的 Visual Studio 打开 [NetMaster.slnx](../../windows/NetMaster/NetMaster.slnx)，选择 `Debug | x64`，将 `NetMaster` 设为启动项目。解决方案包含界面、Core、Worker 和 Core.Tests 四个工程。
- 目标框架和 Windows App SDK 依赖以 [NetMaster.csproj](../../windows/NetMaster/NetMaster.csproj) 为准。工程当前目标为 `net8.0-windows10.0.19041.0`。切换开发机时先核对 SDK 和还原结果。

## 构建未打包的开发版

在仓库根目录打开 PowerShell。首轮构建会还原依赖。下面的输出位置与 [Windows CI](../../.github/workflows/windows.yml) 一致。

```powershell
dotnet --list-sdks
dotnet --list-runtimes
node --version
$out = Join-Path (Get-Location) 'windows/NetMaster/bin/ci-preview/'
dotnet build windows/NetMaster/NetMaster.csproj -p:Platform=x64 -p:WindowsPackageType=None -p:GenerateAppxPackageOnBuild=false "-p:OutDir=$out" -v:minimal
Get-ChildItem $out -Filter 'NetMaster*.exe'
```

预期输出包括 `NetMaster.exe` 和 `NetMaster.Worker.exe`。保留整个输出目录，单独复制一个 EXE 会丢失后台或运行时依赖。完成后运行[自动化测试](testing.md)。

## 调试与隔离

运行前确认准备使用的账号、数据目录和现有守护进程。常规开发版可能与已安装版本使用相同的数据目录。手动调试可在独立 PowerShell 窗口里接着执行以下命令，为本次调试指定新的目录。

```powershell
$env:NETMASTER_HOME = Join-Path $env:TEMP ("NetMaster-preview-" + [guid]::NewGuid())
& (Join-Path $out 'NetMaster.exe')
```

这个变量只调整数据主目录。未打包程序启动时仍会检查并可能迁移当前用户的旧版启动任务。需要隔离启动项时，请使用单独的测试用户或虚拟机。仅检查界面时不要开启自启、配置真实账号或执行下线操作。退出调试时确认测试后台已停止，关闭该终端即可结束环境变量覆盖。

## 常见问题

| 现象 | 建议检查 |
| --- | --- |
| 构建时文件被占用 | 确认现有进程的来源，换一个空输出目录。保留正在使用的正式版和调试会话。 |
| 找不到后台或无法刷新状态 | 检查同目录的 Worker、Core 和运行时文件。查看项目的 `IncludeWorker` 构建步骤。 |
| 构建成功但无法打开 | 查看应用事件与 CodeIntegrity 记录，区分运行时缺失和系统拦截。保留系统保护设置。需要验证包身份时使用单独的开发测试环境。 |
| 生成安装包失败 | 先验证普通构建，再检查 Visual Studio MSBuild 和 WinUI 工作负载。开发包与正式商店上传包使用[不同流程](release.md)。 |
