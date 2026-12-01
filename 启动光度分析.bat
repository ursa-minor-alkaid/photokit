@echo off
rem ============================================================
rem  双击启动图形界面（不弹出控制台窗口）
rem  找不到可用的 Python 时会停在这里给出提示
rem ============================================================
setlocal
cd /d "%~dp0"

set "PYW="

rem 1) 环境变量优先，方便换解释器或换机器
if defined PHOTOKIT_PYTHON call :probe "%PHOTOKIT_PYTHON%"

rem 2) 常规安装位置（不用 PATH 里的，那可能是别的软件自带的私有环境）
for %%P in (
    "D:/Non_C_Drive_Software/Anaconda/pythonw.exe"
    "%USERPROFILE%/anaconda3/pythonw.exe"
    "%USERPROFILE%/miniconda3/pythonw.exe"
    "%ProgramData%/Anaconda3/pythonw.exe"
    "%ProgramData%/miniconda3/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python313/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python312/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python311/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python310/pythonw.exe"
) do if not defined PYW call :probe %%P

rem 3) 最后才用 PATH 里的 pythonw
if not defined PYW (
    for %%I in (pythonw.exe) do if not defined PYW set "CAND=%%~$PATH:I"
    if defined CAND call :probe "%CAND%"
)

if defined PYW goto launch
goto missing

:probe
rem 只有能 import PySide6 的解释器才算数
set "CAND=%~1"
if not exist "%CAND%" goto :eof
"%CAND%" -c "import PySide6" >nul 2>&1
if errorlevel 1 goto :eof
set "PYW=%CAND%"
goto :eof

:launch
start "" "%PYW%" "%~dp0scripts/launch.py"
exit /b 0

:missing
echo.
echo   [启动失败] 没有找到装有 PySide6 的 Python。
echo.
echo   依赖：numpy  scipy  matplotlib  openpyxl  PySide6-Essentials
echo   安装后重新双击本文件即可；也可以先指定解释器再运行：
echo.
echo       set PHOTOKIT_PYTHON=D:/path/to/pythonw.exe
echo.
pause
exit /b 1
