# 架构说明

面向接手代码的开发者，说明模块如何分层、改动该落在哪里。环境搭建与打包见[开发者文档](development.md)。

## 总览

桌面应用，Python + PySide6（Qt6）。Android 侧通过调用 `adb.exe` 子进程实现，iOS 侧通过 `pymobiledevice3` 库直连 usbmux 实现。

两个平台差异很大——一个是命令行工具，一个是异步 Python 库——所以中间抽象出 `DeviceBackend` 协议，UI 只面向协议编程，不关心底层是进程还是库调用。

代码分三层：

```
ui/       界面与交互（PySide6 控件）
   ↓ 调用
core/     设备后端、配置、数据模型
   ↑ 被使用
workers/  后台线程任务（日志捕获、文件拉取）
```

## 分层职责

| 层 | 目录 | 职责 | 不该做的事 |
|---|------|------|-----------|
| 界面 | `ui/` | 控件布局、用户交互、结果展示 | 不在主线程执行 adb 命令或网络 I/O |
| 业务 | `core/` | 设备发现与操作、配置持久化、平台抽象 | 不导入 `PySide6.QtWidgets`，不弹对话框 |
| 任务 | `workers/` | 长时间运行的后台任务 | 不直接操作控件，只通过 Qt 信号回传 |

`core/state.py` 是唯一例外：它继承 `QObject` 以便发出信号，但只依赖 `QtCore`，不涉及任何控件。

## 关键模块

### 平台抽象

**`core/device_backend.py`** 定义 `DeviceBackend` 协议，声明两个平台都要实现的方法：列目录、拉文件、查日志、列应用等。同时定义统一异常 `DeviceError`——所有后端错误都应转换成它，UI 才能用一致的方式展示。

**`core/adb_backend.py`** 与 **`core/ios_manager.py`** 是两个实现。前者包装 `core/adb_manager.py`（负责拼接和执行 adb 命令），后者直接调用 pymobiledevice3。

**`core/device_registry.py`** 聚合两个后端。`refresh_all()` 分别枚举两边的设备并合并成一个列表；`backend_for(device)` 按 `device.platform` 路由到对应后端。任一平台枚举失败都不影响另一平台，因此单独 `try/except`。

### 状态管理

**`core/state.py`** 的 `AppState` 持有配置、设备注册表、设备列表和当前选中设备，通过两个信号广播变化：

- `devices_updated`：设备列表刷新
- `current_device_changed`：切换了当前设备

各标签页在构造时连接 `current_device_changed`，收到信号后重建自己的平台相关界面（例如把「应用包名」改成「Bundle ID」）。这是跨标签页联动的唯一通道，不要在标签页之间直接互相引用。

设备身份用 `(platform, serial)` 二元组标识而不是单独的 serial，因为两个平台的 serial 可能重复。`Device.device_key` 提供 `"平台:序列号"` 形式的字符串给下拉框做数据绑定。

### 配置

**`core/config.py`** 的 `Config` 读写 `%APPDATA%\AdbWirelessTool\config.json`。`DEFAULTS` 是唯一的默认值来源，新增配置项必须先在这里登记，`load()` 只会读取 `DEFAULTS` 里存在的键。每次 `set()` 都会立即落盘，不需要显式保存。

**`core/media_shortcuts.py`** 定义「媒体快捷目录」的数据结构与规范化：每条含 `label`、`path`、`role`（`screenshot` / `recording` / 空）。`ui/media_tab.py` 用它生成快捷按钮；用途为截图/录屏的路径传给 `list_recent_media(..., roots=)` 做一键提取。标签含「(备用)」的条目只参与搜索，不显示为按钮。

**`core/app_profiles.py`** 的 `AppProfile` 描述一个被测 App 在两个平台上的标识与日志目录。`package_for_platform()` 和 `extra_log_paths_for_platform()` 让 UI 无需分支判断即可取到当前平台的值。

### 后台任务

