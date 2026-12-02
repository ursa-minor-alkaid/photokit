# -*- coding: utf-8 -*-
"""打包入口：双击 exe 直接进入图形界面。

与 scripts/launch.py 的区别：打包后没有控制台，也没有源码树可写日志，
启动失败时只能用系统对话框把原因显示出来。
"""

from __future__ import annotations

import ctypes
import multiprocessing
import sys
import traceback


def _fatal(message: str) -> None:
    """在无控制台环境下弹出系统对话框。"""
    try:
        ctypes.windll.user32.MessageBoxW(None, message, "photokit 光纤光度法钙信号分析", 0x10)
    except Exception:  # 非 Windows 或对话框不可用时只能放弃提示
        pass


def main() -> int:
    multiprocessing.freeze_support()
    try:
        from photokit.gui.app import main as gui_main
    except SystemExit as exc:
        _fatal(str(exc.code) or "界面模块无法加载。")
        return 1
    except ModuleNotFoundError as exc:
        _fatal(f"缺少依赖：{exc.name}\n\n打包不完整，请重新运行 build/build.ps1。")
        return 1
    except Exception:
        _fatal("界面加载失败：\n\n" + traceback.format_exc(limit=8))
        return 1

    try:
        return int(gui_main())
    except Exception:
        _fatal("程序运行时出现异常并退出：\n\n" + traceback.format_exc(limit=8))
        return 1


if __name__ == "__main__":
    sys.exit(main())
