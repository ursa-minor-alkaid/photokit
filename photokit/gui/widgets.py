# -*- coding: utf-8 -*-
"""可复用的界面控件。

面板只负责编排这些控件，视觉细节集中在这里与 `theme` 模块：

    Panel        直角面板：28px 标题条 + 白底内容区
    FileRow      路径输入 + 浏览按钮（支持拖放）
    SegmentTable 时间段编辑器（开始 / 结束 / 段名）
    LogView      浅色日志面板，按级别着色
    ElidedLabel  超长文字按宽度省略，不撑破布局
"""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from typing import Sequence

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from photokit.config.defaults import DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES
from photokit.gui.theme import COLORS, FONT_FAMILIES, METRICS, MONO_FAMILIES
from photokit.models import Segment
from photokit.utils.formatting import format_number

_HINT_OBJECT_NAMES = {
    "hint": "Hint",
    "ok": "HintOk",
    "warn": "HintWarn",
    "error": "HintError",
}

_STATUS_OBJECT_NAMES = {
    "status": "Status",
    "ok": "StatusOk",
    "warn": "StatusWarn",
    "error": "StatusError",
}


def set_hint(label: QLabel, text: str, kind: str = "hint") -> None:
    """更新提示文字的样式与内容。

    Args:
        label: 目标标签。
        text: 提示内容。
        kind: ``hint`` / ``ok`` / ``warn`` / ``error``，决定颜色。
    """
    name = _HINT_OBJECT_NAMES.get(kind, "Hint")
    if label.objectName() != name:
        label.setObjectName(name)
        label.style().unpolish(label)
        label.style().polish(label)
    label.setText(text)


def set_status_text(label: QLabel, text: str, kind: str = "status") -> None:
    """更新工具条状态文字的样式与内容。"""
    name = _STATUS_OBJECT_NAMES.get(kind, "Status")
    if label.objectName() != name:
        label.setObjectName(name)
        label.style().unpolish(label)
        label.style().polish(label)
    label.setText(text)


def field_label(text: str, *, fixed: bool = True) -> QLabel:
    """字段名标签；默认固定为 84px，保证多行表单的标签列对齐。"""
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    if fixed:
        label.setFixedWidth(METRICS["label_w"])
    return label


def unit_label(text: str) -> QLabel:
    """单位标签，常显在数值框右侧。"""
    label = QLabel(text)
    label.setObjectName("Unit")
    label.setFixedWidth(METRICS["unit_w"])
    return label


def h_separator() -> QFrame:
    """1px 分隔线。"""
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {COLORS['divider']}; border: none;")
    return line


class ElidedLabel(QLabel):
    """宽度不足时自动省略右侧文字的标签。"""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

    def setText(self, text: str) -> None:
        self._full_text = text
        super().setText(text)
        self.update()

    def full_text(self) -> str:
        """返回未省略的完整文本。"""
        return self._full_text

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        rect = self.contentsRect()
        flags = int(self.alignment() | Qt.AlignmentFlag.AlignVCenter)
        text = self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, rect.width()
        )
        painter.drawText(rect, flags, text)



def _evenize(value: float) -> int:
    """把宽度取整到偶数，避免 1px 抖动。"""
    return int(round(value / 2.0)) * 2


def _button_font(button: QPushButton, pixel_size: int) -> None:
    font = button.font()
    font.setPixelSize(pixel_size)
    button.setFont(font)


def text_button(text: str, parent: QWidget | None = None) -> QPushButton:
    """标题条里的裸文字按钮（重置 / 删除行 / 清空 / 恢复默认）。

    宽度由字体实际步进算出，字体回退或 DPI 变化时不会裁字。
    """
    button = QPushButton(text, parent)
    button.setObjectName("TextButton")
    button.setFixedHeight(METRICS["btn_in_head_h"])
    _button_font(button, 11)
    width = _evenize(button.fontMetrics().horizontalAdvance(text) + 14)
    button.setFixedWidth(width)
    return button


