# -*- coding: utf-8 -*-
"""Matplotlib 图像预览控件。

`FigurePreview` 只负责显示；`ZoomableFigurePreview` 在其下方追加一条横轴
缩放工具条，用于实时调节横轴显示的时间范围。缩放只改变坐标轴视窗，不
触碰任何数据或保存逻辑，导出图片始终是完整图。
"""

from __future__ import annotations

import math

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from photokit.gui.theme import METRICS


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
        # 画布的挂载点；子类可以替换成自己的容器布局。
        self._canvas_layout: QVBoxLayout = self._layout
        self._canvas: FigureCanvasQTAgg | None = None
        self._figure: Figure | None = None

    def set_placeholder(self, text: str) -> None:
        """更新占位提示文字。"""
        self._hint.setText(text)

    def refresh(self) -> None:
        """重绘当前画布；没有图像时不做任何事。"""
        if self._canvas is not None:
            self._canvas.draw_idle()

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
        self._canvas_layout.addWidget(self._canvas, 1)
        self._canvas.draw_idle()

    def clear(self) -> None:
        """移除当前图并恢复占位提示。"""
        if self._canvas is not None:
            self._canvas_layout.removeWidget(self._canvas)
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


class ZoomableFigurePreview(FigurePreview):
    """带横轴缩放工具条的预览控件。

    工具条含缩放滑块、位置滑块、重置按钮与当前视窗读数。缩放滑块采用
    对数映射：0 表示完整横轴，最大表示只保留 1/MIN_SPAN_RATIO 的长度；
    位置滑块在缩放后平移视窗。纵轴始终使用图的原始范围，不随缩放变化。

    图内含多个共享时间横轴的子图时（如第一段的上图原始信号与下图 dF/F），
    所有子图同步缩放，横轴范围始终一致。
    """

    ZOOM_STEPS = 1000
    POSITION_STEPS = 1000
    MIN_SPAN_RATIO = 1.0 / 50.0

    def __init__(
        self,
        placeholder: str = "运行完成后在此预览图像",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(placeholder, parent)

        # 画布与工具条分开放置，保证工具条始终在画布下方。
        self._body = QWidget(self)
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        self._canvas_layout = body_layout
        self._body.hide()
        self._layout.addWidget(self._body, 1)

        self._zoom_slider: QSlider | None = None
        self._pos_slider: QSlider | None = None
        self._reset_button: QPushButton | None = None
        self._span_label: QLabel | None = None
        self._toolbar = self._build_toolbar()
        self._toolbar.hide()
        self._layout.addWidget(self._toolbar)

        self._axes: list[Axes] = []
        self._x_low = 0.0
        self._x_high = 1.0
        self._total = 1.0
        self._zoom_slider.valueChanged.connect(self._on_zoom_changed)
        self._pos_slider.valueChanged.connect(self._on_position_changed)
        self._reset_button.clicked.connect(self.reset_view)

    # ------------------------------------------------------------------
    # 构造
    # ------------------------------------------------------------------
    def _build_toolbar(self) -> QWidget:
        toolbar = QWidget()
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(8, 2, 8, 4)
        row.setSpacing(6)

        zoom_label = QLabel("缩放")
        zoom_label.setObjectName("Hint")
        self._zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self._zoom_slider.setRange(0, self.ZOOM_STEPS)
        self._zoom_slider.setValue(0)
        self._zoom_slider.setFixedHeight(18)
        self._zoom_slider.setToolTip(
            "调节横轴显示的时间宽度：向右拖动放大时间分辨率"
        )

        pos_label = QLabel("位置")
        pos_label.setObjectName("Hint")
        self._pos_slider = QSlider(Qt.Orientation.Horizontal)
        self._pos_slider.setRange(0, self.POSITION_STEPS)
        self._pos_slider.setValue(0)
        self._pos_slider.setFixedHeight(18)
        self._pos_slider.setEnabled(False)
        self._pos_slider.setToolTip("在完整横轴内平移当前视窗")

        self._reset_button = QPushButton("重置")
        self._reset_button.setObjectName("TextButton")
        self._reset_button.setFixedHeight(METRICS["btn_in_head_h"])
        self._reset_button.setToolTip("恢复完整横轴")

        self._span_label = QLabel()
        self._span_label.setObjectName("Hint")
        self._span_label.setMinimumWidth(150)
        self._span_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        row.addWidget(zoom_label)
        row.addWidget(self._zoom_slider, 3)
        row.addWidget(pos_label)
        row.addWidget(self._pos_slider, 2)
        row.addWidget(self._reset_button)
        row.addWidget(self._span_label)
        return toolbar

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def set_figure(self, figure: Figure, *, zoomable: bool = True) -> None:
        """显示 Figure；zoomable 为 False 时隐藏工具条并保持原始视窗。"""
        super().set_figure(figure)
        self._body.show()

        axes = list(figure.axes)
        if not zoomable or not axes:
            self._axes = []
            self._toolbar.hide()
            return

        # 共享同一时间横轴的子图一并登记，视窗取第一个子图的原始范围。
        self._axes = axes
        low, high = axes[0].get_xlim()
        self._x_low = float(low)
        self._x_high = float(high)
        self._total = self._x_high - self._x_low
        self._toolbar.show()
        self.reset_view()

    def clear(self) -> None:
        """移除图像，同时隐藏工具条并恢复占位提示。"""
        super().clear()
        self._axes = []
        self._body.hide()
        self._toolbar.hide()

    def reset_view(self) -> None:
        """恢复完整横轴。"""
        if not self._axes:
            return
        self._zoom_slider.blockSignals(True)
        self._zoom_slider.setValue(0)
        self._zoom_slider.blockSignals(False)
        self._apply_window(self._x_low, self._total)

    def current_window(self) -> tuple[float, float] | None:
        """返回当前视窗 (左边界, 宽度)；无图时返回 None。

        改色会重建 Figure，重建前取出视窗，重建后交给 restore_window，
        缩放状态因此不会丢失。
        """
        if not self._axes:
            return None
        low, high = self._axes[0].get_xlim()
        return float(low), float(high - low)

    def restore_window(self, left: float, width: float) -> None:
        """把视窗套用到新图上，并同步缩放与位置滑块。"""
        if not self._axes or self._total <= 0:
            return
        width = min(max(width, self._total * self.MIN_SPAN_RATIO), self._total)
        left = min(
            max(left, self._x_low), max(self._x_high - width, self._x_low)
        )
        if width >= self._total:
            zoom = 0
        else:
            zoom = int(
                round(
                    self.ZOOM_STEPS
                    * math.log(width / self._total)
                    / math.log(self.MIN_SPAN_RATIO)
                )
            )
        self._zoom_slider.blockSignals(True)
        self._zoom_slider.setValue(max(0, min(zoom, self.ZOOM_STEPS)))
        self._zoom_slider.blockSignals(False)
        self._apply_window(left, width)

    # ------------------------------------------------------------------
    # 滑块映射
    # ------------------------------------------------------------------
    def _window_width(self, zoom_value: int) -> float:
        """把缩放滑块位置换算成视窗宽度：0 为全长，最大为全长/50。"""
        ratio = self.MIN_SPAN_RATIO ** (float(zoom_value) / self.ZOOM_STEPS)
        return self._total * ratio

    def _on_zoom_changed(self, value: int) -> None:
        if not self._axes:
            return
        width = self._window_width(value)
        # 以当前视窗中心为锚点缩放，越界时夹到完整范围以内。
        left_now, right_now = self._axes[0].get_xlim()
        center = 0.5 * (left_now + right_now)
        left = min(max(center - 0.5 * width, self._x_low), self._x_high - width)
        self._apply_window(left, width)

    def _on_position_changed(self, value: int) -> None:
        if not self._axes:
            return
        width = self._window_width(self._zoom_slider.value())
        span = max(self._x_high - width - self._x_low, 0.0)
        left = self._x_low + span * float(value) / self.POSITION_STEPS
        self._apply_window(left, width, sync_position=False)

    def _apply_window(
        self, left: float, width: float, *, sync_position: bool = True
    ) -> None:
        """把视窗写回所有子图，并同步位置滑块与读数。"""
        if not self._axes:
            return
        left = min(max(left, self._x_low), max(self._x_high - width, self._x_low))
        for ax in self._axes:
            ax.set_xlim(left, left + width)

        span = max(self._x_high - width - self._x_low, 0.0)
        self._pos_slider.setEnabled(span > 0.0)
        if sync_position:
            value = 0 if span <= 0.0 else (left - self._x_low) / span
            self._pos_slider.blockSignals(True)
            self._pos_slider.setValue(int(round(value * self.POSITION_STEPS)))
            self._pos_slider.blockSignals(False)

        self._span_label.setText(
            f"{left:.0f} – {left + width:.0f} s（{width:.1f} s）"
        )
        if self._canvas is not None:
            self._canvas.draw_idle()
