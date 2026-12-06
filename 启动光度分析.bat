@echo off
rem ============================================================
rem  双击启动图形界面（不弹出控制台窗口）
rem  依次查找依赖齐全的 Python，找不到时退回打包版 exe
rem ============================================================
setlocal
cd /d "%~dp0"

set "PYW="

rem 界面依赖缺一个都跑不起来，检查时一并导入
set "IMPORTS=import PySide6.QtGui, numpy, scipy, matplotlib, openpyxl"

rem 1) 环境变量优先，方便换解释器或换机器
if defined PHOTOKIT_PYTHON call :probe "%PHOTOKIT_PYTHON%"

rem 2) 常规安装位置（不用 PATH 里的，那可能是别的软件自带的私有环境）
for %%P in (
    "D:/Non_C_Drive_Software/Anaconda/pythonw.exe"
    "%USERPROFILE%/anaconda3/pythonw.exe"
    "%USERPROFILE%/miniconda3/pythonw.exe"
    "%ProgramData%/Anaconda3/pythonw.exe"
    "%ProgramData%/miniconda3/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python314/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python313/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python312/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python311/pythonw.exe"
    "%LOCALAPPDATA%/Programs/Python/Python310/pythonw.exe"
    "%ProgramFiles%/Python314/pythonw.exe"
    "%ProgramFiles%/Python313/pythonw.exe"
    "%ProgramFiles%/Python312/pythonw.exe"
    "%ProgramFiles%/Python311/pythonw.exe"
    "%ProgramFiles%/Python310/pythonw.exe"
    "C:/Python314/pythonw.exe"
    "C:/Python313/pythonw.exe"
    "C:/Python312/pythonw.exe"
    "C:/Python311/pythonw.exe"
    "C:/Python310/pythonw.exe"
) do if not defined PYW call :probe %%P

rem 3) py 启动器登记的安装，装在哪都能定位到
for %%V in (3.14 3.13 3.12 3.11 3.10) do if not defined PYW call :probe_launcher %%V

rem 4) 最后才用 PATH 里的 pythonw
if not defined PYW (
    for %%I in (pythonw.exe) do if not defined PYW set "CAND=%%~$PATH:I"
    if defined CAND call :probe "%CAND%"
)

if defined PYW goto launch
goto missing

:probe
rem 只有能导入界面全部依赖的解释器才算可用
set "CAND=%~1"
if not exist "%CAND%" goto :eof
"%CAND%" -c "%IMPORTS%" >nul 2>&1
if errorlevel 1 goto :eof
set "PYW=%CAND%"
goto :eof

:probe_launcher
rem 让 py 启动器报出该版本解释器的实际路径
set "CAND="
for /f "usebackq delims=" %%E in (`py -%~1 -c "import sys; print(sys.executable)" 2^>nul`) do set "CAND=%%E"
if not defined CAND goto :eof
set "CAND=%CAND:python.exe=pythonw.exe%"
call :probe "%CAND%"
goto :eof

:launch
start "" "%PYW%" "%~dp0scripts/launch.py"
exit /b 0

:missing
rem 没有可用的 Python 时退回打包版，避免换机器后完全打不开
if exist "%~dp0photokit-gui.exe" (
    echo.
    echo   没有找到依赖齐全的 Python，改为启动打包版 photokit-gui.exe
    start "" "%~dp0photokit-gui.exe"
    exit /b 0
)
echo.
echo   [启动失败] 没有找到装有完整依赖的 Python。
echo.
echo   依赖：numpy  scipy  matplotlib  openpyxl  PySide6-Essentials
echo   安装后重新双击本文件即可；也可以先指定解释器再运行：
echo.
echo       set PHOTOKIT_PYTHON=D:/path/to/pythonw.exe
echo.
pause
exit /b 1