def block_button(text: str, parent: QWidget | None = None) -> QPushButton:
    """标题条里的带框次按钮（添加段），84px 为下限。"""
    button = QPushButton(text, parent)
    button.setFixedHeight(METRICS["btn_in_head_h"])
    _button_font(button, 12)
    width = _evenize(
        max(button.fontMetrics().horizontalAdvance(text) + 24, 84)
    )
    button.setFixedWidth(width)
    return button


class Panel(QFrame):
    """直角面板：顶部标题条（可放右侧控件）+ 白底内容区。"""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Panel")
        self._collapsed = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._header = QFrame()
        self._header.setObjectName("PanelHeader")
        self._header.setFixedHeight(METRICS["panel_head_h"])

        head = QHBoxLayout(self._header)
        head.setContentsMargins(10, 0, 8, 0)
        head.setSpacing(6)
        self._title = QLabel(title)
        self._title.setObjectName("PanelTitle")
        head.addWidget(self._title)
        head.addStretch(1)
        self._head = head
        outer.addWidget(self._header)

        self._body = QWidget()
        self._body.setObjectName("PanelBody")
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(12, 10, 12, 12)
        self._body_layout.setSpacing(6)
        outer.addWidget(self._body, 1)

    # ---- 内容 ----
    def add_widget(self, widget: QWidget, stretch: int = 0) -> None:
        """把控件加入内容区。"""
        self._body_layout.addWidget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        """把布局加入内容区。"""
        self._body_layout.addLayout(layout, stretch)

    def add_stretch(self, stretch: int = 1) -> None:
        """在内容区末尾加弹性空白。"""
        self._body_layout.addStretch(stretch)

    def body_layout(self) -> QVBoxLayout:
        """返回内容区布局，供特殊排布使用。"""
        return self._body_layout

    # ---- 标题条 ----
    def add_header_widget(self, widget: QWidget) -> None:
        """把控件放到标题条右侧。"""
        self._head.addWidget(widget)

    def add_meta(self, text: str) -> QLabel:
        """在标题条右侧加只读统计文字，返回标签以便后续更新。"""
        label = QLabel(text)
        label.setObjectName("PanelMeta")
        self._head.addWidget(label)
        return label

    def set_title(self, text: str) -> None:
        """更新标题。"""
        self._title.setText(text)

    # ---- 折叠 ----
    def set_collapsed(self, collapsed: bool) -> None:
        """折叠时只保留标题条，用于日志面板。"""
        self._collapsed = collapsed
        self._body.setVisible(not collapsed)
        if collapsed:
            self.setFixedHeight(METRICS["panel_head_h"] + 2)
        else:
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)

    def is_collapsed(self) -> bool:
        """当前是否处于折叠态。"""
        return self._collapsed


class PathEdit(QLineEdit):
    """接受文件 / 文件夹拖放的路径输入框。"""

    def __init__(self, mode: str = "open", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = mode
        self.setAcceptDrops(True)
        self.setClearButtonEnabled(True)
        self.setFixedHeight(METRICS["ctrl_h"])

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:
        urls = event.mimeData().urls()
        if not urls:
            return
        path = Path(urls[0].toLocalFile())
        if self._mode == "dir":
            # 拖进来的是文件时取它所在的目录，比直接忽略更友好
            self.setText(str(path if path.is_dir() else path.parent))
        elif path.is_file():
            self.setText(str(path))
        event.acceptProposedAction()


class FileRow(QWidget):
    """路径输入框 + 浏览按钮。"""

    changed = Signal(str)

    def __init__(
        self,
        *,
        mode: str = "open",
        placeholder: str = "",
        title: str = "",
        name_filter: str = "所有文件 (*)",
        parent: QWidget | None = None,
    ) -> None:
        """
        Args:
            mode: ``dir`` 选择目录、``open`` 选择已有文件、``save`` 指定保存路径。
            placeholder: 输入框占位提示。
            title: 浏览对话框标题。
            name_filter: 文件过滤器，仅对 open / save 生效。
        """
        super().__init__(parent)
        self._mode = mode
        self._title = title
        self._filter = name_filter

        self.edit = PathEdit(mode)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.edit.setMinimumWidth(120)
        self.edit.textChanged.connect(self.changed)

        self.button = QPushButton("浏览…")
        self.button.setFixedHeight(METRICS["btn_h"])
        self.button.setMinimumWidth(74)
        self.button.clicked.connect(self.browse)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.button)

    def text(self) -> str:
        """当前输入的路径文本。"""
        return self.edit.text().strip()

    def setText(self, value: str) -> None:
        """设置路径文本。"""
        self.edit.setText(value)

    def setPlaceholderText(self, value: str) -> None:
        """更新占位提示。"""
        self.edit.setPlaceholderText(value)

    def browse(self) -> None:
        """弹出选择对话框；供按钮与快捷键共用。"""
        current = self.text()
        if self._mode == "dir":
            selected = QFileDialog.getExistingDirectory(
                self, self._title or "选择文件夹", current
            )
        elif self._mode == "save":
            selected, _ = QFileDialog.getSaveFileName(
                self, self._title or "指定保存路径", current, self._filter
            )
        else:
            selected, _ = QFileDialog.getOpenFileName(
                self, self._title or "选择文件", current, self._filter
            )
        if selected:
            self.setText(selected)


