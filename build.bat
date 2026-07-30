@echo off
REM 打包为免安装单文件 exe：dist\手机测试助手.exe
REM 用法：双击运行，或在命令行执行 build.bat

cd /d "%~dp0"

python -m pip install --quiet pyinstaller "PySide6>=6.6" "pymobiledevice3>=4.0"

python -m PyInstaller --noconfirm "手机测试助手.spec"

echo.
if exist "dist\手机测试助手.exe" (
    echo 打包成功: dist\手机测试助手.exe
    for %%F in ("dist\手机测试助手.exe") do echo 大小: %%~zF 字节
) else (
    echo 打包失败，请检查上方错误信息。
)
pause
