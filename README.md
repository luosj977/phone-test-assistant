# 手机测试助手

Windows 桌面工具，面向移动 App 功能测试人员，从 Android 与 iOS 手机提取日志、截图和录屏。两个平台的设备可同时连接，在同一界面中切换。

## 下载

从 [GitHub Releases](https://github.com/luosj977/phone-test-assistant/releases) 下载最新的 `手机测试助手.exe`，免安装，双击即可运行。

## 功能

**设备连接**

- 自动发现 Android（USB / 无线）与 iOS（USB）设备，每 4 秒刷新一次。
- Android 无线连接：配对码配对（需 Android 11+）、直接连接、USB 一键切换为无线。
- iOS 配对引导向导：分四步检测依赖、USB 设备、Lockdown 配对与相册访问。
- iOS 当前仅支持 USB；无线为实验能力，需要管理员权限手动启动 tunnel。

**截图 / 录屏**

- 浏览手机目录，图片与视频自动加载缩略图，可直接预览。
- 一键提取最新截图或录屏，数量可配置，默认 10 个。
- **媒体快捷目录**：可在「设置」中按 Android / iOS 配置快捷位置按钮与一键提取的搜索路径，适配不同厂商手机。
- 批量提取选中文件或整个目录，显示总进度、单文件进度与传输速度。

**应用日志**

- 实时日志：Android 按包名与 PID 过滤 logcat，支持 V/D/I/W/E 级别；iOS 默认实时读取 App 沙盒日志，可切换为系统 syslog 并按关键词过滤。
- 自动停止：达到设定的时长或文件大小上限后停止并说明原因，默认 30 分钟 / 50 MB。
- 日志文件：扫描手机上已有的 `.log` 与 `.txt`，可查看、提取或删除。Android 扫描 App 外部存储，iOS 扫描 App 沙盒。

**测试 App Profile**

集中配置被测 App 的 Android 包名、iOS Bundle ID 与日志目录，切换设备时自动套用对应平台的值。内置的「示例 App」仅为占位，需按实际项目填写。

## 环境要求

- Windows 10 或 Windows 11
- Android：[Platform-Tools (adb)](https://developer.android.com/tools/releases/platform-tools)，手机开启 USB 调试
- iOS：**必须安装 Apple Mobile Device 驱动**（见下方），手机已「信任此电脑」；iOS 16+ 需开启开发者模式
- **ffmpeg**（可选但推荐）：用于 iOS 视频 HEVC 转码预览与视频缩略图生成，见下方 ffmpeg 安装说明
- 从源码运行：Python **3.12.10**（见 `.python-version`）、[pyenv-win](https://github.com/pyenv-win/pyenv-win)

使用 exe 时不需要安装 Python，但 **iOS 功能仍需要 Apple 驱动**。

### iOS 驱动安装（Windows）

Windows 资源管理器能看到 iPhone **不等于** 助手能识别。助手依赖 **usbmuxd**（Apple Mobile Device Service）。

以管理员 PowerShell 安装（推荐，无需完整 iTunes）：

```powershell
winget install --id Apple.AppleApplicationSupport.x64 --accept-package-agreements --accept-source-agreements
winget install --id Apple.AppleMobileDeviceSupport --accept-package-agreements --accept-source-agreements
```

安装后：

1. 确认服务运行：`Get-Service "Apple Mobile Device Service"` → `Running`
2. iPhone 解锁 → 点「信任此电脑」→ 开启「开发者模式」（iOS 16+）→ **重插 USB 线**
3. 运行自检：`powershell -ExecutionPolicy Bypass -File scripts\verify_setup.ps1`

也可从 Microsoft Store 安装 **Apple Devices**，或安装 **iTunes for Windows**。

### ffmpeg 安装（可选但推荐）

用于 iOS HEVC 视频的转码预览与视频缩略图生成。

```powershell
winget install --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
```

或从 [ffmpeg.org](https://ffmpeg.org/download.html) 下载，将 `bin` 目录添加到系统 PATH 环境变量。

安装后验证：

```powershell
ffmpeg -version
ffprobe -version
```

## 从源码运行

推荐使用 [pyenv-win](https://github.com/pyenv-win/pyenv-win) 管理 Python 版本。项目根目录已包含 `.python-version`（当前为 3.12.10）。

**首次配置：**

```powershell
pyenv install 3.12.10
pyenv local 3.12.10
python -m pip install -r requirements.txt
```

**启动：**

- 双击 `run.bat`（会检测 Python 版本与依赖，失败时停留并显示错误）
- 或在终端执行 `pyenv exec python main.py`

> 不要直接双击 `main.py`：Windows 会使用系统默认 Python（可能与项目版本不一致），导致找不到 PySide6 等依赖。

## 文档

- [环境初始化与自检](docs/setup.md) —— **新电脑从零安装**、iOS 驱动、AI Agent 自查清单
- [使用手册](docs/user-guide.md) —— 按任务组织的完整操作步骤与配置项说明
- [常见问题](docs/troubleshooting.md) —— 按报错文案查找原因与处理方式
- [架构说明](docs/architecture.md) —— 模块分层、关键设计约束与扩展方式
- [开发者文档](docs/development.md) —— 代码约定、打包与发布
- [变更日志](CHANGELOG.md) —— 各版本的功能变化

## 目录结构

```
AdbWirelessTool/
├── main.py                      程序入口
├── run.bat                      源码启动（含环境检查）
├── .python-version              pyenv 本地 Python 版本
├── version.txt                  版本号，需与 git tag 一致
├── requirements.txt
├── scripts/verify_setup.ps1     环境一键自检
├── build.bat                    打包脚本
├── 手机测试助手.spec             PyInstaller 配置
├── pyi_rth_ipython_stub.py      打包运行时钩子
├── core/                        设备后端、配置、数据模型
├── ui/                          PySide6 界面
├── workers/                     后台线程任务
└── docs/                        项目文档
```

配置保存在 `%APPDATA%\AdbWirelessTool\config.json`，Android 与 iOS 各自记忆保存目录。