def _column_from_message(message: str) -> int | None:
    """按错误描述判断出错的列，用于给单元格加底边。"""
    if "结束" in message:
        return 1
    if "开始" in message:
        return 0
    if "段名" in message:
        return 2
    return None


class _SegmentTableWidget(QTableWidget):
    """在视口左缘自绘错误竖条，并为出错单元格补 1px 底边。

    竖条钉在 viewport 的 x=0，标记的是「这一行」而不是「第一列」，横向
    滚动时不会跟着移动；绘制发生在 super().paintEvent 之后，因此永远盖在
    斑马底、hover 与选中底之上。
    """

    def __init__(self, rows: int, columns: int, parent: QWidget | None = None) -> None:
        super().__init__(rows, columns, parent)
        self._error_rows: set[int] = set()
        self._error_cell: tuple[int, int] | None = None

    def set_error(self, rows: set[int], cell: tuple[int, int] | None) -> None:
        """更新错误行与出错单元格。"""
        self._error_rows = set(rows)
        self._error_cell = cell
        self.viewport().update()

    def clear_error(self) -> None:
        """清除错误标记。"""
        if self._error_rows or self._error_cell is not None:
            self._error_rows.clear()
            self._error_cell = None
            self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._error_rows and self._error_cell is None:
            return

        painter = QPainter(self.viewport())
        danger = QColor(COLORS["danger"])
        visible = self.viewport().rect()
        for row in sorted(self._error_rows):
            top = self.rowViewportPosition(row)
            height = self.rowHeight(row)
            if top + height < 0 or top > visible.height():
                continue
            painter.fillRect(QRect(0, top, 2, height), danger)

        if self._error_cell is not None:
            row, column = self._error_cell
            if 0 <= row < self.rowCount() and 0 <= column < self.columnCount():
                top = self.rowViewportPosition(row)
                height = self.rowHeight(row)
                if top + height >= 0 and top <= visible.height():
                    left = self.columnViewportPosition(column)
                    width = self.columnWidth(column)
                    painter.fillRect(
                        QRect(left, top + height - 1, width, 1), danger
                    )
        painter.end()


