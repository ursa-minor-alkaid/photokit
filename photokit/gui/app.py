# -*- coding: utf-8 -*-
"""图形界面启动入口。

Matplotlib 统一使用 Agg 后端。管线在工作线程中创建 Figure 并保存，
界面用 Qt 画布显示同一个 Figure，这样可以避免在工作线程创建 Qt 控件。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Sequence

try:
    import PySide6  # noqa: F401
except ImportError as exc:
    raise SystemExit(
        "图形界面需要 PySide6，请先执行：python -m pip install PySide6-Essentials"
    ) from exc

import matplotlib

matplotlib.use("Agg", force=True)
# Agg 只负责离屏渲染与图片保存；Qt 画布在预览控件中单独绑定 Figure。

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from photokit.gui.main_window import MainWindow
from photokit.gui.theme import apply_theme
from photokit.plotting.style import apply_style


def main(argv: Sequence[str] | None = None) -> int:
    """启动应用，返回 Qt 事件循环的退出码。"""
    app = QApplication.instance()
    if app is None:
        arguments = list(sys.argv) if argv is None else [sys.argv[0], *argv]
        app = QApplication(arguments)

    # QSettings 的键由组织名与应用名组成，固定后不要再改，否则读不到上次保存的参数
    app.setOrganizationName("Photokit")
    app.setApplicationName("CalciumImaging")
    app.setApplicationDisplayName("photokit 光纤光度法钙信号分析")

    # 任务栏与窗口左上角的图标，和快捷方式用的是同一张
    icon_path = Path(__file__).with_name("assets") / "app.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    apply_theme(app)
    apply_style()

    window = MainWindow()
    window.show()
    return int(app.exec())
