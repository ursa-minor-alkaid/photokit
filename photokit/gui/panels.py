# -*- coding: utf-8 -*-
"""两段处理的界面面板。

布局骨架（两段一致，只换内容）：

    说明行（11px，无底色）
    左栏 440 ┊ 右栏（预览 / 日志，上下可拖）
    底部工具条 48（状态在左、动作在右）

左栏按「输入 → 分析参数 → 输出」三段分开，输入与输出不再混在同一个
面板里。输入可以是一次选多个文件、一个文件夹，或两者的混合；输出路径
留空时按基准目录自动命名，基准目录优先取数据所在目录，其次沿用上次运行的输出位置。

参数全部直接暴露在表单上，绘图样式不出现在界面里。实际计算交给
`TaskRunner` 在工作线程中完成，面板只负责收集参数与展示结果。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Sequence

from PySide6.QtCore import QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from photokit.config.constants import (
    AUC_FIGURE_DIR,
    EXCEL_SUFFIX,
    MAT_SUFFIX,
    PREPROCESSING_FIGURE_DIR,
)
from photokit.config.defaults import (
    DEFAULT_ANNOTATE_METRICS,
    DEFAULT_COMBINE_EVERY_N,
    DEFAULT_COUNT_PEAKS,
    DEFAULT_FIT_METHOD,
    DEFAULT_PEAK_THRESHOLD,
    DEFAULT_SAVE_PARAMS,
    DEFAULT_SEGMENT_FILL_COLORS,
    DEFAULT_SEGMENT_NAMES,
    DEFAULT_SEGMENTS,
    DEFAULT_SHOW_MEAN,
    DEFAULT_SHOW_PEAK,
    DEFAULT_SMOOTH_SPAN,
    DEFAULT_STAGE1_CURVE_COLORS,
    DEFAULT_STAGE2_CURVE_COLORS,
    DEFAULT_STAGE2_METRIC_COLORS,
    DEFAULT_TOTAL_MINUTES,
)
from photokit.gui.colors import ColorConfigPanel, ColorGroup
from photokit.gui.preview import FigurePreview, ZoomableFigurePreview
from photokit.gui.theme import METRICS
from photokit.gui.widgets import (
    ElidedLabel,
    FileRow,
    InputSelector,
    LogView,
    MatRecordingList,
    Panel,
    ResultTable,
    SegmentTable,
    field_label,
    h_separator,
    set_hint,
    set_status_text,
    text_button,
    unit_label,
)
from photokit.gui.workers import TaskRunner
from photokit.io.mat import load_session_filenames
from photokit.pipelines.stage1 import default_mat_name, run_stage1
from photokit.pipelines.stage2 import default_excel_path, run_stage2
from photokit.plotting.auc import auc_figure_stem, build_auc_figure
from photokit.plotting.preprocessing import (
    build_preprocessing_figure,
    preprocessing_figure_stem,
)
from photokit.processing.preprocessing import PreprocessedTrace
from photokit.utils.files import disambiguate_names, formats_from_choice

Task = Callable[[], dict]

_SETTINGS_ORG = "Photokit"
_SETTINGS_APP = "CalciumImaging"
_ASSETS = Path(__file__).resolve().with_name("assets")


def _mono(widget: QWidget, pixel_size: int = 11) -> None:
    """把控件文字换成等宽字体，用于数值与状态计数。"""
    font = widget.font()
    font.setFamilies(["Consolas", "Cascadia Mono", "Microsoft YaHei UI"])
    font.setPixelSize(pixel_size)
    widget.setFont(font)


class RunBar(QWidget):
    """底部工具条：状态在左，动作聚在右。

    工具条只说「正在跑的事」（运行生命周期），结果落地与文件路径交给
    状态栏，避免同一句话在两处重复。
    """

    run_clicked = Signal()
    cancel_clicked = Signal()
    open_clicked = Signal()
    open_figures_clicked = Signal()
    next_clicked = Signal()

    def __init__(
        self,
        run_label: str,
        next_label: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("RunBar")
        self.setFixedHeight(METRICS["toolbar_h"])
        self._run_label = run_label
        self._has_run = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(8)

        self.status = ElidedLabel("就绪")
        self.status.setObjectName("Status")
        self.status.setMinimumWidth(90)
        # 状态文字吸收剩余宽度，窗口变窄时省略而不是把右侧按钮挤出窗口。
        self.status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )

        self.progress = QProgressBar()
        self.progress.setFixedSize(140, 10)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setProperty("state", "idle")

        self.count = QLabel("")
        self.count.setObjectName("Unit")
        self.count.setFixedWidth(46)
        _mono(self.count)

        self.open_button = QPushButton("打开输出目录")
        self.open_button.setFixedHeight(METRICS["btn_h"])
        self.open_button.setMinimumWidth(96)
        self.open_button.setEnabled(False)

        self.figures_button = QPushButton("打开图片目录")
        self.figures_button.setFixedHeight(METRICS["btn_h"])
        self.figures_button.setMinimumWidth(96)
        self.figures_button.setEnabled(False)

        self.next_button = QPushButton(next_label)
        self.next_button.setFixedHeight(METRICS["btn_h"])
        self.next_button.setMinimumWidth(124)
        self.next_button.setVisible(False)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.setFixedSize(68, METRICS["btn_h"])
        self.cancel_button.setEnabled(False)

        self.run_button = QPushButton(run_label)
        self.run_button.setObjectName("Primary")
        self.run_button.setFixedSize(128, METRICS["btn_primary_h"])

        layout.addWidget(self.status, 1)
        layout.addWidget(self.progress)
        layout.addWidget(self.count)
        layout.addWidget(self.open_button)
        layout.addWidget(self.figures_button)
        layout.addWidget(self.next_button)
        layout.addWidget(self.cancel_button)
        layout.addWidget(self.run_button)

        self.run_button.clicked.connect(self.run_clicked)
        self.cancel_button.clicked.connect(self.cancel_clicked)
        self.open_button.clicked.connect(self.open_clicked)
        self.figures_button.clicked.connect(self.open_figures_clicked)
        self.next_button.clicked.connect(self.next_clicked)

    # ---- 状态 ----
    def set_status(self, text: str, kind: str = "status") -> None:
        """设置运行生命周期文字。"""
        set_status_text(self.status, text, kind)

    def set_progress(self, current: int, total: int) -> None:
        """更新进度与右侧计数。"""
        total = max(total, 1)
        self.progress.setRange(0, total)
        self.progress.setValue(current)
        self.count.setText(f"{current}/{total}")

    def set_running(self, running: bool) -> None:
        """运行中：主按钮禁用并改文案，取消可用。"""
        self.run_button.setEnabled(not running)
        self.cancel_button.setEnabled(running)
        if running:
            self.run_button.setText("正在运行…")
            self.progress.setRange(0, 0)
            self.count.setText("")
            self.open_button.setEnabled(False)
            self.figures_button.setEnabled(False)
            self.next_button.setVisible(False)
            self._set_state("running")
        else:
            self.run_button.setText("重新运行" if self._has_run else self._run_label)

    def finish(
        self,
        *,
        cancelled: bool,
        open_enabled: bool,
        figures_enabled: bool,
        next_visible: bool,
    ) -> None:
        """运行结束：进度到位、恢复主按钮、按需放出次级动作。"""
        self._has_run = True
        self.progress.setRange(0, 1)
        self.progress.setValue(0 if cancelled else 1)
        self._set_state("warn" if cancelled else "done")
        self.run_button.setText("重新运行")
        self.run_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.open_button.setEnabled(open_enabled)
        self.figures_button.setEnabled(figures_enabled)
        self.next_button.setVisible(next_visible and bool(self.next_button.text()))

    def fail(self) -> None:
        """失败：进度条转错误色，主按钮可重试。"""
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self._set_state("error")
        self.run_button.setText("重新运行" if self._has_run else self._run_label)
        self.run_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def _set_state(self, state: str) -> None:
        if self.progress.property("state") == state:
            return
        self.progress.setProperty("state", state)
        self.progress.style().unpolish(self.progress)
        self.progress.style().polish(self.progress)
        self.progress.update()


class PipelinePanel(QWidget):
    """两段处理面板共用的骨架。"""

    busy_changed = Signal(bool)
    completed = Signal(object)
    next_stage_requested = Signal()

    CAPTION = ""
    RUN_LABEL = "开始"
    NEXT_LABEL = ""
    PREVIEW_PLACEHOLDER = ""
    PREVIEW_CLASS: type[FigurePreview] = FigurePreview
    # 颜色配置项；子类按需覆盖。
    COLOR_GROUPS: tuple[ColorGroup, ...] = ()
    # 第二段在预览与日志之间多一块结果表，第一段没有。
    SHOW_RESULT_TABLE = False
    # QSettings 里的键前缀，两段各自独立。
    SETTINGS_PREFIX = ""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: dict | None = None
        self._externally_locked = False
        self._started_at: float | None = None
        self._preview_labels: list[str] = []
        self._output_dir: Path | None = None
        self._figure_dir: Path | None = None
        # 右栏各面板展开时记住的高度，折叠后按此恢复。
        self._expanded_heights: dict[Panel, int] = {}
        self._settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        self._runner = TaskRunner(self)
        # 连续改色或批量重置时合并成一次重绘，避免逐次重建 Figure。
        self._color_timer = QTimer(self)
        self._color_timer.setSingleShot(True)
        self._color_timer.setInterval(120)
        self._color_timer.timeout.connect(self._apply_color_change)

        self._build_layout()
        self._connect_signals()
        self._load_settings()

    # ------------------------------------------------------------------
    # 布局
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        outer = QVBoxLayout(self)
        margin = METRICS["window_margin"]
        outer.setContentsMargins(margin, margin, margin, margin)
        outer.setSpacing(8)
        outer.addWidget(self._build_splitter(), 1)

        self.run_bar = RunBar(self.RUN_LABEL, self.NEXT_LABEL)
        outer.addWidget(self.run_bar)

    def _build_splitter(self) -> QWidget:
        left = QWidget()
        left.setObjectName("LeftColumn")
        left.setMinimumWidth(400)
        left.setMaximumWidth(560)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(6)

        caption = ElidedLabel(self.CAPTION)
        caption.setObjectName("Caption")
        caption.setFixedHeight(18)
        left_layout.addWidget(caption)

        self._input_panel = Panel("输入")
        self._build_input_panel(self._input_panel)

        container = QWidget()
        container.setObjectName("LeftColumn")
        stack = QVBoxLayout(container)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(8)
        stack.addWidget(self._input_panel)
        self._form_panels: list[Panel] = [self._input_panel]
        # 中间面板由子类决定：第一段只有一个「分析参数」，
        # 第二段是「时间段」加「分析参数」。
        self._build_middle_panels(stack)

        self._output_panel = Panel("输出")
        self._build_output_panel(self._output_panel)
        stack.addWidget(self._output_panel)
        self._form_panels.append(self._output_panel)
        stack.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(container)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        left_layout.addWidget(scroll, 1)

        right = self._build_right_column()
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([METRICS["left_width"], 860])
        return splitter

    def _build_right_column(self) -> QWidget:
        self._preview_combo = QComboBox()
        self._preview_combo.setFixedHeight(METRICS["btn_in_head_h"])
        self._preview_combo.setMinimumWidth(160)
        self._preview_combo.setVisible(False)

        self._preview = self.PREVIEW_CLASS(self.PREVIEW_PLACEHOLDER)
        self._preview_panel = Panel("结果预览")
        self._preview_panel.add_header_widget(self._preview_combo)
        self._preview_panel.body_layout().setContentsMargins(8, 8, 8, 8)
        self._preview_panel.add_widget(self._preview, 1)

        self._result_table = None
        self._result_panel = None
        if self.SHOW_RESULT_TABLE:
            self._result_table = ResultTable()
            self._result_panel = Panel("结果表")
            self._result_panel.add_header_widget(self._result_table.toolbar)
            self._result_panel.body_layout().setContentsMargins(8, 6, 8, 8)
            self._result_panel.add_widget(self._result_table, 1)
            self._result_panel.setMinimumHeight(120)

        self._colors = ColorConfigPanel(self.COLOR_GROUPS)
        self._color_panel = Panel("颜色配置")
        self._color_reset = text_button("恢复默认")
        self._color_reset.setToolTip("恢复全部颜色的默认值")
        self._color_reset.clicked.connect(self._reset_colors)
        self._color_fold_button = QPushButton()
        self._color_fold_button.setObjectName("IconButton")
        self._color_fold_button.setFixedSize(32, METRICS["btn_in_head_h"])
        self._color_fold_button.setToolTip("折叠 / 展开颜色配置")
        self._color_fold_button.clicked.connect(self._toggle_color_panel)
        self._color_panel.add_header_widget(self._color_reset)
        self._color_panel.add_header_widget(self._v_separator())
        self._color_panel.add_header_widget(self._color_fold_button)
        self._color_panel.body_layout().setContentsMargins(8, 6, 8, 8)
        color_scroll = QScrollArea()
        color_scroll.setWidgetResizable(True)
        color_scroll.setFrameShape(QFrame.Shape.NoFrame)
        color_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        color_scroll.setWidget(self._colors)
        self._color_panel.add_widget(color_scroll, 1)
        self._color_panel.setMinimumHeight(0)
        self._update_fold_icon(self._color_fold_button, False)
        # 运行期间随表单一起锁定，避免改色与清空预览互相竞争。
        self._form_panels.append(self._color_panel)

        self._log = LogView()
        self._log_panel = Panel("运行日志")
        clear_button = text_button("清空")
        clear_button.setToolTip("清空日志（Ctrl+L）")
        clear_button.clicked.connect(self.clear_log)
        self._fold_button = QPushButton()
        self._fold_button.setObjectName("IconButton")
        self._fold_button.setFixedSize(32, METRICS["btn_in_head_h"])
        self._fold_button.setToolTip("折叠 / 展开日志")
        self._fold_button.clicked.connect(self._toggle_log)
        self._log_panel.add_header_widget(clear_button)
        self._log_panel.add_header_widget(self._v_separator())
        self._log_panel.add_header_widget(self._fold_button)
        self._log_panel.body_layout().setContentsMargins(8, 8, 8, 8)
        self._log_panel.add_widget(self._log, 1)
        self._update_fold_icon(self._fold_button, False)

        # 右栏顺序：预览 → 颜色配置 → 结果表（仅第二段）→ 日志。
        self._right_split = QSplitter(Qt.Orientation.Vertical)
        self._right_split.setChildrenCollapsible(False)
        panels = [self._preview_panel, self._color_panel]
        weights = [4, 4]
        self._panel_min_heights: dict[Panel, int] = {
            self._preview_panel: 260,
            self._color_panel: 0,
            self._log_panel: 96,
        }
        if self._result_panel is not None:
            panels.append(self._result_panel)
            weights.append(2)
            self._panel_min_heights[self._result_panel] = 120
        panels.append(self._log_panel)
        weights.append(1)
        for index, widget in enumerate(panels):
            self._right_split.addWidget(widget)
            self._right_split.setStretchFactor(index, weights[index])
        self._right_split.setSizes(self._proportional_sizes(weights))
        self._log_panel.setMinimumHeight(96)
        return self._right_split

    @staticmethod
    def _proportional_sizes(
        weights: Sequence[int], total: int = 860
    ) -> list[int]:
        """按权重分配右栏初始高度，避免各面板尺寸之和溢出可用高度。"""
        base = max(int(total / max(sum(weights), 1)), 1)
        return [max(base * weight, 30) for weight in weights]

    @staticmethod
    def _v_separator() -> QWidget:
        """标题条里的 1px 竖线：全站只此一处，隔开视图控制与数据销毁。"""
        holder = QWidget()
        holder.setFixedWidth(1)
        line = QFrame(holder)
        line.setGeometry(0, 5, 1, 12)
        line.setStyleSheet("background: #D4D8D1; border: none;")
        return holder

    # ------------------------------------------------------------------
    # 子类实现
    # ------------------------------------------------------------------
    def _build_input_panel(self, panel: Panel) -> None:
        raise NotImplementedError

    def _build_middle_panels(self, stack: QVBoxLayout) -> None:
        """在输入与输出之间构建面板；默认只有一个「分析参数」。"""
        self._param_panel = Panel("分析参数")
        self._build_param_panel(self._param_panel)
        stack.addWidget(self._param_panel)
        self._form_panels.append(self._param_panel)

    def _build_param_panel(self, panel: Panel) -> None:
        raise NotImplementedError

    def _build_output_panel(self, panel: Panel) -> None:
        raise NotImplementedError

    def _populate_result_table(self, result: dict) -> None:
        """子类可把结果写入结果表；默认没有结果表。"""

    def _build_task(self) -> Task | None:
        raise NotImplementedError

    def _render_preview(self, index: int, keep_view: bool = False) -> None:
        raise NotImplementedError

    def _preview_labels_for(self, result: dict) -> list[str]:
        data = result.get("data") or {}
        return [str(name) for name in data.get("analyzed_files", [])]

    # ------------------------------------------------------------------
    # 信号
    # ------------------------------------------------------------------
    def _connect_signals(self) -> None:
        self.run_bar.run_clicked.connect(self.trigger_run)
        self.run_bar.cancel_clicked.connect(self._runner.cancel)
        self.run_bar.open_clicked.connect(self._open_output_dir)
        self.run_bar.open_figures_clicked.connect(self._open_figure_dir)
        self.run_bar.next_clicked.connect(self.next_stage_requested)
        self._preview_combo.currentIndexChanged.connect(self._on_preview_changed)
        self._colors.changed.connect(self._color_timer.start)
        self._runner.log.connect(self._log.append_line)
        self._runner.progress.connect(self._on_progress)
        self._runner.finished.connect(self._on_finished)
        self._runner.failed.connect(self._on_failed)
        self._runner.busy_changed.connect(self._set_busy)

    # ------------------------------------------------------------------
    # 运行流程
    # ------------------------------------------------------------------
    def trigger_run(self) -> None:
        """执行入口；按钮与 F5 / Ctrl+Enter 共用。"""
        if self._runner.busy or self._externally_locked:
            return
        try:
            task = self._build_task()
        except ValueError as exc:
            QMessageBox.warning(self, "参数需要调整", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "参数错误", str(exc))
            return
        if task is None:
            return

        self._reset_preview()
        self._log.append_line(f"—— {self.RUN_LABEL} ——", "info")
        self._save_settings()
        self._runner.start(task)

    def _reset_preview(self) -> None:
        self._preview.clear()
        if self._result_table is not None:
            self._result_table.clear()
        self._preview_labels = []
        self._preview_combo.blockSignals(True)
        self._preview_combo.clear()
        self._preview_combo.setVisible(False)
        self._preview_combo.blockSignals(False)

    def _on_progress(self, current: int, total: int, text: str) -> None:
        self.run_bar.set_progress(current, total)
        self.run_bar.set_status(text, "status")

    def _on_finished(self, result: dict) -> None:
        """统一处理正常返回，包括用户取消后产生的部分结果。"""
        self._result = result
        cancelled = bool(result.get("cancelled"))
        elapsed = ""
        if self._started_at is not None:
            elapsed = f"，{time.monotonic() - self._started_at:.1f} s"
            self._started_at = None

        if cancelled:
            self.run_bar.set_status(f"已取消，完成的部分已保存{elapsed}", "warn")
            self._log.append_line(f"已取消{elapsed}", "warn")
        else:
            self.run_bar.set_status(f"完成{elapsed}", "ok")
            self._log.append_line(f"完成{elapsed}", "success")

        output_dir = self._output_dir_for(result)
        if output_dir is not None:
            self._output_dir = output_dir
            self.run_bar.open_button.setToolTip(str(output_dir))
            self._remember_output_dir(output_dir)

        figure_dir = result.get("figure_dir")
        figure_path = (
            Path(figure_dir)
            if figure_dir and Path(figure_dir).is_dir()
            else None
        )
        if figure_path is not None:
            self._figure_dir = figure_path
            self.run_bar.figures_button.setToolTip(str(figure_path))

        self._populate_preview(result)
        self._populate_result_table(result)
        self.run_bar.finish(
            cancelled=cancelled,
            open_enabled=output_dir is not None,
            figures_enabled=figure_path is not None,
            next_visible=bool(self.NEXT_LABEL),
        )
        self.completed.emit(result)

    def _populate_preview(self, result: dict) -> None:
        """按返回顺序填充预览项。"""
        self._preview_labels = self._preview_labels_for(result)
        self._preview_combo.blockSignals(True)
        self._preview_combo.clear()
        self._preview_combo.addItems(self._preview_labels)
        self._preview_combo.blockSignals(False)
        self._preview_combo.setVisible(bool(self._preview_labels))
        if self._preview_labels:
            self._preview_combo.setCurrentIndex(0)
            self._render_preview(0)

    def _on_failed(self, message: str) -> None:
        self._started_at = None
        self.run_bar.fail()
        self.run_bar.set_status("运行失败，详见日志", "error")
        self._log.append_line(message, "error")
        QMessageBox.critical(self, "处理失败", message)

    def _set_busy(self, busy: bool) -> None:
        """运行期间锁定表单；结束后恢复按钮并通知另一段面板。"""
        for panel in self._form_panels:
            panel.setEnabled(not busy)
        if busy:
            self._started_at = time.monotonic()
            self.run_bar.set_running(True)
            self.run_bar.set_status("正在处理…", "status")
        else:
            self.run_bar.set_running(False)
        self._apply_run_enabled()
        self.busy_changed.emit(busy)

    def _apply_run_enabled(self) -> None:
        enabled = not self._runner.busy and not self._externally_locked
        self.run_bar.run_button.setEnabled(enabled)
        if self._externally_locked and not self._runner.busy:
            self.run_bar.run_button.setToolTip("另一段正在处理，期间不能同时运行")
        else:
            self.run_bar.run_button.setToolTip("")

    def _on_preview_changed(self, index: int) -> None:
        """切换文件时按内存数据重建图像，不读取磁盘上的图片。"""
        if index >= 0 and self._result is not None:
            self._render_preview(index)

    # ------------------------------------------------------------------
    # 颜色
    # ------------------------------------------------------------------
    def _apply_color_change(self) -> None:
        """颜色变化后保存配置并重画当前预览；运行期间只保存不重画。"""
        self._save_color_settings()
        if self._runner.busy or self._result is None:
            return
        index = self._preview_combo.currentIndex()
        if index >= 0:
            self._render_preview(index, keep_view=True)

    def _reset_colors(self) -> None:
        """恢复全部默认颜色；颜色面板统一发一次变更信号后合并重绘。"""
        self._colors.reset_defaults()

    def _toggle_color_panel(self) -> None:
        collapsed = not self._color_panel.is_collapsed()
        self._toggle_right_panel(self._color_panel, collapsed)
        self._update_fold_icon(self._color_fold_button, collapsed)

    def _save_color_settings(self) -> None:
        self._settings.setValue(
            self._color_settings_key(),
            json.dumps(self._colors.payload(), ensure_ascii=False),
        )

    def _color_settings_key(self) -> str:
        return f"{self.__class__.__name__}/color_config"

    def _output_dir_for(self, result: dict) -> Path | None:
        """数据输出所在目录：Excel / MAT 优先，其次图片目录。"""
        for key in ("excel", "mat_file"):
            value = result.get(key)
            if not value:
                continue
            path = Path(value)
            if path.exists():
                return path if path.is_dir() else path.parent
        figure_dir = result.get("figure_dir")
        if figure_dir and Path(figure_dir).exists():
            return Path(figure_dir)
        return None

    def _open_output_dir(self) -> None:
        if self._output_dir is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._output_dir)))

    def _open_figure_dir(self) -> None:
        if self._figure_dir is None:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._figure_dir)))

    # ------------------------------------------------------------------
    # 输出路径
    # ------------------------------------------------------------------
    def _remember_output_dir(self, directory: Path) -> None:
        """记录本次实际使用的输出目录，下次运行时作为默认基准。"""
        if self.SETTINGS_PREFIX:
            self._settings.setValue(
                f"{self.SETTINGS_PREFIX}/last_output_dir", str(directory)
            )

    @staticmethod
    def _resolve_path(text: str, base: Path) -> Path | None:
        """把界面上的路径解析成绝对路径；空串返回 None。"""
        value = str(text).strip()
        if not value:
            return None
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = base / path
        return path

    def _ask_overwrite(
        self,
        files: Sequence[Path],
        figure_files: Sequence[Path],
    ) -> bool:
        """列出本次运行实际会写出的已存在文件，确认后才继续。

        图片按本次将生成的文件名逐个核对，不再按目录内图片数量粗算，
        避免把另一段写在同目录的图片误判成会被覆盖。
        """
        existing = [
            str(path) for path in (*files, *figure_files) if path.exists()
        ]
        if not existing:
            return True
        lines = "\n".join(f"· {item}" for item in existing)
        answer = QMessageBox.question(
            self,
            "输出已存在",
            f"以下输出将被覆盖：\n{lines}\n\n是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    # ------------------------------------------------------------------
    # 右栏折叠
    # ------------------------------------------------------------------
    def _update_fold_icon(self, button: QPushButton, collapsed: bool) -> None:
        name = "arrow_right.png" if collapsed else "arrow_down.png"
        button.setIcon(QIcon(str(_ASSETS / name)))
        button.setIconSize(QSize(5, 8) if collapsed else QSize(8, 5))

    def _toggle_right_panel(self, panel: Panel, collapsed: bool) -> None:
        """折叠或展开右栏某个面板，高度差额由预览面板吸收。"""
        sizes = self._right_split.sizes()
        index = self._right_split.indexOf(panel)
        if index < 0 or not sizes or sum(sizes) <= 0:
            return
        current = sizes[index]
        if collapsed:
            self._expanded_heights[panel] = max(current, 120)
            panel.setMinimumHeight(0)
            panel.set_collapsed(True)
            target = METRICS["panel_head_h"] + 2
        else:
            panel.set_collapsed(False)
            panel.setMinimumHeight(self._panel_min_heights.get(panel, 0))
            target = max(
                self._expanded_heights.get(panel, 160),
                self._panel_min_heights.get(panel, 0),
                120,
            )
        if current == target:
            return
        new_sizes = list(sizes)
        new_sizes[index] = target
        new_sizes[0] = max(new_sizes[0] + (current - target), 200)
        self._right_split.setSizes(new_sizes)

    def _toggle_log(self) -> None:
        collapsed = not self._log_panel.is_collapsed()
        self._toggle_right_panel(self._log_panel, collapsed)
        self._update_fold_icon(self._fold_button, collapsed)
        self._settings.setValue(self._log_key(), collapsed)

    def _log_key(self) -> str:
        return f"{self.__class__.__name__}/log_collapsed"

    # ------------------------------------------------------------------
    # 对外接口
    # ------------------------------------------------------------------
    def set_locked(self, locked: bool) -> None:
        """另一段正在处理时锁定本面板，避免两段同时调用 Matplotlib。"""
        self._externally_locked = locked
        self._apply_run_enabled()

    def pick_input(self) -> None:
        """打开本段的输入选择对话框（Ctrl+O）。"""
        raise NotImplementedError

    def clear_log(self) -> None:
        """清空日志（Ctrl+L）。"""
        self._log.clear_log()

    def refresh_view(self) -> None:
        """重绘当前预览画布，供窗口整体刷新时调用。"""
        self._preview.refresh()

    def reload_settings(self) -> None:
        """重新读取已保存的配置并刷新界面状态。

        只重读 QSettings 与界面控件；内存中的分析结果、输出目录与日志
        保持不变。任务运行期间不允许重载。
        """
        if self._runner.busy:
            raise RuntimeError("当前有任务正在运行，无法重载配置")
        # 与其他实例或手工修改过的设置文件同步后再读取。
        self._settings.sync()
        self._load_settings()
        index = self._preview_combo.currentIndex()
        if self._result is not None and index >= 0:
            self._render_preview(index, keep_view=True)
        self._log.append_line("已重新加载程序配置", "success")

    def shutdown(self) -> bool:
        """请求取消并清空预览；返回 False 时调用方应推迟关闭窗口。"""
        self._save_settings()
        self._runner.cancel()
        self._preview.clear()
        return self._runner.wait(15000)

    # ------------------------------------------------------------------
    # 设置持久化
    # ------------------------------------------------------------------
    def _load_settings(self) -> None:
        """恢复颜色配置与右栏折叠状态；子类可覆盖并调用 super()。"""
        payload: dict = {}
        raw = self._settings.value(self._color_settings_key(), "", type=str)
        if isinstance(raw, str) and raw.strip():
            try:
                parsed = json.loads(raw)
            except (TypeError, ValueError):
                parsed = {}
            if isinstance(parsed, dict):
                payload = parsed
        self._colors.apply_payload(payload)

        self._apply_collapsed(
            self._log_panel,
            self._fold_button,
            self._settings.value(self._log_key(), True, type=bool),
        )
        # 颜色配置每次启动固定收起，两段行为一致，不恢复上次的展开状态。
        self._apply_collapsed(
            self._color_panel,
            self._color_fold_button,
            True,
        )

    def _apply_collapsed(
        self, panel: Panel, button: QPushButton, collapsed: bool
    ) -> None:
        """按给定状态折叠或展开右栏面板。"""
        if collapsed:
            if panel.is_collapsed():
                self._update_fold_icon(button, True)
            else:
                self._collapse_at_startup(panel, button)
        elif panel.is_collapsed():
            self._toggle_right_panel(panel, False)
            self._update_fold_icon(button, False)

    def _collapse_at_startup(
        self, panel: Panel, button: QPushButton
    ) -> None:
        """构造阶段折叠面板；尺寸交由分割器在首次布局时分配。"""
        sizes = self._right_split.sizes()
        index = self._right_split.indexOf(panel)
        if index >= 0 and sizes:
            self._expanded_heights[panel] = max(sizes[index], 120)
        panel.setMinimumHeight(0)
        panel.set_collapsed(True)
        self._update_fold_icon(button, True)

    def _save_settings(self) -> None:
        """保存颜色配置；子类可覆盖并调用 super()。"""
        self._save_color_settings()


def _form_column() -> QGridLayout:
    """单列参数网格：84 标签 / 弹性控件 / 20 单位。

    参数面板按单列排布，窄窗口下不会出现右侧控件被裁掉的情况。
    """
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(6)
    grid.setColumnMinimumWidth(0, METRICS["label_w"])
    grid.setColumnStretch(1, 1)
    grid.setColumnMinimumWidth(2, METRICS["unit_w"])
    return grid


class Stage1Panel(PipelinePanel):
    """第一段：PPD 批量预处理。"""

    CAPTION = "PPD 文件或文件夹 → 参数 → 批处理，输出逐文件 dF/F 图与一个 MAT"
    RUN_LABEL = "开始预处理"
    NEXT_LABEL = "下一步：分段 AUC →"
    PREVIEW_PLACEHOLDER = "尚未生成结果。运行后在此预览逐文件 dF/F 图。"
    PREVIEW_CLASS = ZoomableFigurePreview
    SETTINGS_PREFIX = "stage1"
    COLOR_GROUPS = (
        ColorGroup(
            key="curves",
            title="曲线颜色",
            labels=(
                "GCaMP (470)",
                "Isosbestic (415)",
                "Fitted Isos",
                "dF/F",
                "零线",
            ),
            keys=("gcamp", "isosbestic", "fitted_isos", "dff", "zero_line"),
            defaults=tuple(
                DEFAULT_STAGE1_CURVE_COLORS[key]
                for key in ("gcamp", "isosbestic", "fitted_isos", "dff", "zero_line")
            ),
        ),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        self._run_total_minutes = DEFAULT_TOTAL_MINUTES
        super().__init__(parent)

    def _build_input_panel(self, panel: Panel) -> None:
        self._input_selector = InputSelector(
            title="选择要处理的 PPD 文件",
            placeholder="添加文件或文件夹，也可直接拖入",
        )
        self._input_selector.changed.connect(self._on_input_changed)
        panel.add_widget(self._input_selector)

    def _build_param_panel(self, panel: Panel) -> None:
        reset_button = text_button("恢复默认")
        reset_button.setToolTip("恢复全部参数的默认值")
        reset_button.clicked.connect(self._reset_params)
        panel.add_header_widget(reset_button)

        self._total_spin = QDoubleSpinBox()
        self._total_spin.setRange(0.1, 600.0)
        self._total_spin.setDecimals(1)
        self._total_spin.setSingleStep(1.0)
        self._total_spin.setFixedHeight(METRICS["ctrl_h"])
        self._total_spin.setValue(DEFAULT_TOTAL_MINUTES)
        self._total_spin.setToolTip("只分析录制开头的这么多分钟，超出部分丢弃")
        self._total_spin.valueChanged.connect(
            lambda _value: self._update_output_placeholders()
        )

        self._combine_spin = QSpinBox()
        self._combine_spin.setRange(1, 100)
        self._combine_spin.setFixedHeight(METRICS["ctrl_h"])
        self._combine_spin.setValue(DEFAULT_COMBINE_EVERY_N)
        self._combine_spin.setToolTip(
            "每 N 个采样点取均值。降采样后采样率必须大于 20 Hz"
        )

        self._smooth_spin = QSpinBox()
        self._smooth_spin.setRange(0, 10000)
        self._smooth_spin.setFixedHeight(METRICS["ctrl_h"])
        self._smooth_spin.setValue(DEFAULT_SMOOTH_SPAN)
        self._smooth_spin.setToolTip(
            "dF/F 滑动平均点数，偶数自动减 1；0 表示不平滑"
        )

        self._fit_combo = QComboBox()
        self._fit_combo.setFixedHeight(METRICS["ctrl_h"])
        self._fit_combo.addItem("ols", "ols")
        self._fit_combo.addItem("irls", "irls")
        self._fit_combo.setToolTip(
            "ols：普通最小二乘\nirls：稳健回归，抑制神经事件离群点"
        )

        grid = _form_column()
        grid.addWidget(field_label("分析时长"), 0, 0)
        grid.addWidget(self._total_spin, 0, 1)
        grid.addWidget(unit_label("min"), 0, 2)

        grid.addWidget(field_label("降采样因子"), 1, 0)
        grid.addWidget(self._combine_spin, 1, 1, 1, 2)

        grid.addWidget(field_label("平滑点数"), 2, 0)
        grid.addWidget(self._smooth_spin, 2, 1, 1, 2)

        grid.addWidget(field_label("对照拟合"), 3, 0)
        grid.addWidget(self._fit_combo, 3, 1, 1, 2)
        panel.add_layout(grid)
        panel.add_widget(h_separator())

        self._save_params_check = QCheckBox("写入 MAT 的 Params 字段")
        self._save_params_check.setChecked(DEFAULT_SAVE_PARAMS)
        self._save_params_check.setToolTip("仅作复现记录，后续分析不依赖它")
        panel.add_widget(self._save_params_check)

    def _build_output_panel(self, panel: Panel) -> None:
        self._mat_row = FileRow(
            mode="dir",
            placeholder="留空则保存到输出基准目录",
            title="选择 MAT 输出目录",
        )
        self._mat_row.changed.connect(
            lambda _text: self._update_output_placeholders()
        )
        panel.add_widget(field_label("MAT 输出目录（可选）", fixed=False))
        panel.add_widget(self._mat_row)
        self._mat_hint = ElidedLabel()
        set_hint(self._mat_hint, "留空 → 自动命名", "hint")
        panel.add_widget(self._mat_hint)
        panel.add_widget(h_separator())

        self._figure_row = FileRow(
            mode="dir",
            placeholder="留空则放在输出目录下的 Figures_Preprocessing",
            title="选择图片输出目录",
        )
        self._figure_row.changed.connect(
            lambda _text: self._update_output_placeholders()
        )
        panel.add_widget(field_label("图片目录（可选）", fixed=False))
        panel.add_widget(self._figure_row)
        self._figure_hint = ElidedLabel()
        set_hint(
            self._figure_hint,
            f"留空 → 输出目录下的 {PREPROCESSING_FIGURE_DIR}",
            "hint",
        )
        panel.add_widget(self._figure_hint)
        panel.add_widget(h_separator())

        self._format_combo = QComboBox()
        self._format_combo.setFixedHeight(METRICS["ctrl_h"])
        for text in ("png", "eps", "both"):
            self._format_combo.addItem(text, text)
        self._format_combo.setToolTip(
            "png 位图，便于查看与幻灯片；eps 矢量图，适合投稿；both 同时输出"
        )
        self._format_combo.setItemData(
            2, "同时输出 png 与 eps", Qt.ItemDataRole.ToolTipRole
        )

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(field_label("图片格式"))
        row.addWidget(self._format_combo, 1)
        panel.add_layout(row)

    # ---- 交互 ----
    def _on_input_changed(self) -> None:
        self._update_output_placeholders()

    def _output_base_dir(self) -> Path | None:
        """输出基准目录：数据目录优先，其次上次输出目录。"""
        files = self._input_selector.files()
        if files and files[0].parent.is_dir():
            return files[0].parent
        remembered = self._settings.value(
            f"{self.SETTINGS_PREFIX}/last_output_dir", "", type=str
        )
        if remembered and Path(remembered).is_dir():
            return Path(remembered)
        return None

    def _update_output_placeholders(self) -> None:
        base = self._output_base_dir()
        name = default_mat_name(self._total_spin.value())
        data_text = self._mat_row.text().strip()
        explicit: Path | None = None
        if data_text:
            explicit = Path(data_text).expanduser()
            if base is not None and not explicit.is_absolute():
                explicit = base / explicit

        # 显式填了 MAT 目录时，图片默认放在该目录下；否则跟随基准目录。
        image_base = explicit if explicit is not None else base
        suggestion = (
            str(explicit / name)
            if explicit is not None
            else (str(base / name) if base else name)
        )
        self._mat_row.setPlaceholderText(f"留空 → {suggestion}")
        set_hint(self._mat_hint, f"留空 → {suggestion}", "hint")

        figure_default = (
            image_base / PREPROCESSING_FIGURE_DIR
            if image_base is not None
            else Path(PREPROCESSING_FIGURE_DIR)
        )
        self._figure_row.setPlaceholderText(f"留空 → {figure_default}")
        set_hint(self._figure_hint, f"留空 → {figure_default}", "hint")

    def _reset_params(self) -> None:
        self._total_spin.setValue(DEFAULT_TOTAL_MINUTES)
        self._combine_spin.setValue(DEFAULT_COMBINE_EVERY_N)
        self._smooth_spin.setValue(DEFAULT_SMOOTH_SPAN)
        self._fit_combo.setCurrentIndex(
            max(self._fit_combo.findData(DEFAULT_FIT_METHOD), 0)
        )
        self._format_combo.setCurrentIndex(0)
        self._save_params_check.setChecked(DEFAULT_SAVE_PARAMS)
        self._update_output_placeholders()

    # ---- 运行 ----
    def pick_input(self) -> None:
        self._input_selector.browse_files()

    def _build_task(self) -> Task | None:
        files = self._input_selector.files()
        if not files:
            raise ValueError("请先添加要处理的 .ppd 文件")

        total_minutes = float(self._total_spin.value())
        combine_every_n = int(self._combine_spin.value())
        smooth_span = int(self._smooth_spin.value())
        fit_method = str(self._fit_combo.currentData())
        formats = formats_from_choice(str(self._format_combo.currentData()))
        save_params = self._save_params_check.isChecked()

        base = self._output_base_dir() or files[0].parent
        # MAT 文件名固定按分析时长生成，界面只决定落在哪个目录。
        mat_dir = self._resolve_path(self._mat_row.text(), base) or base
        output_mat = mat_dir / default_mat_name(total_minutes)
        # 显式填写的 MAT 目录优先决定输出基准，图片默认落在它下面。
        base = mat_dir

        figure_path = self._resolve_path(self._figure_row.text(), base)
        if figure_path is None:
            figure_path = base / PREPROCESSING_FIGURE_DIR

        figure_files = [
            figure_path / f"{preprocessing_figure_stem(name)}.{fmt}"
            for name in disambiguate_names(files)
            for fmt in formats
        ]
        if not self._ask_overwrite([output_mat], figure_files):
            return None

        self._run_total_minutes = total_minutes
        curve_colors = dict(self._colors.values())

        def task() -> dict:
            # 启动前把控件值保存在闭包中，避免后台运行期间读取界面状态。
            return run_stage1(
                input_files=[str(item) for item in files],
                total_minutes=total_minutes,
                combine_every_n=combine_every_n,
                smooth_span=smooth_span,
                fit_method=fit_method,
                figure_formats=formats,
                output_mat=output_mat,
                figure_dir=figure_path,
                save_params=save_params,
                curve_colors=curve_colors,
                reporter=self._runner.reporter,
                cancel_event=self._runner.cancel_event,
            )

        return task

    def _render_preview(self, index: int, keep_view: bool = False) -> None:
        if self._result is None:
            return
        data = self._result.get("data") or {}
        filenames = data.get("analyzed_files") or []
        if index >= len(filenames):
            return
        trace = PreprocessedTrace(
            time_seconds=data["time_axis"][index],
            gcamp=data["gcamp"][index],
            isosbestic=data["isosbestic"][index],
            fitted_isos=data["fitted_isos"][index],
            dff=data["dff"][index],
        )
        window = self._preview.current_window() if keep_view else None
        figure = build_preprocessing_figure(
            filenames[index],
            trace,
            self._run_total_minutes,
            curve_colors=self._colors.values(),
        )
        self._preview.set_figure(figure, zoomable=True)
        if window is not None:
            self._preview.restore_window(*window)

    # ---- 设置 ----
    def _load_settings(self) -> None:
        settings = self._settings
        sources: list[str] = []
        if settings.contains("stage1/input_files"):
            raw = settings.value("stage1/input_files", "")
            if isinstance(raw, str) and raw.strip():
                try:
                    payload = json.loads(raw)
                except (TypeError, ValueError):
                    payload = []
                if isinstance(payload, list):
                    sources = [str(item) for item in payload]
        else:
            # 旧版本只记了一个目录，升级后仍能带出上次的数据。
            legacy = str(settings.value("stage1/input_dir", "") or "").strip()
            if legacy:
                sources = [legacy]
        self._input_selector.set_sources(sources)

        mat_dir = str(settings.value("stage1/output_mat_dir", "") or "").strip()
        if not mat_dir:
            # 旧版本记录的是完整 MAT 文件路径，迁移时取所在目录。
            legacy = str(settings.value("stage1/output_mat", "") or "").strip()
            if legacy:
                legacy_path = Path(legacy)
                mat_dir = (
                    str(legacy_path.parent)
                    if legacy_path.suffix.lower() == MAT_SUFFIX
                    else legacy
                )
        self._mat_row.setText(mat_dir)
        self._figure_row.setText(
            str(settings.value("stage1/figure_dir", "") or "")
        )
        self._total_spin.setValue(
            settings.value("stage1/total_minutes", DEFAULT_TOTAL_MINUTES, type=float)
        )
        self._combine_spin.setValue(
            int(
                settings.value(
                    "stage1/combine_every_n", DEFAULT_COMBINE_EVERY_N, type=int
                )
            )
        )
        self._smooth_spin.setValue(
            int(settings.value("stage1/smooth_span", DEFAULT_SMOOTH_SPAN, type=int))
        )
        fit_index = self._fit_combo.findData(
            str(settings.value("stage1/fit_method", DEFAULT_FIT_METHOD))
        )
        if fit_index >= 0:
            self._fit_combo.setCurrentIndex(fit_index)
        format_index = self._format_combo.findData(
            str(settings.value("stage1/figure_format", "png"))
        )
        if format_index >= 0:
            self._format_combo.setCurrentIndex(format_index)
        self._save_params_check.setChecked(
            settings.value("stage1/save_params", DEFAULT_SAVE_PARAMS, type=bool)
        )
        self._update_output_placeholders()
        super()._load_settings()

    def _save_settings(self) -> None:
        settings = self._settings
        settings.setValue(
            "stage1/input_files",
            json.dumps(
                [str(item) for item in self._input_selector.files()],
                ensure_ascii=False,
            ),
        )
        settings.setValue("stage1/output_mat_dir", self._mat_row.text())
        settings.setValue("stage1/figure_dir", self._figure_row.text())
        settings.setValue("stage1/total_minutes", self._total_spin.value())
        settings.setValue("stage1/combine_every_n", self._combine_spin.value())
        settings.setValue("stage1/smooth_span", self._smooth_spin.value())
        settings.setValue("stage1/fit_method", self._fit_combo.currentData())
        settings.setValue("stage1/figure_format", self._format_combo.currentData())
        settings.setValue("stage1/save_params", self._save_params_check.isChecked())
        super()._save_settings()


class Stage2Panel(PipelinePanel):
    """第二段：分段 AUC、均值、峰值与峰数量分析。"""

    CAPTION = "MAT → 时间段 → AUC / 均值 / 峰值与 Excel"
    RUN_LABEL = "开始分析"
    PREVIEW_PLACEHOLDER = "尚未生成结果。运行后在此预览分段 AUC 图。"
    PREVIEW_CLASS = ZoomableFigurePreview
    SHOW_RESULT_TABLE = True
    SETTINGS_PREFIX = "stage2"
    COLOR_GROUPS = (
        ColorGroup(
            key="curves",
            title="曲线颜色",
            labels=("dF/F 曲线", "零线", "段间分界线"),
            keys=("full_line", "zero_line", "separator"),
            defaults=tuple(
                DEFAULT_STAGE2_CURVE_COLORS[key]
                for key in ("full_line", "zero_line", "separator")
            ),
        ),
        ColorGroup(
            key="metrics",
            title="AUC 指标颜色",
            labels=("AUC 标注", "均值标注", "峰值标注", "峰数量标注"),
            keys=("auc_text", "mean_text", "peak_text", "count_text"),
            defaults=tuple(
                DEFAULT_STAGE2_METRIC_COLORS[key]
                for key in ("auc_text", "mean_text", "peak_text", "count_text")
            ),
        ),
        ColorGroup(
            key="fill_colors",
            title="AUC 面积填充（按段）",
            defaults=DEFAULT_SEGMENT_FILL_COLORS,
            dynamic=True,
        ),
    )

    def _build_input_panel(self, panel: Panel) -> None:
        self._mat_meta = panel.add_meta("未选择 MAT")

        self._mat_records = MatRecordingList()

        self._mat_row = FileRow(
            mode="open",
            placeholder="选择第一段生成的 .mat（可直接拖入）",
            title="选择第一段生成的 MAT 文件",
            name_filter="MAT 文件 (*.mat);;所有文件 (*)",
        )
        self._mat_row.changed.connect(self._on_mat_changed)
        panel.add_widget(field_label("MAT 文件", fixed=False))
        panel.add_widget(self._mat_row)
        panel.add_widget(self._mat_records)

    def _build_middle_panels(self, stack: QVBoxLayout) -> None:
        """第二段在输入与输出之间放时间段表格与独立的分析参数面板。"""
        self._segment_panel = Panel("时间段")
        self._build_param_panel(self._segment_panel)
        stack.addWidget(self._segment_panel)

        self._analysis_panel = Panel("分析参数")
        self._build_analysis_panel(self._analysis_panel)
        stack.addWidget(self._analysis_panel)

        self._param_panel = self._segment_panel
        self._form_panels.extend([self._segment_panel, self._analysis_panel])

    def _build_param_panel(self, panel: Panel) -> None:
        self._segment_table = SegmentTable()
        self._segment_table.changed.connect(self._on_segments_changed)
        panel.add_header_widget(self._segment_table.toolbar)
        panel.add_widget(self._segment_table, 1)

    def _build_analysis_panel(self, panel: Panel) -> None:
        self._show_mean_check = QCheckBox("是否显示平均值")
        self._show_mean_check.setChecked(DEFAULT_SHOW_MEAN)
        self._show_mean_check.setToolTip(
            "在每段上方标注该段 dF/F 的平均值；窄段空间不足时不显示"
        )
        panel.add_widget(self._show_mean_check)

        self._show_peak_check = QCheckBox("是否显示峰值")
        self._show_peak_check.setChecked(DEFAULT_SHOW_PEAK)
        self._show_peak_check.setToolTip(
            "在每段上方标注该段 dF/F 的峰值；取消勾选时峰值与峰数量一并隐藏，\n"
            "Excel 与结果表中的数值不受影响"
        )
        panel.add_widget(self._show_peak_check)

        self._display_hint = QLabel()
        self._display_hint.setWordWrap(True)
        set_hint(
            self._display_hint,
            "显示开关只影响图中的标注；Excel 与结果表的数值始终完整",
        )
        panel.add_widget(self._display_hint)

        self._count_check = QCheckBox("峰数量（≥ 阈值）")
        self._count_check.setChecked(DEFAULT_COUNT_PEAKS)
        self._count_check.setToolTip(
            "统计各时间段内峰值不低于阈值的峰个数；不勾选则不输出该指标"
        )

        self._peak_spin = QDoubleSpinBox()
        self._peak_spin.setRange(-1000.0, 1000.0)
        self._peak_spin.setDecimals(2)
        self._peak_spin.setSingleStep(0.5)
        self._peak_spin.setFixedHeight(METRICS["ctrl_h"])
        self._peak_spin.setSuffix(" %")
        self._peak_spin.setValue(DEFAULT_PEAK_THRESHOLD)
        self._peak_spin.setEnabled(DEFAULT_COUNT_PEAKS)
        self._peak_spin.setToolTip(
            "峰数量阈值，单位 dF/F (%)：峰值大于等于该值时计入峰数量。\n"
            "峰指严格高于左右相邻样本的局部极大值，首尾样本不计"
        )
        self._count_check.toggled.connect(self._peak_spin.setEnabled)

        count_row = QHBoxLayout()
        count_row.setContentsMargins(0, 0, 0, 0)
        count_row.setSpacing(8)
        count_row.addWidget(self._count_check)
        count_row.addWidget(self._peak_spin)
        count_row.addStretch(1)
        panel.add_layout(count_row)

        self._output_hint = QLabel()
        self._output_hint.setWordWrap(True)
        set_hint(
            self._output_hint,
            "勾选峰数量后，Excel 增加 PeakCount 表，结果表同步显示；"
            "图中还须勾选「是否显示峰值」",
        )
        panel.add_widget(self._output_hint)

        # 勾选状态变化时立即重画预览，无需重新运行。
        self._show_mean_check.toggled.connect(self._on_annotation_toggled)
        self._show_peak_check.toggled.connect(self._on_annotation_toggled)

    def _build_output_panel(self, panel: Panel) -> None:
        self._excel_row = FileRow(
            mode="dir",
            placeholder="留空则保存到 MAT 所在目录",
            title="选择 Excel 输出目录",
        )
        self._excel_row.changed.connect(
            lambda _text: self._update_output_placeholders()
        )
        panel.add_widget(field_label("Excel 输出目录（可选）", fixed=False))
        panel.add_widget(self._excel_row)
        self._excel_hint = ElidedLabel()
        set_hint(self._excel_hint, "留空 → MAT 同目录的 AUC_Results.xlsx", "hint")
        panel.add_widget(self._excel_hint)
        panel.add_widget(h_separator())

        self._figure_row = FileRow(
            mode="dir",
            placeholder="留空则放在输出目录下的 Figures_AUC_Analysis",
            title="选择图片输出目录",
        )
        self._figure_row.changed.connect(
            lambda _text: self._update_output_placeholders()
        )
        panel.add_widget(field_label("图片目录（可选）", fixed=False))
        panel.add_widget(self._figure_row)
        self._figure_hint = ElidedLabel()
        set_hint(
            self._figure_hint,
            f"留空 → 输出目录下的 {AUC_FIGURE_DIR}",
            "hint",
        )
        panel.add_widget(self._figure_hint)
        panel.add_widget(h_separator())

        self._format_combo = QComboBox()
        self._format_combo.setFixedHeight(METRICS["ctrl_h"])
        for text in ("png", "eps", "both"):
            self._format_combo.addItem(text, text)
        self._format_combo.setToolTip(
            "png 位图，便于查看与幻灯片；eps 矢量图，适合投稿；both 同时输出"
        )

        format_row = QHBoxLayout()
        format_row.setContentsMargins(0, 0, 0, 0)
        format_row.setSpacing(8)
        format_row.addWidget(field_label("图片格式"))
        format_row.addWidget(self._format_combo, 1)
        panel.add_layout(format_row)

        self._annotate_check = QCheckBox("图中标注指标")
        self._annotate_check.setChecked(DEFAULT_ANNOTATE_METRICS)
        self._annotate_check.setToolTip(
            "总开关：在每段上方标注 AUC 与指标。\n"
            "关闭后只标注 AUC；平均值、峰值是否显示由「分析参数」控制"
        )
        panel.add_widget(self._annotate_check)
        self._annotate_check.toggled.connect(self._on_annotation_toggled)

    # ---- 交互 ----
    def set_mat_file(self, path: str | Path) -> None:
        """由主窗口在第一段结束后自动填入 MAT 路径。"""
        self._mat_row.setText(str(path))

    def _on_mat_changed(self, text: str) -> None:
        text = text.strip()
        if not text:
            set_hint(self._mat_meta, "未选择 MAT", "hint")
        else:
            path = Path(text)
            if path.is_file():
                size_mb = path.stat().st_size / 1024 / 1024
                set_hint(self._mat_meta, f"{path.name} · {size_mb:.1f} MB", "ok")
            else:
                set_hint(self._mat_meta, "文件不存在", "error")
        self._mat_records.set_path(text)
        self._update_output_placeholders()

    def _output_base_dir(self) -> Path | None:
        """输出基准目录：MAT 所在目录优先，其次上次输出目录。"""
        mat_text = self._mat_row.text().strip()
        if mat_text:
            parent = Path(mat_text).expanduser().parent
            if parent.is_dir():
                return parent
        remembered = self._settings.value(
            f"{self.SETTINGS_PREFIX}/last_output_dir", "", type=str
        )
        if remembered and Path(remembered).is_dir():
            return Path(remembered)
        return None

    def _update_output_placeholders(self) -> None:
        base = self._output_base_dir()
        name = default_excel_path(self._mat_row.text().strip() or ".").name
        data_text = self._excel_row.text().strip()
        explicit: Path | None = None
        if data_text:
            explicit = Path(data_text).expanduser()
            if base is not None and not explicit.is_absolute():
                explicit = base / explicit

        image_base = explicit if explicit is not None else base
        suggestion = (
            str(explicit / name)
            if explicit is not None
            else (str(base / name) if base else name)
        )
        self._excel_row.setPlaceholderText(f"留空 → {suggestion}")
        set_hint(self._excel_hint, f"留空 → {suggestion}", "hint")

        figure_default = (
            image_base / AUC_FIGURE_DIR
            if image_base is not None
            else Path(AUC_FIGURE_DIR)
        )
        self._figure_row.setPlaceholderText(f"留空 → {figure_default}")
        set_hint(self._figure_hint, f"留空 → {figure_default}", "hint")

    def _on_annotation_toggled(self) -> None:
        """标注显示开关变化后按内存数据重画当前预览。"""
        if self._runner.busy or self._result is None:
            return
        index = self._preview_combo.currentIndex()
        if index >= 0:
            self._render_preview(index, keep_view=True)

    def _on_segments_changed(self) -> None:
        """仅保存合法分段；编辑中途的暂时错误不覆盖上次有效设置。"""
        self._save_segments()
        self._sync_fill_labels()

    def _sync_fill_labels(self) -> None:
        """分段数量变化时同步填充颜色行；表格暂时非法时保留现有行。"""
        try:
            _, names = self._segment_table.read()
        except ValueError:
            return
        labels = [
            f"第 {index + 1} 段 · {name}" for index, name in enumerate(names)
        ]
        self._colors.set_list_labels("fill_colors", labels)

    def _save_segments(self) -> None:
        try:
            segments, names = self._segment_table.read()
        except ValueError:
            return
        payload = {
            "segments": [[float(start), float(end)] for start, end in segments],
            "names": names,
        }
        self._settings.setValue("stage2/segments", json.dumps(payload))

    # ---- 运行 ----
    def pick_input(self) -> None:
        self._mat_row.browse()

    def _build_task(self) -> Task | None:
        mat_file = self._mat_row.text().strip()
        if not mat_file:
            raise ValueError("请先选择第一段生成的 MAT 文件")
        mat_path = Path(mat_file).expanduser()
        if not mat_path.is_file():
            raise ValueError(f"找不到 MAT 文件：{mat_path}")

        segments, names = self._segment_table.read()
        formats = formats_from_choice(str(self._format_combo.currentData()))
        annotate_metrics = self._annotate_check.isChecked()
        show_mean = self._show_mean_check.isChecked()
        show_peak = self._show_peak_check.isChecked()
        peak_threshold = (
            float(self._peak_spin.value()) if self._count_check.isChecked() else None
        )

        base = self._output_base_dir() or mat_path.parent
        # Excel 文件名固定，界面只决定落在哪个目录。
        excel_dir = self._resolve_path(self._excel_row.text(), base) or base
        excel_path = excel_dir / default_excel_path(mat_path).name
        # 显式填写的 Excel 目录优先决定输出基准，图片默认落在它下面。
        base = excel_dir

        figure_path = self._resolve_path(self._figure_row.text(), base)
        if figure_path is None:
            figure_path = base / AUC_FIGURE_DIR

        # 图片名取自 MAT 中记录的文件名；优先复用输入清单后台已读缓存，
        # 未命中时才同步读取，避免运行前在主线程重复读 MAT。
        if figure_path.is_dir():
            filenames = self._mat_records.cached_filenames(mat_path)
            if filenames is None:
                filenames = load_session_filenames(mat_path)
                self._mat_records.remember_filenames(mat_path, filenames)
            figure_files = [
                figure_path / f"{auc_figure_stem(name)}.{fmt}"
                for name in filenames
                for fmt in formats
            ]
        else:
            figure_files = []
        if not self._ask_overwrite([excel_path], figure_files):
            return None

        color_values = dict(self._colors.values())
        curve_colors = {
            key: color_values[key] for key in DEFAULT_STAGE2_CURVE_COLORS
        }
        metric_colors = {
            key: color_values[key] for key in DEFAULT_STAGE2_METRIC_COLORS
        }
        fill_colors = self._colors.list_values("fill_colors")

        def task() -> dict:
            # 分段与路径已读取完毕，工作线程只负责调用管线。
            return run_stage2(
                mat_file=mat_path,
                segments=segments,
                names=names,
                excel_path=excel_path,
                figure_formats=formats,
                figure_dir=figure_path,
                peak_threshold=peak_threshold,
                annotate_metrics=annotate_metrics,
                show_mean=show_mean,
                show_peak=show_peak,
                curve_colors=curve_colors,
                metric_colors=metric_colors,
                fill_colors=fill_colors,
                reporter=self._runner.reporter,
                cancel_event=self._runner.cancel_event,
            )

        return task

    def _render_preview(self, index: int, keep_view: bool = False) -> None:
        """按内存数据重建当前文件的 AUC 图。"""
        if self._result is None:
            return
        data = self._result.get("data") or {}
        filenames = data.get("analyzed_files") or []
        if index < len(filenames):
            window = self._preview.current_window() if keep_view else None
            color_values = self._colors.values()
            _, figure = build_auc_figure(
                filenames[index],
                data["time_axis"][index],
                data["dff"][index],
                self._result.get("segments") or list(DEFAULT_SEGMENTS),
                peak_threshold=self._result.get("peak_threshold"),
                annotate_metrics=self._annotate_check.isChecked(),
                show_mean=self._show_mean_check.isChecked(),
                show_peak=self._show_peak_check.isChecked(),
                curve_colors={
                    key: color_values[key] for key in DEFAULT_STAGE2_CURVE_COLORS
                },
                metric_colors={
                    key: color_values[key] for key in DEFAULT_STAGE2_METRIC_COLORS
                },
                fill_colors=self._colors.list_values("fill_colors"),
            )
            self._preview.set_figure(figure, zoomable=True)
            if window is not None:
                self._preview.restore_window(*window)

    def _populate_preview(self, result: dict) -> None:
        """先同步按段的填充颜色行，再按返回顺序填充预览项。"""
        self._sync_fill_labels()
        super()._populate_preview(result)

    def _populate_result_table(self, result: dict) -> None:
        """把管线返回的矩阵写入结果表，空结果恢复占位提示。"""
        self._result_table.set_result(
            filenames=result.get("filenames") or [],
            names=result.get("names") or [],
            auc=result.get("auc"),
            mean=result.get("mean"),
            peak=result.get("peak"),
            peak_count=result.get("peak_count"),
        )

    # ---- 设置 ----
    def _load_settings(self) -> None:
        settings = self._settings
        self._mat_row.setText(str(settings.value("stage2/mat_file", "") or ""))
        excel_dir = str(settings.value("stage2/excel_dir", "") or "").strip()
        if not excel_dir:
            # 旧版本记录的是完整 Excel 文件路径，迁移时取所在目录。
            legacy = str(settings.value("stage2/excel_path", "") or "").strip()
            if legacy:
                legacy_path = Path(legacy)
                excel_dir = (
                    str(legacy_path.parent)
                    if legacy_path.suffix.lower() == EXCEL_SUFFIX
                    else legacy
                )
        self._excel_row.setText(excel_dir)
        self._figure_row.setText(
            str(settings.value("stage2/figure_dir", "") or "")
        )

        payload_raw = settings.value("stage2/segments", "")
        if isinstance(payload_raw, str) and payload_raw.strip():
            try:
                payload = json.loads(payload_raw)
                segments = [
                    (float(item[0]), float(item[1]))
                    for item in payload.get("segments", [])
                ]
                names = [str(name) for name in payload.get("names", [])]
            except (ValueError, TypeError, IndexError, json.JSONDecodeError):
                segments, names = (
                    list(DEFAULT_SEGMENTS),
                    list(DEFAULT_SEGMENT_NAMES),
                )
            if segments:
                self._segment_table.set_segments(segments, names)

        format_index = self._format_combo.findData(
            str(settings.value("stage2/figure_format", "png"))
        )
        if format_index >= 0:
            self._format_combo.setCurrentIndex(format_index)
        self._annotate_check.setChecked(
            settings.value(
                "stage2/annotate_metrics", DEFAULT_ANNOTATE_METRICS, type=bool
            )
        )
        self._count_check.setChecked(
            settings.value("stage2/count_peaks", DEFAULT_COUNT_PEAKS, type=bool)
        )
        self._peak_spin.setValue(
            settings.value(
                "stage2/peak_threshold", DEFAULT_PEAK_THRESHOLD, type=float
            )
        )
        self._show_mean_check.setChecked(
            settings.value("stage2/show_mean", DEFAULT_SHOW_MEAN, type=bool)
        )
        self._show_peak_check.setChecked(
            settings.value("stage2/show_peak", DEFAULT_SHOW_PEAK, type=bool)
        )
        self._on_mat_changed(self._mat_row.text())
        self._sync_fill_labels()
        super()._load_settings()

    def _save_settings(self) -> None:
        settings = self._settings
        settings.setValue("stage2/mat_file", self._mat_row.text())
        settings.setValue("stage2/excel_dir", self._excel_row.text())
        settings.setValue("stage2/figure_dir", self._figure_row.text())
        settings.setValue("stage2/figure_format", self._format_combo.currentData())
        settings.setValue(
            "stage2/annotate_metrics", self._annotate_check.isChecked()
        )
        settings.setValue("stage2/count_peaks", self._count_check.isChecked())
        settings.setValue("stage2/peak_threshold", self._peak_spin.value())
        settings.setValue(
            "stage2/show_mean", self._show_mean_check.isChecked()
        )
        settings.setValue(
            "stage2/show_peak", self._show_peak_check.isChecked()
        )
        self._save_segments()
        super()._save_settings()


__all__ = ["PipelinePanel", "RunBar", "Stage1Panel", "Stage2Panel"]
