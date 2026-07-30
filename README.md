# 手机测试助手

一款 Windows 桌面工具，面向 **IoT 项目 App 功能测试**，帮助测试人员从 Android / iOS 手机快速提取 **日志、截图、录屏**。

## 功能

### Android（ADB）

- **设备管理**：自动发现 USB / 无线设备，顶部下拉框切换多台设备。
- **无线连接**：`adb pair`（Android 11+）、`adb connect`、USB 一键 `tcpip` 转无线。
- **截图 / 录屏**：浏览手机目录，缩略图预览；**一键提取最新截图/录屏**；批量提取到电脑。
- **应用日志**：
  - **实时日志**：按包名/PID 过滤 logcat，实时滚动并保存。
  - **手机日志文件**：扫描 App 外部存储中的 `.log` / `.txt`，查看/删除/提取。

### iOS（pymobiledevice3，USB）

- **设备发现**：USB 连接并「信任此电脑」后自动识别。
- **截图 / 录屏**：通过 AFC 访问相册 `/DCIM`，支持一键提取最新文件。
- **应用日志**：**App 沙盒 HbLogs 实时 tail**（与 Jackery 手机日志同源），可按关键词过滤。
- **限制**：无法扫描 App 沙盒日志文件；无无线连接（首期）。

## 环境要求

- Windows 10 / 11
- Python 3.9+（源码运行）
- **Android**： [Platform-Tools (adb)](https://developer.android.com/tools/releases/platform-tools)
- **iOS**：
  - `pip install "pymobiledevice3>=4.0"`（注意 PyPI 上另有同名 1.x 旧包，务必装 4.0 以上）
  - iTunes 或 Apple Mobile Device 驱动
  - 手机 USB 连接并在弹窗中点「信任」

## 快速开始

```powershell
python -m pip install -r requirements.txt
python main.py
```

## 打包（免安装 exe）

双击或在命令行运行：

```powershell
build.bat
```

产物：`dist\手机测试助手.exe`（约 120MB，单文件，**无需安装 Python**）。

**使用方式**：把 exe 拷贝到任意目录，双击即可运行。配置与导出目录保存在 `%APPDATA%\AdbWirelessTool\`。

**仍需自备（不在 exe 内）**：
- **Android**：adb（可在「设置」里指定 `adb.exe` 路径）
- **iOS**：Apple Mobile Device 驱动（安装 iTunes 或 Apple 设备支持包），手机 USB + 信任此电脑

重新打包时修改代码后再次执行 `build.bat` 即可。

## 典型测试流程

1. USB 连接手机，顶部确认设备已就绪。
2. 在手机上操作 App，复现问题。
3. **应用日志** → 输入包名/Bundle ID → 开始捕获 → 停止后自动保存 `{包名}_{时间}.log`。
4. **截图 / 录屏** → 点击「一键提取最新截图/录屏」，文件落到默认保存目录。

## 目录结构

```
AdbWirelessTool/
├── main.py
├── core/
│   ├── adb_manager.py       # Android adb 封装
│   ├── adb_backend.py       # Android DeviceBackend 适配
│   ├── ios_manager.py       # iOS pymobiledevice3 封装
│   ├── device_backend.py    # 统一后端协议
│   ├── device_registry.py   # 双平台设备聚合
│   ├── config.py / models.py / state.py
├── workers/
│   ├── pull_worker.py
│   ├── logcat_worker.py
│   └── syslog_worker.py
└── ui/
    ├── main_window.py
    ├── device_bar.py
    ├── media_tab.py         # 截图 / 录屏
    ├── log_tab.py
    └── ...
```
