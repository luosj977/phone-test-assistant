# 开发者文档

从零搭建开发环境、打包并发布。代码如何组织见[架构说明](architecture.md)。

## 环境搭建

完整步骤（含 pyenv、iOS 驱动、自检脚本）见 **[环境初始化与自检](setup.md)**。

快速开始：

```powershell
git clone https://github.com/luosj977/phone-test-assistant.git
cd phone-test-assistant
pyenv install 3.12.10
pyenv local 3.12.10
python -m pip install -r requirements.txt
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File scripts\verify_setup.ps1
run.bat
```

`requirements.txt` 声明两个直接依赖：

- `PySide6` —— Qt6 界面框架
- `pymobiledevice3` —— iOS 设备通信

调试 Android 还需要 `adb.exe`；调试 iOS 还需要 **Apple Mobile Device Support**（winget 或 iTunes）。详见 [setup.md](setup.md)。

## 代码约定

**分层不可跨越**：`core/` 不导入 `PySide6.QtWidgets`，也不弹对话框；`workers/` 不直接操作控件，只通过 Qt 信号回传结果。

**新增设备能力**先在 `core/device_backend.py` 的 `DeviceBackend` 协议中声明，再在 `core/adb_backend.py` 和 `core/ios_manager.py` 中分别实现。某平台不支持时也要留一个空实现，保证协议完整。

**异常统一成 `DeviceError`**。`AdbError` 和 pymobiledevice3 的异常都要在后端层转换，UI 只处理 `DeviceError`。iOS 侧用 `_translate_ios_error()` 把底层异常翻译成带处理建议的文案。

**后台任务必须持有引用**。`run_async()` 返回的 `AsyncTask` 要存进调用方的 `self._tasks` 列表，否则对象可能在信号发出前被垃圾回收。

**注释和文案用简体中文**，与现有代码保持一致。用户可见的报错要说明怎么处理，不能只抛原始异常文本。

**提交信息**使用 `类型: 描述` 格式，类型取 `feat` / `fix` / `chore` / `docs`，描述用中文。

## 打包

```powershell
build.bat
```

脚本会安装 PyInstaller 及运行依赖，然后按 `手机测试助手.spec` 打包。产物是单文件 `dist\手机测试助手.exe`，约 75 MB，免安装。

`手机测试助手.spec` 中有两处需要注意：

- `excludes` 排除了 `IPython`、`pytest`、`uvicorn`、`av`、`tkinter`，用于压缩体积。
- `runtime_hooks` 注册了 `pyi_rth_ipython_stub.py`。`pymobiledevice3.utils` 在模块顶层 `import IPython`，但只有 CLI 交互 shell 才需要它；这个钩子在导入前注入一个最小桩模块，让排除 IPython 后 pymobiledevice3 仍能正常导入。改动 `excludes` 时不要删掉这个钩子。

打包后建议实际运行一次 exe，进「设置 → 检测 iOS 环境」确认显示「pymobiledevice3 已安装」，验证依赖没被误排除。

## 发布

发布前检查：

1. `version.txt` 已更新为新版本号。
2. `CHANGELOG.md` 已补上本次变更。
3. 改动已提交并推送到 `main`。

然后打标签触发发布：

```powershell
git tag v1.1.3
git push origin v1.1.3
```

`.github/workflows/release.yml` 监听 `v*` 标签，在 `windows-latest` 上用 Python 3.11 安装依赖、执行 PyInstaller 打包，最后通过 `softprops/action-gh-release` 创建 Release 并上传 `dist/手机测试助手.exe`，Release 说明自动生成。

构建进度在仓库 Actions 页查看，产物在对应标签的 Release 页面。标签号需与 `version.txt` 一致。

## 调试技巧

**脱离界面验证后端**。设备操作都封装在 `core/` 里，可以直接在 Python 中调用，不必反复启动界面：

```powershell
python -c "from core.device_registry import DeviceRegistry; r = DeviceRegistry(); print([(d.platform, d.serial, d.state) for d in r.refresh_all()])"
```

**验证 iOS 沙盒日志扫描**：

```powershell
python -c "from core.device_registry import DeviceRegistry; r = DeviceRegistry(); print(r.ios.find_app_log_files('<UDID>', '<Bundle ID>', extra_paths=['/Library/Caches/Logs']))"
```

**列出设备上的 App**，用来核对 Bundle ID：

```powershell
python -m pymobiledevice3 apps list
```

**重置配置**。配置在 `%APPDATA%\AdbWirelessTool\config.json`，删掉即可回到 `core/config.py` 中 `DEFAULTS` 定义的默认值。

**pymobiledevice3 的异步代码**收在 `core/ios_manager.py` 内部，每个对外方法都用 `_run_async()` 包一层 `asyncio.run()`。在这里下断点时注意断点落在事件循环内部，调用栈与同步代码不同。