class SegmentTable(QWidget):
    """时间段编辑器：每行三列（开始秒、结束秒、段名），行数即段数。"""

    changed = Signal()

    COLUMNS = ("开始 (s)", "结束 (s)", "段名")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._error_item: QTableWidgetItem | None = None

        self._table = _SegmentTableWidget(0, len(self.COLUMNS))
        self._table.setHorizontalHeaderLabels(list(self.COLUMNS))
        # 数值列的表头与数字同侧对齐，视觉上才对得齐
        for column in (0, 1):
            header_item = self._table.horizontalHeaderItem(column)
            if header_item is not None:
                header_item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(
            METRICS["table_row_h"]
        )
        self._table.setShowGrid(False)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
        )
        header = self._table.horizontalHeader()
        header.setFixedHeight(METRICS["table_head_h"])
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table.setColumnWidth(0, 64)
        self._table.setColumnWidth(1, 64)
        self._table.cellChanged.connect(self._on_cell_changed)

        self._hint = QLabel()
        self._hint.setObjectName("Hint")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._hint)

        self.toolbar = self._build_toolbar()
        self.set_segments(DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES)

    # ---- 工具条 ----
    def _build_toolbar(self) -> QWidget:
        """三个动作的按钮组；间距按「块 12 / 裸文字 4」分组的规则。"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        add_button = block_button("+ 添加段")
        add_button.setToolTip("在末尾追加一段，默认紧接上一段并延后 5 分钟（Insert）")
        add_button.clicked.connect(self.add_row)

        remove_button = text_button("删除行")
        remove_button.setToolTip("删除选中的行")
        remove_button.clicked.connect(self.remove_selected)

        reset_button = text_button("重置")
        reset_button.setToolTip("恢复默认的三段")
        reset_button.clicked.connect(self.reset_defaults)

        layout.addWidget(add_button)
        layout.addSpacing(12)
        layout.addWidget(remove_button)
        layout.addSpacing(4)
        layout.addWidget(reset_button)
        return widget

    # ---- 数据 ----
    def set_segments(
        self,
        segments: Sequence[Segment],
        names: Sequence[str] | None = None,
    ) -> None:
        """整体替换表格内容；批量插入期间不触发逐格变更信号。"""
        self.clear_marks()
        self._table.blockSignals(True)
        self._table.setRowCount(0)
        for index, (start, end) in enumerate(segments):
            name = names[index] if names and index < len(names) else ""
            self._append_row(start, end, name)
        self._table.blockSignals(False)
        self._update_hint()
        self.changed.emit()

    def add_row(self) -> None:
        """在末尾追加一段，默认紧接上一段并延伸 5 分钟。"""
        try:
            segments, _ = self.read()
            last_end = float(segments[-1][1])
        except ValueError:
            last_end = 0.0
        self._table.blockSignals(True)
        self._append_row(last_end, last_end + 300.0, "")
        self._table.blockSignals(False)
        self._update_hint()
        self.changed.emit()

    def remove_selected(self) -> None:
        """删除当前选中的行。"""
        rows = sorted(
            {index.row() for index in self._table.selectedIndexes()}, reverse=True
        )
        if not rows:
            return
        self._table.blockSignals(True)
        for row in rows:
            self._table.removeRow(row)
        self._table.blockSignals(False)
        self.clear_marks()
        self._update_hint()
        self.changed.emit()

    def reset_defaults(self) -> None:
        """恢复默认三段与默认段名。"""
        self.set_segments(DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES)

    def read(self) -> tuple[list[Segment], list[str]]:
        """读取并校验表格内容；行顺序同时决定 AUC 列与段名顺序。

        Returns:
            (时间段列表, 段名列表)。

        Raises:
            ValueError: 存在空单元格、非数字、结束不大于开始、段名为空
                或段名重复。
        """
        segments: list[Segment] = []
        names: list[str] = []
        for row in range(self._table.rowCount()):
            start_text = self._cell_text(row, 0)
            end_text = self._cell_text(row, 1)
            name_text = self._cell_text(row, 2)
            if not start_text or not end_text:
                raise ValueError(f"第 {row + 1} 行：开始与结束时间不能为空")
            try:
                start = float(start_text)
                end = float(end_text)
            except ValueError as exc:
                raise ValueError(
                    f"第 {row + 1} 行：时间必须是数字（单位秒）"
                ) from exc
            if end <= start:
                raise ValueError(f"第 {row + 1} 行：结束须大于开始")
            if not name_text:
                raise ValueError(f"第 {row + 1} 行：段名不能为空")
            segments.append((start, end))
            names.append(name_text)

        if not segments:
            raise ValueError("至少需要一个时间段")
        duplicates = {name for name in names if names.count(name) > 1}
        if duplicates:
            raise ValueError(f"段名重复：{'、'.join(sorted(duplicates))}")
        return segments, names

    # ---- 校验态 ----
    def mark_error(self, row: int, column: int | None) -> None:
        """标记某行（及某个单元格）出错。

        竖条与底边由表格自绘，始终画在选中底之上；单元格文字转成错误色。
        """
        self._table.set_error({row}, (row, column) if column is not None else None)
        self._clear_error_text()
        if column is None:
            return
        item = self._table.item(row, column)
        if item is not None:
            item.setForeground(QColor(COLORS["danger"]))
            self._error_item = item

    def clear_marks(self) -> None:
        """清除所有错误标记。"""
        self._table.clear_error()
        self._clear_error_text()

    def _clear_error_text(self) -> None:
        if self._error_item is not None:
            self._error_item.setData(Qt.ItemDataRole.ForegroundRole, None)
            self._error_item = None

    # ---- 内部 ----
    def _append_row(self, start: float, end: float, name: str) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)
        values = (format_number(start), format_number(end), name)
        mono = QFont(MONO_FAMILIES[0])
        mono.setFamilies(MONO_FAMILIES)
        mono.setPointSize(9)
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if column < 2:
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                item.setFont(mono)
            self._table.setItem(row, column, item)

    def _cell_text(self, row: int, column: int) -> str:
        item = self._table.item(row, column)
        return "" if item is None else item.text().strip()

    def _on_cell_changed(self, row: int, column: int) -> None:
        self.clear_marks()
        self._update_hint()
        self.changed.emit()

    def _update_hint(self) -> None:
        try:
            segments, _ = self.read()
        except ValueError as exc:
            message = str(exc)
            set_hint(self._hint, message, "error")
            row = _row_from_message(message)
            if row is not None:
                self.mark_error(row, _column_from_message(message))
            return

        first_start = segments[0][0]
        last_end = segments[-1][1]
        text = (
            f"共 {len(segments)} 段，覆盖 {format_number(first_start)}"
            f"–{format_number(last_end)} s（{(last_end - first_start) / 60.0:.1f} min）"
        )
        gaps = [
            index
            for index in range(len(segments) - 1)
            if segments[index][1] != segments[index + 1][0]
        ]
        # 允许重叠或间隙，但提示首个不连续位置，因为对应区间会被重复或遗漏统计。
        self.clear_marks()
        if gaps:
            set_hint(
                self._hint,
                text + f"；第 {gaps[0] + 1} 段与下一段不连续，会留下未统计区间",
                "warn",
            )
        else:
            set_hint(self._hint, text, "hint")

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Insert:
            self.add_row()
            event.accept()
            return
        super().keyPressEvent(event)


def _row_from_message(message: str) -> int | None:
    """从「第 N 行：…」里取出从 0 开始的行号。"""
    marker = message.find("第 ")
    if marker < 0:
        return None
    end = message.find(" 行", marker)
    if end < 0:
        return None
    digits = message[marker + 2 : end].strip()
    if not digits.isdigit():
        return None
    return int(digits) - 1


class LogView(QTextEdit):
    """只读日志面板，按级别着色并自动滚到底部。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Log")
        self.setReadOnly(True)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setMaximumBlockCount(4000)
        # 限制最大段落数，避免长时间批处理时日志文本无限增长。
        self.setPlaceholderText("等待运行。批处理输出会实时追加在此。")

        font = QFont(MONO_FAMILIES[0])
        font.setFamilies(MONO_FAMILIES)
        font.setPointSize(9)
        self.setFont(font)

    def append_line(self, text: str, level: str = "info") -> None:
        """追加一行日志。

        Args:
            text: 日志内容，会被转义后按纯文本显示。
            level: ``info`` / ``error`` / ``success`` / ``warn``。
        """
        palette = {
            "error": COLORS["danger"],
            "success": COLORS["success"],
            "warn": COLORS["warning"],
        }
        color = palette.get(level, COLORS["log_text"])
        stamp = datetime.now().strftime("%H:%M:%S")
        safe = html.escape(str(text)).replace("\n", "<br>")
        self.append(
            f'<span style="color:{COLORS["log_time"]}">{stamp}</span>'
            f'&nbsp;&nbsp;<span style="color:{color}">{safe}</span>'
        )
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def clear_log(self) -> None:
        """清空日志。"""
        self.clear()


__all__ = [
    "ElidedLabel",
    "block_button",
    "text_button",
    "FONT_FAMILIES",
    "FileRow",
    "LogView",
    "Panel",
    "PathEdit",
    "SegmentTable",
    "field_label",
    "h_separator",
    "set_hint",
    "set_status_text",
    "unit_label",
]
