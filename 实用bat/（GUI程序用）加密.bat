@echo off
setlocal EnableExtensions DisableDelayedExpansion
for /f "tokens=2 delims=:" %%C in ('chcp') do set "old_cp=%%C"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "status=1"
set "bat_dir=%~dp0"
set "source=%~1"
if not defined source set /p "source=请输入 GUI 主程序的 .py 或 .pyw 路径（也可把文件拖进窗口）："

setlocal EnableDelayedExpansion
set "source=!source:"=!"
if not defined source goto invalid_source
if not exist "!source!" if exist "!bat_dir!!source!" set "source=!bat_dir!!source!"
for /f "eol=| delims=" %%I in ("!source!") do (
    endlocal
    set "source=%%~fI"
    set "output=%%~dpIdist"
    set "name=%%~nI"
    set "extension=%%~xI"
)
if /i not "%extension%"==".py" if /i not "%extension%"==".pyw" goto invalid_source
if not exist "%source%" goto invalid_source
if exist "%source%\" goto invalid_source

py -3.12 -V >nul 2>&1
if errorlevel 1 (
    echo 未找到可通过 py -3.12 启动的 Python 3.12。
    goto finish
)
py -3.12 -c "import pyarmor.cli.__main__, PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo 请在 Python 3.12 中安装打包工具：
    echo   py -3.12 -m pip install pyarmor pyinstaller
    goto finish
)

rem Keep PyArmor's config and spec files in a private build directory.
if not exist "%output%\" mkdir "%output%"
if not exist "%output%\" goto temp_error
set "stage=%output%\.gui-pack-%RANDOM%-%RANDOM%"
mkdir "%stage%" || goto temp_error
pushd "%stage%" || goto cleanup
set "PYINSTALLER_CONFIG_DIR=%stage%\cache"

echo 正在混淆并打包 "%source%" ...
py -3.12 -m pyarmor.cli cfg pack:pyi_options = " -w" >nul
if errorlevel 1 goto build_failed
py -3.12 -m pyarmor.cli gen --pack onefile -O bundle "%source%"
if errorlevel 1 goto build_failed
if not exist "bundle\%name%.exe" goto build_failed

if exist "%output%\%name%.exe\" goto output_error
move /y "bundle\%name%.exe" "%output%\%name%.exe" >nul
if errorlevel 1 goto output_error
echo.
echo 打包完成，EXE 位于 "%output%\%name%.exe"
set "status=0"
goto leave_stage

:build_failed
echo 打包失败，请查看上面的 PyArmor 或 PyInstaller 输出。
goto leave_stage

:output_error
echo 无法写入 "%output%\%name%.exe"，请检查目录权限或关闭正在运行的同名程序。

:leave_stage
popd

:cleanup
rmdir /s /q "%stage%"
goto finish

:temp_error
echo 无法在 "%output%" 中创建打包目录，请检查目录是否可写。
goto finish

:invalid_source
echo 路径无效，请输入实际存在的 .py 或 .pyw 文件路径。

:finish
echo.
pause
if defined old_cp chcp %old_cp% >nul
exit /b %status%
