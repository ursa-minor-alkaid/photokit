# -*- coding: utf-8 -*-
"""双击启动用的 GUI 引导入口。

和 scripts/gui.py 的区别：这个脚本不依赖控制台输出。用 pythonw 启动时
标准错误是空的，异常会静默消失，用户只看到"点了没反应"。所以这里做两件事：

1. 缺依赖或启动失败时，弹出系统对话框说明怎么修；
2. 把完整回溯追加到 logs/launcher.log，事后可以查。

带控制台运行时（python.exe）不弹框，只打印，避免命令行下多一个窗口。
"""

from __future__ import annotations

import sys
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = PROJECT_ROOT / "logs" / "launcher.log"

# PySide6 的分发包名与 import 名不同，提示安装命令时要换回包名
PACKAGE_ALIAS = {
    "PySide6": "PySide6-Essentials",
    "openpyxl": "openpyxl",
    "matplotlib": "matplotlib",
    "scipy": "scipy",
    "numpy": "numpy",
}


def _has_console() -> bool:
    return sys.stderr is not None


def _show_message(text: str) -> None:
    """优先用系统原生对话框（不需要 Qt 已经加载成功）。"""
    if _has_console():
        print(text, file=sys.stderr)
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "photokit 光纤光度法钙信号分析", 0x10)
    except Exception:  # 非 Windows 或 ctypes 不可用时只能放弃提示
        detail = traceback.format_exc()
        _write_log(f"提示对话框显示失败\n{text}\n{detail}")
        if _has_console():
            print(f"提示对话框显示失败：{text}\n{detail}", file=sys.stderr)


def _write_log(text: str) -> Path | None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with LOG_PATH.open("a", encoding="utf-8") as handle:
            handle.write(f"\n[{stamp}] {text}\n")
        return LOG_PATH
    except OSError:
        return None


def _fail(headline: str, detail: str = "") -> int:
    """记录并提示一次启动失败，返回进程退出码。"""
    log_path = _write_log(f"{headline}\n{detail}".rstrip())
    text = headline
    if log_path is not None:
        text += f"\n\n详细信息：{log_path}"
    _show_message(text)
    return 1


def _install_excepthook() -> None:
    """pythonw 下未捕获异常无人接收，改成写日志，至少留下线索。"""

    def hook(exc_type, exc_value, exc_tb) -> None:
        """记录完整回溯；日志不可写时仍保持原异常处理路径。"""
        detail = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        _write_log(f"界面运行时出现未捕获异常\n{detail}")

    sys.excepthook = hook


def main() -> int:
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))

    _install_excepthook()

    try:
        from photokit.gui.app import main as gui_main
    except SystemExit as exc:  # app.py 缺 PySide6 时用 SystemExit 带消息退出
        message = str(exc.code) if exc.code else "界面模块无法加载。"
        return _fail(message, traceback.format_exc())
    except ModuleNotFoundError as exc:
        name = exc.name or "依赖包"
        package = PACKAGE_ALIAS.get(name.split(".")[0], name)
        command = f'"{sys.executable}" -m pip install {package}'
        return _fail(
            f"缺少依赖：{name}\n\n请先执行：\n{command}",
            traceback.format_exc(),
        )
    except Exception:
        return _fail("启动失败，界面未能加载。", traceback.format_exc())

    try:
        return int(gui_main())
    except Exception:
        return _fail("程序运行时出现异常并退出。", traceback.format_exc())


if __name__ == "__main__":
    raise SystemExit(main())
