# -*- coding: utf-8 -*-
"""Matplotlib 图像预览控件。"""

from __future__ import annotations

import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget


class FigurePreview(QWidget):
    """在窗口中显示 Matplotlib Figure，替换时自动释放旧对象。"""

    def __init__(
        self,
        placeholder: str = "运行完成后在此预览图像",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._hint = QLabel(placeholder)
        self._hint.setObjectName("Hint")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setWordWrap(True)
        self._layout.addWidget(self._hint, 1)
        self._canvas: FigureCanvasQTAgg | None = None
        self._figure: Figure | None = None

    def set_placeholder(self, text: str) -> None:
        """更新占位提示文字。"""
        self._hint.setText(text)

    def set_figure(self, figure: Figure) -> None:
        """接管 Figure 的所有权并重绘；再次调用会释放上一张图。"""
        self.clear()
        self._figure = figure
        self._canvas = FigureCanvasQTAgg(figure)
        self._canvas.setMinimumHeight(300)
        self._canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._hint.hide()
        self._layout.addWidget(self._canvas, 1)
        self._canvas.draw_idle()

    def clear(self) -> None:
        """移除当前图并恢复占位提示。"""
        if self._canvas is not None:
            self._layout.removeWidget(self._canvas)
            self._canvas.setParent(None)
            self._canvas.deleteLater()
            self._canvas = None
        if self._figure is not None:
            # 画布删除不会自动关闭 Figure；显式释放注册在 pyplot 中的对象。
            plt.close(self._figure)
            self._figure = None
        self._hint.show()

    def closeEvent(self, event) -> None:
        self.clear()
        super().closeEvent(event)
