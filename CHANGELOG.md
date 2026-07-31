# 变更日志

## [1.1.3] - 2026-07-31

### 修复

- 修复 iOS「App 沙盒日志」在自定义日志目录下扫描不到文件的问题。此前若默认目录 `/Library/Caches/Logs` 不存在，整轮扫描会中断，导致 Profile 中配置的目录也扫不到。

### 变更

- Profile 配置了 iOS 日志目录时，只扫描该目录，不再附加默认目录。

## [1.1.2] - 2026-07-31

### 修复

- 修复打包版 exe 误报「未安装 pymobiledevice3」的问题。打包时排除了 pymobiledevice3 依赖的 IPython 模块，导致 iOS 功能全部不可用。
- iOS 环境检测失败时区分「打包版缺少依赖模块」与「需要 pip 安装」，不再一律提示安装 pymobiledevice3。

## [1.1.1] - 2026-07-30

### 变更

- 默认 App Profile 改为中性的「示例 App」（`com.example.app`），默认 iOS 日志目录改为 `/Library/Caches/Logs`。
- 移除界面文案中的产品与公司特定信息，改为通用说明。

> **升级提示**：旧配置不会被覆盖。已有 Profile 保留在 `%APPDATA%\AdbWirelessTool\config.json` 中，需要时可在「设置 → 测试 App Profile」中自行调整。

## [1.1.0] - 2026-07-30

### 新增

- **测试 App Profile**：在「设置」中集中配置被测 App 的 Android 包名、iOS Bundle ID 与日志目录，切换设备时自动套用对应平台的值。
- **实时日志自动停止**：可设置最长捕获时长与文件大小上限，达到后自动停止并说明原因，默认 30 分钟 / 50 MB。
- **iOS 配对引导向导**：分四步检测依赖、USB 设备、Lockdown 配对与相册访问，iOS 检测失败时可直接打开。
- **iOS syslog 备用日志源**：App 未写日志文件时，可切换为系统 syslog 并按关键词过滤。
- **GitHub Releases 自动发布**：推送 `v*` 标签后自动打包 exe 并创建 Release。

### 变更

- Android 与 iOS 可同时连接，顶部设备栏加入平台角标，两个平台各自记忆保存目录。

## [1.0.0] - 2026-07-30

### 新增

- Android 与 iOS 双平台支持：设备发现、文件浏览、媒体提取、应用日志。
- Android 无线连接：配对码配对（Android 11+）、直接连接、USB 一键切换为无线。
- 截图 / 录屏：缩略图预览、一键提取最新文件、批量提取。
- 应用日志：Android logcat 实时捕获，iOS App 沙盒日志实时读取，以及手机上已有日志文件的扫描、查看与提取。
