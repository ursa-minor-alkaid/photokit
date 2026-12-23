# -*- coding: utf-8 -*-
"""在桌面（或开始菜单）创建带图标的启动快捷方式，重复运行等于刷新。

快捷方式直接指向 pythonw.exe + scripts/launch.py，所以点开不会闪控制台；
启动失败时由 launch.py 弹对话框并写 logs/launcher.log。

用法：
    python scripts/make_shortcut.py              # 桌面
    python scripts/make_shortcut.py --where both # 桌面 + 开始菜单
    python scripts/make_shortcut.py --python "D:\\...\\pythonw.exe"
"""

from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LAUNCH_SCRIPT = PROJECT_ROOT / "scripts" / "launch.py"
ICON_PATH = PROJECT_ROOT / "photokit" / "gui" / "assets" / "app.ico"
SHORTCUT_NAME = "光纤光度分析.lnk"
DESCRIPTION = "光纤光度法钙信号预处理与分段 AUC 分析"

# 优先用常规安装位置：PATH 里的 pythonw 可能是别的工具自带的私有环境，
# 跟着那个软件一起被升级或删除，快捷方式就失效了
KNOWN_INTERPRETERS = (
    r"%USERPROFILE%\anaconda3\pythonw.exe",
    r"%USERPROFILE%\miniconda3\pythonw.exe",
    r"%ProgramData%\Anaconda3\pythonw.exe",
    r"%ProgramData%\miniconda3\pythonw.exe",
    r"%LOCALAPPDATA%\Programs\Python\Python314\pythonw.exe",
    r"%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe",
    r"%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe",
    r"%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe",
    r"%LOCALAPPDATA%\Programs\Python\Python310\pythonw.exe",
    r"%ProgramFiles%\Python314\pythonw.exe",
    r"%ProgramFiles%\Python313\pythonw.exe",
    r"%ProgramFiles%\Python312\pythonw.exe",
    r"%ProgramFiles%\Python311\pythonw.exe",
    r"%ProgramFiles%\Python310\pythonw.exe",
    r"C:\Python314\pythonw.exe",
    r"C:\Python313\pythonw.exe",
    r"C:\Python312\pythonw.exe",
    r"C:\Python311\pythonw.exe",
    r"C:\Python310\pythonw.exe",
)

# 与启动光度分析.bat 一致：界面依赖缺一个都跑不起来，检查时一并导入
GUI_IMPORTS = "import PySide6.QtGui, numpy, scipy, matplotlib, openpyxl"

# 用环境变量传参，避免中文路径在命令行里被代码页折腾
POWERSHELL_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$folder = if ($env:LNK_FOLDER -eq 'Programs') {
    [Environment]::GetFolderPath('Programs')
} else {
    [Environment]::GetFolderPath('Desktop')
}
$path = Join-Path $folder $env:LNK_NAME
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($path)
$link.TargetPath = $env:LNK_TARGET
$link.Arguments = $env:LNK_ARGS
$link.WorkingDirectory = $env:LNK_CWD
$link.IconLocation = $env:LNK_ICON
$link.Description = $env:LNK_DESC
$link.WindowStyle = 1
$link.Save()
[Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($path))
"""


def _can_run_gui(interpreter: Path) -> bool:
    """确认这个解释器能导入界面所需的全部依赖。"""
    try:
        result = subprocess.run(
            [str(interpreter), "-c", GUI_IMPORTS],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def find_interpreter(explicit: str | None = None) -> Path:
    """找一个装了 PySide6 的 pythonw。"""
    candidates: list[Path] = []

    if explicit:
        candidates.append(Path(explicit))
    override = os.environ.get("PHOTOKIT_PYTHON")
    if override:
        candidates.append(Path(override))
    for pattern in KNOWN_INTERPRETERS:
        candidates.append(Path(os.path.expandvars(pattern)))
    # py 启动器登记的安装，装在哪都能定位到（与 bat 的探测顺序一致）
    for version in ("3.14", "3.13", "3.12", "3.11", "3.10"):
        try:
            result = subprocess.run(
                [
                    "py",
                    f"-{version}",
                    "-c",
                    "import sys; print(sys.executable)",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        exe = result.stdout.strip()
        if result.returncode == 0 and exe:
            pythonw = Path(exe.replace("python.exe", "pythonw.exe"))
            candidates.append(pythonw)
    on_path = shutil.which("pythonw")
    if on_path:
        candidates.append(Path(on_path))

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        # .workbuddy 之类随宿主软件安装的私有环境，不拿来做长期入口
        if ".workbuddy" in key:
            continue
        if candidate.is_file() and _can_run_gui(candidate):
            return candidate

    raise SystemExit(
        "没有找到装有 PySide6 的 pythonw.exe。\n"
        "先安装依赖，或用 --python 指定解释器：\n"
        "    python -m pip install -r requirements.txt PySide6-Essentials"
    )


def create_shortcut(interpreter: Path, folder: str) -> Path:
    """调用 PowerShell 建快捷方式，返回实际生成的文件路径。"""
    if not LAUNCH_SCRIPT.is_file():
        raise SystemExit(f"缺少启动脚本：{LAUNCH_SCRIPT}")

    env = dict(os.environ)
    env.update(
        {
            "LNK_FOLDER": folder,
            "LNK_NAME": SHORTCUT_NAME,
            "LNK_TARGET": str(interpreter),
            "LNK_ARGS": f'"{LAUNCH_SCRIPT}"',
            "LNK_CWD": str(PROJECT_ROOT),
            "LNK_ICON": f"{ICON_PATH},0" if ICON_PATH.is_file() else "",
            "LNK_DESC": DESCRIPTION,
        }
    )

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            POWERSHELL_SCRIPT,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"创建快捷方式失败：\n{result.stderr.strip()}")

    payload = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    if not payload:
        raise SystemExit("创建快捷方式失败：没有拿到目标路径。")

    path = Path(base64.b64decode(payload).decode("utf-8"))
    if not path.exists():
        raise SystemExit(f"创建快捷方式失败：{path} 不存在。")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="创建带图标的启动快捷方式")
    parser.add_argument(
        "--where",
        choices=("desktop", "startmenu", "both"),
        default="desktop",
        help="放桌面、开始菜单或两处都放（默认 desktop）",
    )
    parser.add_argument("--python", help="指定 pythonw.exe 路径")
    args = parser.parse_args(argv)

    interpreter = find_interpreter(args.python)
    folders = {
        "desktop": ["Desktop"],
        "startmenu": ["Programs"],
        "both": ["Desktop", "Programs"],
    }[args.where]

    print(f"解释器：{interpreter}")
    for folder in folders:
        path = create_shortcut(interpreter, folder)
        print(f"已创建：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
