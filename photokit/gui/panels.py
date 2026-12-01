# -*- coding: utf-8 -*-
"""两段处理的界面面板。

布局骨架（两段一致，只换内容）：

    说明行（11px，无底色）
    左栏 440 ┊ 右栏（预览 / 日志，上下可拖）
    底部工具条 48（状态在左、动作在右）

参数全部直接暴露在表单上，绘图样式不出现在界面里。实际计算交给
`TaskRunner` 在工作线程中完成，面板只负责收集参数与展示结果。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QSettings, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from photokit.config.defaults import (
    DEFAULT_COMBINE_EVERY_N,
    DEFAULT_FIT_METHOD,
    DEFAULT_SAVE_PARAMS,
    DEFAULT_SAVE_SUMMARY,
    DEFAULT_SEGMENT_NAMES,
    DEFAULT_SEGMENTS,
    DEFAULT_SMOOTH_SPAN,
    DEFAULT_TOTAL_MINUTES,
)
from photokit.gui.preview import FigurePreview
from photokit.gui.theme import METRICS
from photokit.gui.widgets import (
    ElidedLabel,
    FileRow,
    LogView,
    Panel,
    SegmentTable,
    field_label,
    h_separator,
    set_hint,
    set_status_text,
    text_button,
    unit_label,
)
from photokit.gui.workers import TaskRunner
from photokit.pipelines.stage1 import default_mat_name, run_stage1
from photokit.pipelines.stage2 import default_excel_path, run_stage2
from photokit.plotting.auc import build_auc_figure, build_summary_figure
from photokit.plotting.preprocessing import build_preprocessing_figure
from photokit.processing.preprocessing import PreprocessedTrace
from photokit.utils.files import count_ppd_files, formats_from_choice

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
        self.status.setFixedWidth(260)

        self.progress = QProgressBar()
        self.progress.setFixedSize(240, 10)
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
        self.open_button.setMinimumWidth(110)
        self.open_button.setEnabled(False)

        self.next_button = QPushButton(next_label)
        self.next_button.setFixedHeight(METRICS["btn_h"])
        self.next_button.setMinimumWidth(110)
        self.next_button.setVisible(False)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.setFixedSize(76, METRICS["btn_h"])
        self.cancel_button.setEnabled(False)

        self.run_button = QPushButton(run_label)
        self.run_button.setObjectName("Primary")
        self.run_button.setFixedSize(132, METRICS["btn_primary_h"])

        layout.addWidget(self.status)
        layout.addWidget(self.progress)
        layout.addWidget(self.count)
        layout.addStretch(1)
        layout.addWidget(self.open_button)
        layout.addWidget(self.next_button)
        layout.addWidget(self.cancel_button)
        layout.addWidget(self.run_button)

        self.run_button.clicked.connect(self.run_clicked)
        self.cancel_button.clicked.connect(self.cancel_clicked)
        self.open_button.clicked.connect(self.open_clicked)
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
            self.next_button.setVisible(False)
            self._set_state("running")
        else:
            self.run_button.setText("重新运行" if self._has_run else self._run_label)

    def finish(
        self,
        *,
        cancelled: bool,
        open_enabled: bool,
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

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._result: dict | None = None
        self._externally_locked = False
        self._started_at: float | None = None
        self._preview_labels: list[str] = []
        self._output_dir: Path | None = None
        self._log_expanded = 170
        self._settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
        self._runner = TaskRunner(self)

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

        caption = QLabel(self.CAPTION)
        caption.setObjectName("Caption")
        caption.setFixedHeight(18)
        left_layout.addWidget(caption)

        self._input_panel = Panel("数据与输出")
        self._param_panel = Panel("分析参数")
        self._build_input_panel(self._input_panel)
        self._build_param_panel(self._param_panel)

        container = QWidget()
        container.setObjectName("LeftColumn")
        stack = QVBoxLayout(container)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(8)
        stack.addWidget(self._input_panel)
        stack.addWidget(self._param_panel)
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
        self._preview_combo.setMinimumWidth(200)
        self._preview_combo.setVisible(False)

        self._preview = FigurePreview(self.PREVIEW_PLACEHOLDER)
        self._preview_panel = Panel("结果预览")
        self._preview_panel.add_header_widget(self._preview_combo)
        self._preview_panel.body_layout().setContentsMargins(8, 8, 8, 8)
        self._preview_panel.add_widget(self._preview, 1)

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
        self._update_fold_icon(False)

        self._right_split = QSplitter(Qt.Orientation.Vertical)
        self._right_split.setChildrenCollapsible(False)
        self._right_split.addWidget(self._preview_panel)
        self._right_split.addWidget(self._log_panel)
        self._right_split.setStretchFactor(0, 3)
        self._right_split.setStretchFactor(1, 1)
        self._right_split.setSizes([600, 170])
        self._log_panel.setMinimumHeight(96)
        return self._right_split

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

    def _build_param_panel(self, panel: Panel) -> None:
        raise NotImplementedError

    def _build_task(self) -> Task | None:
        raise NotImplementedError

    def _render_preview(self, index: int) -> None:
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
        self.run_bar.next_clicked.connect(self.next_stage_requested)
        self._preview_combo.currentIndexChanged.connect(self._on_preview_changed)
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

        self._populate_preview(result)
        self.run_bar.finish(
            cancelled=cancelled,
            open_enabled=output_dir is not None,
            next_visible=bool(self.NEXT_LABEL),
        )
        self.completed.emit(result)

    def _populate_preview(self, result: dict) -> None:
        """按返回顺序填充预览项；第二段额外把汇总图追加到末尾。"""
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
        self._input_panel.setEnabled(not busy)
        self._param_panel.setEnabled(not busy)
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

    def _output_dir_for(self, result: dict) -> Path | None:
        for key in ("input_dir", "mat_file", "excel"):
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

    # ------------------------------------------------------------------
    # 日志折叠
    # ------------------------------------------------------------------
    def _update_fold_icon(self, collapsed: bool) -> None:
        name = "arrow_right.png" if collapsed else "arrow_down.png"
        self._fold_button.setIcon(QIcon(str(_ASSETS / name)))
        self._fold_button.setIconSize(
            QSize(5, 8) if collapsed else QSize(8, 5)
        )

    def _toggle_log(self) -> None:
        collapsed = not self._log_panel.is_collapsed()
        sizes = self._right_split.sizes()
        total = sum(sizes) if sum(sizes) else 800
        if collapsed:
            self._log_expanded = max(sizes[1], 120)
            self._log_panel.setMinimumHeight(0)
            self._log_panel.set_collapsed(True)
            self._right_split.setSizes([total - 30, 30])
        else:
            self._log_panel.set_collapsed(False)
            log_height = max(self._log_expanded, 120)
            self._log_panel.setMinimumHeight(96)
            self._right_split.setSizes([max(total - log_height, 200), log_height])
        self._update_fold_icon(collapsed)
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
        """子类按需实现。"""

    def _save_settings(self) -> None:
        """子类按需实现。"""

    def _restore_log_state(self) -> None:
        collapsed = self._settings.value(self._log_key(), False, type=bool)
        if collapsed:
            self._log_panel.setMinimumHeight(0)
            self._log_panel.set_collapsed(True)
            self._right_split.setSizes([740, 30])
            self._update_fold_icon(True)


def _form_grid() -> QGridLayout:
    """两列参数网格：84 标签 / 弹性控件 / 20 单位 / 12 组距。"""
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(4)
    grid.setVerticalSpacing(6)
    grid.setColumnMinimumWidth(0, METRICS["label_w"])
    grid.setColumnStretch(1, 1)
    grid.setColumnMinimumWidth(2, METRICS["unit_w"])
    grid.setColumnMinimumWidth(3, 12)
    grid.setColumnMinimumWidth(4, METRICS["label_w"])
    grid.setColumnStretch(5, 1)
    return grid


class Stage1Panel(PipelinePanel):
    """第一段：PPD 批量预处理。"""

    CAPTION = "PPD 文件夹 → 参数 → 批处理，输出逐文件 dF/F 图与一个 MAT"
    RUN_LABEL = "开始预处理"
    NEXT_LABEL = "下一步：分段 AUC →"
    PREVIEW_PLACEHOLDER = "尚未生成结果。运行后在此预览逐文件 dF/F 图。"

    def __init__(self, parent: QWidget | None = None) -> None:
        self._run_total_minutes = DEFAULT_TOTAL_MINUTES
        super().__init__(parent)

    def _build_input_panel(self, panel: Panel) -> None:
        self._input_meta = panel.add_meta("未选择目录")

        self._input_row = FileRow(
            mode="dir",
            placeholder="选择包含 .ppd 文件的文件夹（可直接拖入）",
            title="选择包含 PPD 文件的文件夹",
        )
        self._input_row.changed.connect(self._on_input_changed)
        panel.add_widget(field_label("PPD 文件夹", fixed=False))
        panel.add_widget(self._input_row)
        panel.add_widget(h_separator())

        self._mat_row = FileRow(
            mode="save",
            placeholder="留空则自动命名",
            title="指定 MAT 输出路径",
            name_filter="MAT 文件 (*.mat)",
        )
        self._mat_row.changed.connect(lambda _text: self._update_mat_placeholder())
        panel.add_widget(field_label("MAT 输出（可选）", fixed=False))
        panel.add_widget(self._mat_row)
        self._mat_hint = QLabel()
        set_hint(self._mat_hint, "留空 → 按分析时长自动命名", "hint")
        panel.add_widget(self._mat_hint)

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
        self._total_spin.valueChanged.connect(self._update_mat_placeholder)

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

        grid = _form_grid()
        grid.addWidget(field_label("分析时长"), 0, 0)
        grid.addWidget(self._total_spin, 0, 1)
        grid.addWidget(unit_label("min"), 0, 2)
        grid.addWidget(field_label("降采样因子"), 0, 4)
        grid.addWidget(self._combine_spin, 0, 5)

        grid.addWidget(field_label("平滑点数"), 1, 0)
        grid.addWidget(self._smooth_spin, 1, 1)
        grid.addWidget(field_label("对照拟合"), 1, 4)
        grid.addWidget(self._fit_combo, 1, 5)

        grid.addWidget(field_label("图片格式"), 2, 0)
        grid.addWidget(self._format_combo, 2, 1, 1, 5)
        panel.add_layout(grid)
        panel.add_widget(h_separator())

        self._save_params_check = QCheckBox("写入 MAT 的 Params 字段")
        self._save_params_check.setChecked(DEFAULT_SAVE_PARAMS)
        self._save_params_check.setToolTip("仅作复现记录，后续分析不依赖它")
        panel.add_widget(self._save_params_check)

    # ---- 交互 ----
    def _on_input_changed(self, text: str) -> None:
        text = text.strip()
        if not text:
            set_hint(self._input_meta, "未选择目录", "hint")
        else:
            count = count_ppd_files(text)
            if count:
                set_hint(self._input_meta, f"已找到 {count} 个 .ppd", "ok")
            elif not Path(text).is_dir():
                set_hint(self._input_meta, "路径不存在", "error")
            else:
                set_hint(self._input_meta, "目录内没有 .ppd", "warn")
        self._update_mat_placeholder()

    def _update_mat_placeholder(self) -> None:
        name = default_mat_name(self._total_spin.value())
        directory = self._input_row.text().strip()
        suggestion = str(Path(directory) / name) if directory else name
        self._mat_row.setPlaceholderText(f"留空 → {suggestion}")

    def _reset_params(self) -> None:
        self._total_spin.setValue(DEFAULT_TOTAL_MINUTES)
        self._combine_spin.setValue(DEFAULT_COMBINE_EVERY_N)
        self._smooth_spin.setValue(DEFAULT_SMOOTH_SPAN)
        self._fit_combo.setCurrentIndex(
            max(self._fit_combo.findData(DEFAULT_FIT_METHOD), 0)
        )
        self._format_combo.setCurrentIndex(0)
        self._save_params_check.setChecked(DEFAULT_SAVE_PARAMS)
        self._update_mat_placeholder()

    # ---- 运行 ----
    def pick_input(self) -> None:
        self._input_row.browse()

    def _build_task(self) -> Task | None:
        input_dir = self._input_row.text()
        if not input_dir:
            selected = QFileDialog.getExistingDirectory(
                self, "选择包含 PPD 文件的文件夹"
            )
            if not selected:
                return None
            self._input_row.setText(selected)
            input_dir = selected

        path = Path(input_dir)
        if not path.is_dir():
            raise ValueError(f"找不到文件夹：{path}")
        if count_ppd_files(path) == 0:
            raise ValueError(f"该目录下没有 .ppd 文件：{path}")

        total_minutes = float(self._total_spin.value())
        combine_every_n = int(self._combine_spin.value())
        smooth_span = int(self._smooth_spin.value())
        fit_method = str(self._fit_combo.currentData())
        formats = formats_from_choice(str(self._format_combo.currentData()))
        output_mat = self._mat_row.text() or None
        save_params = self._save_params_check.isChecked()
        self._run_total_minutes = total_minutes

        def task() -> dict:
            # 启动前把控件值保存在闭包中，避免后台运行期间读取界面状态。
            return run_stage1(
                input_dir=path,
                total_minutes=total_minutes,
                combine_every_n=combine_every_n,
                smooth_span=smooth_span,
                fit_method=fit_method,
                figure_formats=formats,
                output_mat=output_mat,
                save_params=save_params,
                reporter=self._runner.reporter,
                cancel_event=self._runner.cancel_event,
            )

        return task

    def _render_preview(self, index: int) -> None:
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
        figure = build_preprocessing_figure(
            filenames[index], trace, self._run_total_minutes
        )
        self._preview.set_figure(figure)

    # ---- 设置 ----
    def _load_settings(self) -> None:
        settings = self._settings
        self._input_row.setText(str(settings.value("stage1/input_dir", "") or ""))
        self._mat_row.setText(str(settings.value("stage1/output_mat", "") or ""))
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
        self._on_input_changed(self._input_row.text())
        self._restore_log_state()

    def _save_settings(self) -> None:
        settings = self._settings
        settings.setValue("stage1/input_dir", self._input_row.text())
        settings.setValue("stage1/output_mat", self._mat_row.text())
        settings.setValue("stage1/total_minutes", self._total_spin.value())
        settings.setValue("stage1/combine_every_n", self._combine_spin.value())
        settings.setValue("stage1/smooth_span", self._smooth_spin.value())
        settings.setValue("stage1/fit_method", self._fit_combo.currentData())
        settings.setValue("stage1/figure_format", self._format_combo.currentData())
        settings.setValue("stage1/save_params", self._save_params_check.isChecked())


class Stage2Panel(PipelinePanel):
    """第二段：分段 AUC 分析。"""

    CAPTION = "MAT → 时间段 → 逐文件 AUC 图、汇总图与 Excel"
    RUN_LABEL = "开始分析"
    PREVIEW_PLACEHOLDER = "尚未生成结果。运行后在此预览分段 AUC 图与汇总图。"

    def _build_input_panel(self, panel: Panel) -> None:
        self._mat_meta = panel.add_meta("未选择 MAT")

        self._mat_row = FileRow(
            mode="open",
            placeholder="选择第一段生成的 .mat（可直接拖入）",
            title="选择第一段生成的 MAT 文件",
            name_filter="MAT 文件 (*.mat);;所有文件 (*)",
        )
        self._mat_row.changed.connect(self._on_mat_changed)
        panel.add_widget(field_label("MAT 文件", fixed=False))
        panel.add_widget(self._mat_row)
        panel.add_widget(h_separator())

        self._excel_row = FileRow(
            mode="save",
            placeholder="留空则输出到 MAT 同目录",
            title="指定 Excel 输出路径",
            name_filter="Excel 文件 (*.xlsx)",
        )
        self._excel_row.changed.connect(
            lambda _text: self._update_excel_placeholder()
        )
        panel.add_widget(field_label("Excel 输出（可选）", fixed=False))
        panel.add_widget(self._excel_row)
        self._excel_hint = QLabel()
        set_hint(self._excel_hint, "留空 → MAT 同目录的 AUC_Results.xlsx", "hint")
        panel.add_widget(self._excel_hint)

    def _build_param_panel(self, panel: Panel) -> None:
        panel.set_title("时间段（秒，左闭右开）")

        self._segment_table = SegmentTable()
        self._segment_table.changed.connect(self._on_segments_changed)
        panel.add_header_widget(self._segment_table.toolbar)
        panel.add_widget(self._segment_table, 1)
        panel.add_widget(h_separator())

        self._format_combo = QComboBox()
        self._format_combo.setFixedHeight(METRICS["ctrl_h"])
        for text in ("png", "eps", "both"):
            self._format_combo.addItem(text, text)
        self._format_combo.setToolTip(
            "png 位图，便于查看与幻灯片；eps 矢量图，适合投稿；both 同时输出"
        )

        self._summary_check = QCheckBox("保存汇总图")
        self._summary_check.setChecked(DEFAULT_SAVE_SUMMARY)
        self._summary_check.setToolTip("各时间段平均 AUC 的柱状图，误差线为 SEM")

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(field_label("图片格式"))
        row.addWidget(self._format_combo, 1)
        row.addWidget(self._summary_check)
        panel.add_layout(row)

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
        self._update_excel_placeholder()

    def _update_excel_placeholder(self) -> None:
        mat_text = self._mat_row.text().strip()
        name = default_excel_path(mat_text or ".").name
        suggestion = str(Path(mat_text).parent / name) if mat_text else name
        self._excel_row.setPlaceholderText(f"留空 → {suggestion}")

    def _on_segments_changed(self) -> None:
        """仅保存合法分段；编辑中途的暂时错误不覆盖上次有效设置。"""
        self._save_segments()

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
        mat_file = self._mat_row.text()
        if not mat_file:
            selected, _ = QFileDialog.getOpenFileName(
                self,
                "选择第一段生成的 MAT 文件",
                "",
                "MAT 文件 (*.mat);;所有文件 (*)",
            )
            if not selected:
                return None
            self._mat_row.setText(selected)
            mat_file = selected

        mat_path = Path(mat_file)
        if not mat_path.is_file():
            raise ValueError(f"找不到 MAT 文件：{mat_path}")

        segments, names = self._segment_table.read()
        formats = formats_from_choice(str(self._format_combo.currentData()))
        excel_path = self._excel_row.text() or None
        save_summary = self._summary_check.isChecked()

        def task() -> dict:
            # 分段与路径已读取完毕，工作线程只负责调用管线。
            return run_stage2(
                mat_file=mat_path,
                segments=segments,
                names=names,
                excel_path=excel_path,
                figure_formats=formats,
                save_summary=save_summary,
                show=False,
                reporter=self._runner.reporter,
                cancel_event=self._runner.cancel_event,
            )

        return task

    def _preview_labels_for(self, result: dict) -> list[str]:
        labels = super()._preview_labels_for(result)
        if result.get("summary"):
            labels.append("汇总图：各段平均 AUC")
        return labels

    def _render_preview(self, index: int) -> None:
        """文件图按内存信号重建；汇总图对应最后一个预览索引。"""
        if self._result is None:
            return
        data = self._result.get("data") or {}
        filenames = data.get("analyzed_files") or []
        if index < len(filenames):
            _, figure = build_auc_figure(
                filenames[index],
                data["time_axis"][index],
                data["dff"][index],
                self._result.get("segments") or list(DEFAULT_SEGMENTS),
            )
            self._preview.set_figure(figure)
        elif index == len(filenames):
            figure = build_summary_figure(
                self._result["auc"],
                self._result.get("names") or list(DEFAULT_SEGMENT_NAMES),
            )
            self._preview.set_figure(figure)

    # ---- 设置 ----
    def _load_settings(self) -> None:
        settings = self._settings
        self._mat_row.setText(str(settings.value("stage2/mat_file", "") or ""))
        self._excel_row.setText(str(settings.value("stage2/excel_path", "") or ""))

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
        self._summary_check.setChecked(
            settings.value("stage2/save_summary", DEFAULT_SAVE_SUMMARY, type=bool)
        )
        self._on_mat_changed(self._mat_row.text())
        self._restore_log_state()

    def _save_settings(self) -> None:
        settings = self._settings
        settings.setValue("stage2/mat_file", self._mat_row.text())
        settings.setValue("stage2/excel_path", self._excel_row.text())
        settings.setValue("stage2/figure_format", self._format_combo.currentData())
        settings.setValue("stage2/save_summary", self._summary_check.isChecked())
        self._save_segments()


__all__ = ["PipelinePanel", "RunBar", "Stage1Panel", "Stage2Panel"]
