# 项目初始化与环境自检

本文档面向**全新 Windows 电脑**从零搭建「手机测试助手」开发与运行环境。人类可按步骤操作；AI Agent 可按「自检清单」逐项执行命令并汇报 `[OK]` / `[FAIL]`。

> 使用 Release 中的 `手机测试助手.exe` 时**不需要 Python**，但仍需 Android adb 与 iOS Apple 驱动（见下文第 4、5 节）。

---

## 一、前置条件

| 项目 | 要求 |
|------|------|
| 操作系统 | Windows 10 / 11 64 位 |
| 网络 | 可访问 PyPI、winget、Apple 下载源 |
| 权限 | 安装驱动需管理员；日常运行一般不需要 |
| 手机 | Android 开 USB 调试；iOS 需信任电脑 + 开发者模式（iOS 16+） |

---

## 二、Python 环境（仅源码运行）

### 2.1 安装 pyenv-win

参考：[pyenv-win](https://github.com/pyenv-win/pyenv-win)

安装后确认 PATH 包含：

```
%USERPROFILE%\.pyenv\pyenv-win\bin
%USERPROFILE%\.pyenv\pyenv-win\shims
```

且 **pyenv shims 应优先于** 系统其他 Python（如 `C:\Python314`）。

### 2.2 安装项目指定 Python

项目根目录 `.python-version` 指定版本（当前 **3.12.10**）：

```powershell
cd <项目根目录>
pyenv install 3.12.10
pyenv local 3.12.10
python --version
# 应输出 Python 3.12.10
```

### 2.3 安装 Python 依赖

```powershell
python -m pip install -r requirements.txt
```

直接依赖：

- `PySide6` — Qt6 界面
- `pymobiledevice3` — iOS 设备通信

> **不要用 Python 3.14+** 安装依赖：`pymobiledevice3` 的部分子依赖尚无 3.14 预编译包，会编译失败。

### 2.4 启动程序

```powershell
# 推荐：双击 run.bat（含版本与依赖检查，失败会 pause 显示错误）
run.bat

# 或终端
pyenv exec python main.py
```

**不要双击 `main.py`**：Windows 会用系统默认 Python，常导致 `ModuleNotFoundError: No module named 'PySide6'`。

---

## 三、Android 环境

1. 下载 [Platform-Tools (adb)](https://developer.android.com/tools/releases/platform-tools)，解压到固定目录。
2. 将 `adb.exe` 所在目录加入 PATH，或在程序「设置」中手动指定路径。
3. 手机：**开发者选项 → USB 调试** 开启，连接后在弹窗点「允许」。

验证：

```powershell
adb version
adb devices -l
```

---

## 四、iOS 环境（关键）

助手通过 **pymobiledevice3 → usbmuxd** 发现 iPhone。仅 Windows 资源管理器能看到手机**不够**，必须安装 Apple 驱动。

### 4.1 安装 Apple 驱动（Windows）

**推荐：winget 安装组件（无需完整 iTunes）**

以**管理员** PowerShell 执行：

```powershell
winget install --id Apple.AppleApplicationSupport.x64 --accept-package-agreements --accept-source-agreements
winget install --id Apple.AppleMobileDeviceSupport --accept-package-agreements --accept-source-agreements
```

可选替代：

- Microsoft Store 安装 **Apple Devices**
- 或安装 **iTunes for Windows**（体积较大，含完整组件）

安装后确认服务运行：

```powershell
Get-Service "Apple Mobile Device Service"
# Status 应为 Running
```

若未运行：`Restart-Service "Apple Mobile Device Service"`，或重启电脑。

### 4.2 iPhone 端设置

1. **解锁**手机并保持亮屏  
2. USB 连接电脑，在「**信任此电脑**」点信任，输入锁屏密码  
3. **iOS 16+**：**设置 → 隐私与安全性 → 开发者模式** → 开启（需重启手机）  
4. 使用**支持数据传输**的数据线；安装驱动后建议**拔插一次**数据线  

### 4.3 验证 iOS 枚举

```powershell
cd <项目根目录>
pyenv exec python -c "import asyncio; from pymobiledevice3.usbmux import list_devices; print(asyncio.run(list_devices()))"
```

| 结果 | 含义 |
|------|------|
| `ConnectionFailedToUsbmuxdError` | 未装/未启动 Apple Mobile Device Support |
| `[]`（空列表） | usbmux 正常，但手机未信任、未解锁、未开开发者模式或未插线 |
| 含设备对象 | iOS 环境就绪 |

**若自检显示 PnP `[OK]` 但 usbmux 为 0 台**：电脑端已就绪，问题在 **iPhone 未完成配对**。请按顺序操作：

1. 解锁 iPhone，保持亮屏  
2. **拔掉 USB 线，等待 5 秒，再插入**  
3. 弹出「信任此电脑」时点 **信任**，输入锁屏密码  
4. **设置 → 隐私与安全性 → 开发者模式** → 开启 → **重启 iPhone**  
5. 从开始菜单打开 **Apple Devices**（Microsoft Store），确认能看到手机  
6. 回到助手点 **刷新设备**

仍无弹窗时：iPhone 上 **设置 → 通用 → 传输或还原 iPhone → 还原 → 还原位置与隐私**，再重插线。

可运行配对辅助脚本（每 3 秒轮询 usbmux，并尝试打开 Apple Devices）：

```powershell
powershell -ExecutionPolicy Bypass -File scripts\pair_ios.ps1
```

---

## 五、一键自检脚本

项目提供 PowerShell 自检脚本，汇总上述检查项：

```powershell
cd <项目根目录>
powershell -ExecutionPolicy Bypass -File scripts\verify_setup.ps1
```

输出 `[OK]` / `[FAIL]` 及修复提示。AI Agent 在新机器上应**优先运行此脚本**，再按 `[FAIL]` 项修复。

---

## 六、AI Agent 初始化流程（自查清单）

按顺序执行，每步记录通过与否：

```
[ ] 1. 克隆仓库，cd 到项目根目录
[ ] 2. 确认存在 .python-version（当前 3.12.10）
[ ] 3. pyenv install <版本> && pyenv local <版本>
[ ] 4. python --version 与 .python-version 一致
[ ] 5. pip install -r requirements.txt 成功
[ ] 6. python -c "import PySide6, pymobiledevice3" 成功
[ ] 7. winget 安装 Apple.AppleApplicationSupport.x64 + Apple.AppleMobileDeviceSupport
[ ] 8. Get-Service "Apple Mobile Device Service" → Running
[ ] 9. （可选 Android）adb version 可用
[ ] 10. 运行 scripts\verify_setup.ps1，无关键 [FAIL]
[ ] 11. iPhone 插线、信任、开发者模式后，usbmux list 非空
[ ] 12. run.bat 或 pyenv exec python main.py 可启动 GUI
```

**常见误判：**

- PnP 有 `Apple iPhone` 但 usbmux 为空 → 驱动已装，问题在手机信任/开发者模式/数据线  
- `python main.py` 报缺 PySide6 → 用了错误 Python，改用 pyenv / run.bat  
- usbmux 连接失败 → 未装 Apple Mobile Device Support  

---

## 七、配置文件位置

运行时配置（非仓库内）：

```
%APPDATA%\AdbWirelessTool\config.json
```

删除可恢复默认，见 [常见问题](troubleshooting.md#配置错乱或想恢复默认)。

---

## 八、相关文档

- [README](../README.md) — 项目概览与快速开始  
- [开发者文档](development.md) — 代码约定与打包  
- [常见问题](troubleshooting.md) — 按报错排查  
- [使用手册](user-guide.md) — 测试人员操作步骤  
