# -*- mode: python ; coding: utf-8 -*-
"""photokit 图形界面的打包配置（默认单文件模式）。

构建方式（在项目根目录执行）：

    build\build.ps1

产物：项目根目录下的 photokit-gui.exe，单独一个文件即可分发。
所有中间文件（虚拟环境、工作目录、dist）都留在本文件夹内。
需要文件夹模式（启动更快）时设置环境变量 PHOTOKIT_BUILD_ONEDIR=1。
"""

import os
import sys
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
        "tkinter",
        "tkinter.filedialog",
        "tkinter.messagebox",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PyQt5",
        "PyQt6",
        "PySide2",
        "IPython",
        "pytest",
    ],
    noarchive=False,
    optimize=0,
)

# ---------------------------------------------------------------------------
# 只收构建环境自己的 DLL
#
# PyInstaller 依 PATH 解析依赖，机器上装了 Anaconda、Trae 之类带同名 DLL 的软件时，
# 会把它们的文件收进包。Anaconda 的 icuuc.dll（ICU 73）会顶替 Windows 自带的 ICU
# 接口层，Qt6Core 从包里加载它后找不到所需导出函数，导入 QtGui 时报“找不到指定
# 的程序”。这里只保留虚拟环境、基础解释器和系统目录里的文件；Windows 自带的
# ICU 接口层也不收，运行时直接用系统的那份。
# ---------------------------------------------------------------------------
_SYSROOT = os.environ.get("SystemRoot", r"C:\Windows")
_TRUSTED_ROOTS = tuple(
    os.path.normcase(os.path.abspath(path))
    for path in (
        sys.prefix,
        sys.base_prefix,
        os.path.join(_SYSROOT, "System32"),
        _SYSROOT,
    )
)
_OS_PROVIDED_ICU = ("icuuc.dll", "icuin.dll", "icuio.dll", "icutu.dll")


def _filter_binaries(binaries):
    """丢掉第三方环境混进来的 DLL 和交给系统加载的 ICU 接口层。"""
    kept = []
    for dest, src, kind in binaries:
        base = os.path.basename(dest).lower()
        if base in _OS_PROVIDED_ICU:
            continue
        if base.startswith("icudt") and base.endswith(".dll"):
            continue
        source = os.path.normcase(os.path.abspath(src))
        if not any(source.startswith(root + os.sep) for root in _TRUSTED_ROOTS):
            continue
        kept.append((dest, src, kind))
    return kept


# ---------------------------------------------------------------------------
# Visual C++ 运行库统一放到包根目录
#
# PySide6 6.11 把 MSVCP140 / VCRUNTIME140 放在 PySide6\ 子目录，打包时按原相对
# 路径收进单文件。运行时 DLL 搜索只覆盖解包根目录与系统目录，子目录里的运行库
# 不会被找到；目标机若装过旧版 VC 运行库，系统目录的旧 MSVCP140 会先被加载，
# Qt6Gui 需要的符号不存在，导入时报“找不到指定的程序”。把这些运行库提升到根
# 目录后，随包的新版本会优先于系统目录里的旧版本被加载。
# ---------------------------------------------------------------------------
_VC_RUNTIME_NAMES = (
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "concrt140.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)


def _hoist_vc_runtime(binaries):
    """把 VC 运行库改到包根目录，优先保留 PySide6 随包分发的新版本。"""
    hoisted = {}
    rest = []
    for dest, src, kind in binaries:
        base = os.path.basename(dest).lower()
        if base not in _VC_RUNTIME_NAMES:
            rest.append((dest, src, kind))
            continue
        # 解释器目录自带的那份通常比 PySide6 随包的旧，只作为兜底
        from_site_packages = "site-packages" in src.lower()
        if base in hoisted and not from_site_packages:
            continue
        hoisted[base] = (os.path.basename(dest), src, kind)
    return rest + [hoisted[name] for name in sorted(hoisted)]


a.binaries = _filter_binaries(a.binaries)
a.binaries = _hoist_vc_runtime(a.binaries)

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
