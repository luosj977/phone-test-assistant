# 手机测试助手

一款 Windows 桌面工具，面向 **移动 App 功能测试**，帮助测试人员从 Android / iOS 手机快速提取 **日志、截图、录屏**。

## 下载（推荐）

从 [GitHub Releases](https://github.com/luosj977/phone-test-assistant/releases) 下载最新 `手机测试助手.exe`，免安装双击运行。

## 功能

### Android（ADB）

- **设备管理**：自动发现 USB / 无线设备，顶部 `[Android]` 标识与平台角标。
- **无线连接**：`adb pair`（Android 11+）、`adb connect`、USB 一键 `tcpip` 转无线。
- **截图 / 录屏**：浏览手机目录，缩略图预览；**一键提取最新截图/录屏**；批量提取到电脑。
- **应用日志**：
  - **实时日志**：按包名/PID 过滤 logcat，支持最长时长与文件大小自动停止。
  - **手机日志文件**：扫描 App 外部存储中的 `.log` / `.txt`，查看/删除/提取。

### iOS（pymobiledevice3，USB）

- **设备发现**：USB 连接并「信任此电脑」后自动识别，顶部 `[iOS]` 标识。
- **配对引导向导**：设置页或捕获失败时可打开分步配对检测。
- **截图 / 录屏**：通过 AFC 访问相册 `/DCIM`，支持一键提取最新文件。
- **应用日志**：
  - **默认 App 沙盒日志**：通过 HouseArrest 实时 tail 沙盒内日志文件。
  - **备用 syslog**：可切换为系统 syslog，按关键词过滤。
  - **App 沙盒日志 Tab**：扫描/查看/提取沙盒 `.log` 文件。
- **无线（实验）**：iOS 17+ 需管理员 tunnel，当前以 USB 为主。

### 多 App Profile

在 **设置 → 测试 App Profile** 中配置被测 App（Android 包名、iOS Bundle ID、沙盒日志目录等），在 **应用日志** 顶部下拉切换。内置「示例 App」仅为占位，请按实际项目填写。

## 环境要求

- Windows 10 / 11
- Python 3.9+（源码运行）
- **Android**： [Platform-Tools (adb)](https://developer.android.com/tools/releases/platform-tools)
- **iOS**：
  - `pip install "pymobiledevice3>=4.0"`
  - iTunes 或 Apple Mobile Device 驱动
  - 手机 USB 连接并在弹窗中点「信任」

## 快速开始

```powershell
python -m pip install -r requirements.txt
python main.py
```

## 打包（免安装 exe）

```powershell
build.bat
```

产物：`dist\手机测试助手.exe`（约 120MB，单文件）。

配置保存在 `%APPDATA%\AdbWirelessTool\`。Android/iOS 可分别记忆保存目录。

## 发布新版本

```powershell
git tag v1.1.1
git push origin v1.1.1
```

GitHub Actions 将自动打包 exe 并创建 Release。

## 典型测试流程

1. USB 连接手机，顶部确认设备已就绪（Android / iOS 可同时连接，下拉切换）。
2. 在 **设置** 中配置 **测试 App Profile**（包名/Bundle ID/日志路径），或在应用日志页选择 Profile。
3. **应用日志** → 开始捕获 → 达到时长/大小上限或手动停止。
4. **截图 / 录屏** → 一键提取最新文件。

## 目录结构

```
AdbWirelessTool/
├── main.py
├── version.txt
├── core/
│   ├── app_profiles.py      # 多 App Profile
│   ├── device_backend.py
│   ├── ios_manager.py
│   └── ...
├── workers/
│   ├── logcat_worker.py
│   └── syslog_worker.py     # 沙盒日志 Worker + IosSyslogWorker
└── ui/
    ├── ios_pairing_wizard.py
    ├── log_tab.py
    └── ...
```
