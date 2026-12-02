# -*- mode: python ; coding: utf-8 -*-
"""photokit 图形界面的打包配置（默认单文件模式）。

构建方式（在项目根目录执行）：

    build\build.ps1

产物：项目根目录下的 photokit-gui.exe，单独一个文件即可分发。
所有中间文件（虚拟环境、工作目录、dist）都留在本文件夹内。
需要文件夹模式（启动更快）时设置环境变量 PHOTOKIT_BUILD_ONEDIR=1。
"""

import os
from pathlib import Path

BUILD_DIR = Path(SPECPATH).resolve()          # build/
PROJECT_DIR = BUILD_DIR.parent                # 项目根目录

# 排查用：设置 PHOTOKIT_BUILD_CONSOLE=1 可打出带控制台的同款程序
CONSOLE = os.environ.get("PHOTOKIT_BUILD_CONSOLE") == "1"
# 默认单文件模式；PHOTOKIT_BUILD_ONEDIR=1 改为文件夹模式
ONEDIR = os.environ.get("PHOTOKIT_BUILD_ONEDIR") == "1"
NAME = "photokit-gui-debug" if CONSOLE else "photokit-gui"

ASSETS_DIR = PROJECT_DIR / "photokit" / "gui" / "assets"

a = Analysis(
    [str(BUILD_DIR / "entry_gui.py")],
    pathex=[str(PROJECT_DIR)],
    binaries=[],
    datas=[
        # 主题与窗口图标通过 __file__ 定位，必须放到包内的同名路径下
        (str(ASSETS_DIR), "photokit/gui/assets"),
    ],
    hiddenimports=[
        "matplotlib.backends.backend_agg",
        "openpyxl",
        "scipy.io",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "IPython",
        "pytest",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

_EXE_ARGS = dict(
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=CONSOLE,
    disable_windowed_traceback=False,
    icon=str(ASSETS_DIR / "app.ico"),
    version=str(BUILD_DIR / "version_info.txt"),
)

if ONEDIR:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **_EXE_ARGS)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **_EXE_ARGS)
