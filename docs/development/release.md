# Windows 发布流程

正式版通过 Microsoft Store 分发。GitHub Release 用于标明对应源码、版本变化和商店入口。以下流程供维护者在已获发布授权时使用，常规开发只需[构建与测试](testing.md)。

## 1. 确定版本和源码

1. 在 main 核对工作区和预定提交范围。先排除无关修改，检查 [CHANGELOG](../../CHANGELOG.md) 和已有标签。
2. 在 [Build-StorePackage.ps1](../../tools/Build-StorePackage.ps1) 检查 `$storeVersion`。四段包版本的最后一段保留为 0，更新时递增前三段中的适当部分。已提交过的包全名不要用于另一份不同的二进制内容。
3. 核对 [StoreIdentity.json](../../windows/NetMaster/StoreIdentity.json) 与 Partner Center 产品身份。商店版本由脚本写入输出清单，源码里的开发包版本不能用作商店版本依据。
4. 提交待发布的源码及打包配置。记录 `git rev-parse HEAD` 的完整结果，在干净的工作树上执行后续步骤。若源码再变动，重新确认版本、测试和打包记录。

## 2. 开发验收与打包

按[验收清单](testing.md)记录自动化和实机结果。需要独立开发包时，使用 [Build-DevelopmentPackage.ps1](../../tools/Build-DevelopmentPackage.ps1)。它使用开发身份，不会自动安装或更改系统信任设置。保留私钥和测试证书在本地。

开发版通过人工验收后，从仓库根目录运行以下 PowerShell 命令。`-AfterAcceptance` 用于确认已完成验收，脚本本身无法验证人工结果。

```powershell
./tools/Build-StorePackage.ps1 -Architecture x64 -AfterAcceptance
```

脚本通过 Visual Studio MSBuild 创建独立输出目录，并检查包身份、版本、桌面设备家族、UI、Worker、Core 和启动声明。检查脚本输出的本次 `.msixupload` 路径，将文件大小、SHA-256、目标架构和源码提交一起记入发布记录。遇到多个历史构建时，以本次输出为准。

## 3. 商店提交

- 在 Partner Center 核对产品、市场、语言、截图、支持链接和[隐私说明](../privacy-policy.md)。仅使用已核查的实际界面截图。
- 上传刚核验的 `.msixupload`。检查提交中保留的包、版本和架构。未签名的 MSIX 和上传容器都不作为 GitHub 安装附件。
- 认证通过后按本次发布设置上线。核查目标市场的[公开商店页](https://apps.microsoft.com/detail/9NWH2S2M5V80)，通过商店安装或更新并检查包身份、版本、启动和后台运行。

## 4. 发布 GitHub 版本

1. 用发布记录中的提交创建 `vX.Y.Z` 标签。比较该提交与打包源码，确认指向一致。若同名标签已存在，先核对，保留历史标签。
2. 在 `docs/releases/` 添加版本说明，可参考 [v2.0.1](../releases/v2.0.1.md)。写明支持平台、商店链接、用户可见变化和升级注意事项。
3. 同步[首页](../../README.md)、[Windows 指南](../../windows/README.md)、[文档索引](../README.md)和更新记录。核实发布目标后发布 GitHub Release。
4. 从公开页面检查 Latest、标签提交、下载入口和历史附件。记录实际发布结果，保留未完成的实机测试项。