**`workers/async_task.py`** 的 `run_async()` 是短任务的统一入口：在后台线程执行函数，通过 Qt 信号把结果或异常回调到主线程。调用方必须持有返回的 `AsyncTask` 对象（各标签页都用 `self._tasks` 列表保存），否则对象可能在信号发出前被回收。

**`workers/logcat_worker.py`**、**`workers/syslog_worker.py`**、**`workers/pull_worker.py`** 是长任务，各自定义信号类，由调用方用 `threading.Thread` 启动，通过 `stop()` 协作式取消。

**`workers/log_capture_limits.py`** 的 `LogCaptureLimits` 把「用户手动停止」「超过时长」「超过文件大小」三个停止条件收敛成一个 `should_stop()`，三种日志 Worker 共用，避免各写一套。

## 典型数据流

以「捕获 iOS App 沙盒日志」为例：

1. 用户在 `ui/live_log_panel.py` 点击「开始捕获」，`_start_capture()` 判断当前是 iOS，从 Profile 取出日志目录。
2. 创建 `HbLogsWorker`，连接它的 `line` / `status` / `finished` / `failed` 信号到面板方法，然后用后台线程启动。
3. Worker 在后台线程调用 `IosBackend.capture_app_logs()`。
4. 该方法内部用 `asyncio.run()` 跑事件循环：打开 HouseArrest 连接，轮询沙盒日志目录，读取文件新增部分，按行回调。
5. 每一行经 `line` 信号跨线程送回主线程追加到文本框，同时写入本地文件。
6. `LogCaptureLimits.should_stop()` 判定该停时退出循环，发出 `finished` 信号，面板恢复按钮状态。

线程边界在第 2 步和第 5 步：Worker 运行在后台线程，所有界面更新都通过 Qt 信号跨回主线程。

## 关键设计约束

**界面线程不能阻塞。** adb 命令、AFC 传输、沙盒轮询都是秒级甚至分钟级操作，一律走 `run_async()` 或独立 Worker 线程。

**iOS 的异步代码要收在后端内部。** pymobiledevice3 是异步库，但 `DeviceBackend` 协议是同步的。`core/ios_manager.py` 用 `_run_async()` 包装每个对外方法，事件循环不外泄。上层代码不需要感知 async。

**iOS 错误要翻译成人话。** pymobiledevice3 抛出的异常（如 `MuxException`、`NotPairedError`）对使用者没有意义，`_translate_ios_error()` 统一转成带处理建议的 `DeviceError`。

**沙盒目录可能不存在。** 不同 App 的日志目录各不相同，扫描时对每个根目录单独 `try/except` 跳过，不能让一个无效路径中断整轮扫描。

**打包时 IPython 被排除。** `pymobiledevice3.utils` 在模块顶层 `import IPython`，但只有 CLI 交互 shell 才真正需要它。`pyi_rth_ipython_stub.py` 这个 PyInstaller 运行时钩子在导入前注入一个最小桩模块，避免为此打包整个 IPython。

## 扩展指南

**新增一个功能标签页**：在 `ui/` 下建面板类，在 `ui/main_window.py` 中实例化并 `addTab`。若界面随平台变化，连接 `state.current_device_changed`。

**新增一个后端方法**：先在 `core/device_backend.py` 的协议里声明，再在 `core/adb_backend.py` 和 `core/ios_manager.py` 中分别实现。iOS 侧不支持的方法也要留空实现（如 `IosBackend.list_packages()` 直接返回空列表），保证协议完整。

**新增一个配置项**：在 `core/config.py` 的 `DEFAULTS` 中登记默认值，再在 `ui/settings_tab.py` 中加入对应控件。

**新增一种日志来源**：在 `workers/` 下建 Worker 类，复用 `LiveLogWorkerSignals` 信号定义和 `LogCaptureLimits` 停止判定，然后在 `ui/live_log_panel.py` 中加一个分支。
