# 常见问题

按报错文案或现象查找。操作步骤见[使用手册](user-guide.md)。

## 未检测到设备

**现象**：顶部设备栏显示「未检测到设备，请检查 USB 连接或使用无线连接」。

**可能原因与处理**：

1. **数据线只能供电** —— 换一根支持数据传输的线，或换一个 USB 口。
2. **Android 未开启 USB 调试** —— 手机进入「设置 → 关于手机」，连点「版本号」7 次开启开发者选项，再进「开发者选项」打开「USB 调试」。
3. **iOS 未信任本机** —— 解锁手机，拔插数据线，在弹出的「信任此电脑」对话框点「信任」。
4. **adb 服务状态异常** —— 在 PowerShell 中重启服务后点「刷新设备」：

```powershell
adb kill-server
adb start-server
adb devices -l
```

5. **缺少 iOS 驱动** —— usbmux 连接失败（`ConnectionFailedToUsbmuxdError`）时，以管理员执行：

```powershell
winget install --id Apple.AppleApplicationSupport.x64 --accept-package-agreements --accept-source-agreements
winget install --id Apple.AppleMobileDeviceSupport --accept-package-agreements --accept-source-agreements
```

或安装 iTunes / Microsoft Store 的 Apple Devices。完整步骤见 [环境初始化](setup.md#四ios-环境关键)。

**仍未解决**：确认设备在系统「设备管理器」中可见且无黄色感叹号。

## 未授权(请在手机上确认调试授权)

**现象**：Android 设备出现在列表中，但状态显示为未授权。

**处理**：

1. 解锁手机屏幕 —— 授权弹窗只在解锁状态下显示。
2. 在「允许 USB 调试吗？」弹窗中勾选「一律允许」，点「允许」。
3. 没有弹窗时，进「开发者选项 → 撤销 USB 调试授权」后重新插线。

## adb 不可用

**现象**：「设置」中测试 adb 后显示「不可用」，或提示「未找到 adb 可执行文件」。

**可能原因与处理**：

1. **未安装 Platform-Tools** —— 从 [Android 官方页面](https://developer.android.com/tools/releases/platform-tools)下载，解压到固定目录。
2. **adb 不在 PATH 中** —— 打开「设置」，点「自动检测」；程序会依次查找 PATH、`%LOCALAPPDATA%\Android\Sdk\platform-tools`、`%ANDROID_HOME%`、`%ANDROID_SDK_ROOT%` 和 `C:\platform-tools`。
3. **自动检测失败** —— 点「浏览...」手动指定 `adb.exe` 完整路径，再点「测试 / 保存」。

验证 adb 是否可用：

```powershell
adb version
```

## adb 命令执行超时

**现象**：操作中断并提示「adb 命令执行超时，请检查设备连接状态。」

**可能原因与处理**：

1. **无线连接不稳定** —— 确认手机与电脑在同一 Wi-Fi，且手机未进入省电休眠。
2. **提取的文件过大** —— 大文件建议改用 USB 连接，无线传输速度有限。
3. **设备已断开但列表未更新** —— 点「刷新设备」，或重新执行 `adb connect`。

## 未安装 pymobiledevice3

**现象**：「设置 → iOS 配置」显示「未安装 pymobiledevice3」，并附带导入错误信息。

**处理**：

从源码运行时，安装依赖：

```powershell
python -m pip install "pymobiledevice3>=4.0"
```

安装后重启程序，再点「检测 iOS 环境」。

## 打包版缺少 iOS 依赖模块（IPython）

**现象**：使用 exe 时提示该文案，导入错误为 `No module named 'IPython'`。

**原因**：v1.1.1 及更早的 exe 打包配置排除了 pymobiledevice3 依赖的 IPython 模块。

**处理**：从 [GitHub Releases](https://github.com/luosj977/phone-test-assistant/releases) 下载 v1.1.2 或更新版本的 exe。

## iPhone 尚未配对

**现象**：iOS 操作失败并提示「iPhone 尚未配对。请解锁手机，在弹出的「信任此电脑」对话框中点信任，然后点击刷新设备。」

**处理**：

1. 解锁 iPhone 并保持亮屏。
2. 拔掉数据线重新插入 —— 手机应弹出「信任此电脑」，点「信任」并输入锁屏密码。
3. 回到程序点「刷新设备」。
4. 仍不弹窗时，在手机上执行「设置 → 通用 → 传输或还原 iPhone → 还原 → 还原位置与隐私」，然后重新插线。

## iOS 配对记录无法写入系统目录（Mux 183）

**现象**：iOS 操作失败并提示该错误。

**处理**：按提示逐条排查：

1. 解锁 iPhone 并点「信任此电脑」。
2. iOS 16 及以上开启「设置 → 隐私与安全性 → 开发者模式」，开启后需重启手机。
3. 以管理员身份运行本程序后重试 —— 配对记录写入受系统目录权限限制。

## 未找到 Bundle ID

**现象**：iOS 日志操作失败并提示「未找到 Bundle ID「xxx」。请确认 App 已安装且 Bundle ID 与 Xcode/安装包一致。」

**可能原因与处理**：

1. **Bundle ID 拼写有误** —— Bundle ID 必须与安装包完全一致，不能凭 App 名称推测。
2. **App 未安装在当前设备上** —— 确认选中的是正确的设备。
3. **App 未开放沙盒访问** —— 沙盒读取依赖 HouseArrest，未开启文件共享的 App 无法访问，这类 App 请改用「系统 syslog」日志来源。

在「设置 → 测试 App Profile」中核对并修正 Bundle ID。

## iOS 扫描不到沙盒日志

**现象**：「App 沙盒日志」页点「刷新日志列表」后显示「找到 0 个日志文件」。

**可能原因与处理**：

1. **日志目录配置错误** —— 在「设置 → 测试 App Profile」中确认「iOS 日志目录」与 App 实际写入的路径一致。这个路径由 App 自身决定，需向开发确认。
2. **App 还没产生日志** —— 在手机上打开 App 并操作一段时间，再点刷新。
3. **文件扩展名不匹配** —— 只扫描 `.log` 和 `.txt`，其他扩展名不会列出。

配置目录后仍为 0 时，改用「实时日志」页并把「iOS 日志来源」切成「系统 syslog（备用）」，确认 App 是否真的写了日志文件。

## PID 显示「未运行」

**现象**：Android「实时日志」页点「刷新 PID」后显示「未运行 (请先在手机上打开该应用)」。

**处理**：

1. 在手机上打开被测 App，保持在前台，再点「刷新 PID」。
2. 确认包名正确 —— 从「应用包名」下拉框中选择而不是手动输入。
3. 下拉框中找不到目标 App 时，取消勾选「仅第三方应用」再点「刷新应用列表」。

即使 PID 为空也可以开始捕获，只是日志不会按进程过滤。

## 无法获取设备 IP

**现象**：无线连接管理中点「获取 IP 并切换到无线模式」后提示「无法获取设备 IP，请确认手机已连接 Wi-Fi。」

**处理**：

1. 确认手机已连接 Wi-Fi（不是仅移动数据）。
2. 确认手机与电脑在同一局域网、同一网段。
3. 手动查看手机 IP（「设置 → WLAN → 当前网络详情」），填入「方式二：直接连接」的地址框，端口用 `5555`。

## 配对失败

**现象**：无线配对后提示「配对失败，请检查配对码与地址是否正确、是否已过期。」

**可能原因与处理**：

1. **配对码已过期** —— 配对码有效期很短，关闭手机上的配对窗口再重新打开，用新的配对码立即重试。
2. **地址填错** —— 配对地址的端口与连接端口不同，要用「使用配对码配对设备」弹窗中显示的那个端口，不是 5555。
3. **系统版本不支持** —— `adb pair` 需要 Android 11 及以上，更低版本请用「方式三：USB 一键切换为无线」。

## 提取的文件不完整或速度很慢

**现象**：进度条长时间停在某个文件，或提取结果显示部分失败。

**可能原因与处理**：

1. **无线连接带宽不足** —— 录屏文件通常有几十到几百 MB，建议改用 USB 连接提取。
2. **手机在提取过程中休眠** —— 在「开发者选项」中开启「充电时保持唤醒」。
3. **保存目录空间不足或无写权限** —— 换一个目录，避免选择系统盘受保护的位置。

界面会显示「成功 N，失败 M」，失败的文件可重新勾选后再提取一次。

## 配置错乱或想恢复默认

**现象**：Profile 列表异常，或想清掉所有本地设置。

**处理**：完全退出程序，删除配置文件后重新启动，程序会重建默认配置：

```powershell
Remove-Item "$env:APPDATA\AdbWirelessTool\config.json"
```

删除后所有 Profile、保存目录、日志上限都会回到默认值。

## 仍未解决

在 [GitHub Issues](https://github.com/luosj977/phone-test-assistant/issues) 提交问题时，请附上：

- 程序版本号（「设置 → 关于 / 使用说明」中显示）
- 手机型号与系统版本
- 完整的报错文案
- `adb devices -l` 的输出（Android 问题）
- 「配对引导向导」四步的检测结果（iOS 问题）
