# -*- coding: utf-8 -*-
"""可复用的界面控件。

面板只负责编排这些控件，视觉细节集中在这里与 `theme` 模块：

    Panel            直角面板：28px 标题条 + 白底内容区
    FileRow          路径输入 + 浏览按钮（支持拖放）
    InputSelector    多来源输入：添加文件 / 文件夹，清单可逐项移除
    MatRecordingList MAT 内录制清单（后台读取，只读展示）
    SegmentTable     时间段编辑器（开始 / 结束 / 段名）
    ResultTable      只读结果表（AUC / 均值 / 峰值 / 峰数量，可复制与导出）
    LogView          浅色日志面板，按级别着色
    ElidedLabel      超长文字按宽度省略，不撑破布局
"""

from __future__ import annotations

import csv
import html
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Sequence

import numpy as np
from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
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

from photokit.config.constants import PPD_SUFFIX
from photokit.config.defaults import DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES
from photokit.gui.theme import COLORS, FONT_FAMILIES, METRICS, MONO_FAMILIES
from photokit.io.mat import load_session_summary
from photokit.models import Segment
from photokit.utils.files import collect_ppd_files, disambiguate_names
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
    if isinstance(label, ElidedLabel):
        label.setToolTip(text)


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
        self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)

    def setText(self, text: str) -> None:
        self._full_text = text
        super().setText(text)
        self.setToolTip(text)
        self.update()

    def full_text(self) -> str:
        """返回未省略的完整文本。"""
        return self._full_text

    def minimumSizeHint(self):  # noqa: N802 - Qt 接口名
        """最小宽度按 0 处理，窄窗口下允许布局压缩后省略文字。"""
        return QSize(0, super().minimumSizeHint().height())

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
        self._title = ElidedLabel(title)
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
        """在标题条右侧加只读统计文字，返回标签以便后续更新。

        使用可省略标签，长文件名不会把面板撑宽；完整内容在悬停提示里。
        """
        label = ElidedLabel(text)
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


def _format_size(size: int) -> str:
    """把字节数格式化成紧凑的可读文本。"""
    if size < 1024:
        return f"{size} B"
    value = size / 1024.0
    if value < 1024:
        return f"{value:.1f} KB"
    return f"{value / 1024.0:.1f} MB"


class InputSelector(QWidget):
    """多来源输入选择：添加文件或文件夹，清单可逐项移除。

    路径框只作只读汇总，实际输入以清单为准。支持一次拖入多个文件或
    文件夹；文件夹只展开顶层的 .ppd，不递归。
    """

    changed = Signal()

    def __init__(
        self,
        *,
        title: str = "选择要处理的 PPD 文件",
        placeholder: str = "添加文件或文件夹，也可直接拖入",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._files: list[Path] = []
        self._names: list[str] = []
        self._problems: list[str] = []
        self.setAcceptDrops(True)

        self.summary = QLineEdit()
        self.summary.setReadOnly(True)
        self.summary.setFixedHeight(METRICS["ctrl_h"])
        self.summary.setPlaceholderText(placeholder)
        self.summary.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.summary.setMinimumWidth(120)
        self.summary.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # 让文件拖放穿透到本控件，而不是被输入框当成文本拖放吞掉。
        self.summary.setAcceptDrops(False)

        self.add_files_button = QPushButton("添加文件…")
        self.add_files_button.setFixedHeight(METRICS["btn_h"])
        self.add_files_button.setMinimumWidth(84)
        self.add_files_button.setToolTip("一次可以选择多个 .ppd 文件")
        self.add_files_button.clicked.connect(self.browse_files)

        self.add_folder_button = QPushButton("添加文件夹…")
        self.add_folder_button.setFixedHeight(METRICS["btn_h"])
        self.add_folder_button.setMinimumWidth(88)
        self.add_folder_button.setToolTip("把文件夹顶层的 .ppd 全部加入清单")
        self.add_folder_button.clicked.connect(self.browse_folder)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["文件", "所在目录", "大小"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(
            METRICS["table_row_h"]
        )
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table.setAcceptDrops(False)
        self.table.viewport().setAcceptDrops(False)
        header = self.table.horizontalHeader()
        header.setFixedHeight(METRICS["table_head_h"])
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(2, 64)
        self.table.setFixedHeight(
            METRICS["table_head_h"] + METRICS["table_row_h"] * 4 + 4
        )

        remove_button = text_button("移除选中")
        remove_button.setToolTip("从清单中删除选中的文件（Delete）")
        remove_button.clicked.connect(self.remove_selected)
        clear_button = text_button("清空")
        clear_button.setToolTip("清空整个清单")
        clear_button.clicked.connect(self.clear)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(4)
        actions.addWidget(remove_button)
        actions.addSpacing(4)
        actions.addWidget(clear_button)
        actions.addStretch(1)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.summary, 1)
        row.addWidget(self.add_files_button)
        row.addWidget(self.add_folder_button)

        self._hint = QLabel()
        self._hint.setObjectName("Hint")
        self._hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addLayout(row)
        layout.addWidget(self.table)
        layout.addLayout(actions)
        layout.addWidget(self._hint)

        shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(self.remove_selected)
        self._delete_shortcut = shortcut

        self._refresh()

    # ---- 数据 ----
    def files(self) -> list[Path]:
        """当前清单中的文件路径，顺序即处理顺序。"""
        return list(self._files)

    def names(self) -> list[str]:
        """与 files() 对齐的显示名，同名文件已加父目录前缀。"""
        return list(self._names)

    def summary_text(self) -> str:
        """路径框显示的汇总文字。"""
        if not self._files:
            return "未添加输入"
        total = 0
        for item in self._files:
            try:
                total += item.stat().st_size
            except OSError:
                continue
        return f"{len(self._files)} 个文件 · {_format_size(total)}"

    def set_sources(self, paths: Sequence[str | Path]) -> None:
        """整体替换输入；目录会展开为其中的文件，失效项剔除并提示。"""
        self._files = []
        self._names = []
        self._problems = []
        self.add_paths(paths)

    def add_paths(self, paths: Sequence[str | Path]) -> None:
        """追加文件或文件夹；重复路径自动忽略。"""
        collected: list[Path] = []
        problems: list[str] = []
        for raw in paths:
            text = str(raw).strip()
            if not text:
                continue
            path = Path(text).expanduser()
            if path.is_dir():
                found = collect_ppd_files(path)
                if not found:
                    problems.append(f"目录内没有 {PPD_SUFFIX}：{path.name}")
                collected.extend(found)
            elif path.is_file():
                if path.suffix.lower() != PPD_SUFFIX:
                    problems.append(f"不是 {PPD_SUFFIX} 文件：{path.name}")
                    continue
                collected.append(path)
            else:
                problems.append(f"路径不存在：{path}")
        self._problems = problems
        self._append(collected)
        self._refresh()

    # ---- 动作 ----
    def browse_files(self) -> None:
        """弹出多选文件对话框。"""
        start = str(self._files[0].parent) if self._files else ""
        selected, _ = QFileDialog.getOpenFileNames(
            self, self._title, start, "PPD 文件 (*.ppd);;所有文件 (*)"
        )
        if selected:
            self.add_paths(selected)

    def browse_folder(self) -> None:
        """弹出文件夹选择对话框。"""
        start = str(self._files[0].parent) if self._files else ""
        selected = QFileDialog.getExistingDirectory(
            self, "选择包含 PPD 文件的文件夹", start
        )
        if selected:
            self.add_paths([selected])

    def remove_selected(self) -> None:
        """移除清单中选中的行。"""
        rows = sorted(
            {index.row() for index in self.table.selectedIndexes()}, reverse=True
        )
        if not rows:
            return
        for row in rows:
            if 0 <= row < len(self._files):
                del self._files[row]
        self._problems = []
        self._refresh()

    def clear(self) -> None:
        """清空清单。"""
        if not self._files and not self._problems:
            return
        self._files = []
        self._names = []
        self._problems = []
        self._refresh()

    # ---- 拖放 ----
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
        self.add_paths([Path(url.toLocalFile()) for url in urls])
        event.acceptProposedAction()

    # ---- 内部 ----
    def _append(self, new_files: Sequence[Path]) -> None:
        existing = {str(item.resolve()).casefold() for item in self._files}
        for item in new_files:
            key = str(item.resolve()).casefold()
            if key in existing:
                continue
            existing.add(key)
            self._files.append(item)

    def _refresh(self) -> None:
        self._names = disambiguate_names(self._files)
        self.table.setRowCount(len(self._files))
        for row, (path, name) in enumerate(zip(self._files, self._names)):
            try:
                size_text = _format_size(path.stat().st_size)
            except OSError:
                size_text = "—"
            cell = (name, str(path.parent), size_text)
            for column, text in enumerate(cell):
                item = QTableWidgetItem(text)
                item.setToolTip(str(path) if column < 2 else size_text)
                if column == 2:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                self.table.setItem(row, column, item)
        self.summary.setText(self.summary_text())
        self._update_hint()
        self.changed.emit()

    def _update_hint(self) -> None:
        if self._problems:
            text = "；".join(self._problems[:2])
            if len(self._problems) > 2:
                text += f" 等 {len(self._problems)} 项"
            set_hint(self._hint, text, "warn")
            return
        if not self._files:
            set_hint(
                self._hint, "支持一次拖入多个文件或文件夹，也可逐个添加", "hint"
            )
            return
        renamed = sum(
            1
            for path, name in zip(self._files, self._names)
            if name != path.name
        )
        if renamed:
            set_hint(
                self._hint,
                f"存在同名文件，已用父目录前缀区分（{renamed} 个）",
                "warn",
            )
        else:
            set_hint(self._hint, "按清单顺序处理，结果与图片按文件名对应", "hint")


def _same_file_path(left: Path, right: Path) -> bool:
    """按规范化绝对路径比较两个路径（Windows 下忽略大小写）。"""
    try:
        left_value = str(left.resolve(strict=False))
        right_value = str(right.resolve(strict=False))
    except OSError:
        left_value, right_value = str(left), str(right)
    return os.path.normcase(left_value) == os.path.normcase(right_value)


class MatRecordingList(QWidget):
    """MAT 录制清单：在后台线程读取名称与时长，只读展示。

    读取失败只影响清单，不阻塞界面；MAT 体积较大时也不会卡住主线程。
    """

    MAX_ROWS = 500

    _loaded = Signal(int, object)
    _failed = Signal(int, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._token = 0
        self._source: Path | None = None
        self._rows: list[tuple[str, float]] | None = None
        self._cached_names: list[str] | None = None
        self._loading = False
        self._loaded.connect(self._on_loaded)
        self._failed.connect(self._on_failed)

        self._table = QTableWidget(0, 2)
        self._table.setHorizontalHeaderLabels(["录制", "时长 (s)"])
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(
            METRICS["table_row_h"]
        )
        self._table.setShowGrid(False)
        self._table.setAlternatingRowColors(True)
        self._table.setWordWrap(False)
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        header = self._table.horizontalHeader()
        header.setFixedHeight(METRICS["table_head_h"])
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(1, 72)
        self._table.setFixedHeight(
            METRICS["table_head_h"] + METRICS["table_row_h"] * 3 + 4
        )

        self._hint = QLabel("选择 MAT 后在此列出其中的录制")
        self._hint.setObjectName("Hint")
        self._hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._table)
        layout.addWidget(self._hint)

    def set_path(self, path: str | Path) -> None:
        """按新路径重新读取；空串或无效路径时清空清单。"""
        text = str(path).strip()
        if not text:
            self._clear_source("选择 MAT 后在此列出其中的录制")
            return
        target = Path(text).expanduser()
        if not target.is_file():
            self._clear_source("MAT 文件不存在，无法读取录制清单")
            return
        if (
            self._source is not None
            and _same_file_path(self._source, target)
            and (self._loading or self._rows is not None)
        ):
            return
        self._token += 1
        self._source = target
        self._rows = None
        self._cached_names = None
        self._loading = True
        self._table.setRowCount(0)
        self._hint.setText("正在读取 MAT…")
        token = self._token
        # 用守护线程读文件，窗口关闭时不阻塞退出；结果用信号送回主线程。
        threading.Thread(
            target=self._load_in_thread,
            args=(str(target), token),
            daemon=True,
        ).start()

    def clear(self) -> None:
        """清空清单并作废进行中的读取。"""
        self._clear_source("选择 MAT 后在此列出其中的录制")

    def cached_filenames(self, mat_path: str | Path) -> list[str] | None:
        """后台已读完同一 MAT 时返回缓存文件名，否则返回 None。"""
        if self._source is None or self._cached_names is None:
            return None
        text = str(mat_path).strip()
        if not text or not _same_file_path(
            self._source, Path(text).expanduser()
        ):
            return None
        return list(self._cached_names)

    def remember_filenames(
        self, mat_path: str | Path, names: Sequence[str]
    ) -> None:
        """缓存同步回落读到的文件名，避免同一 MAT 被反复读取。"""
        if self._source is None:
            return
        text = str(mat_path).strip()
        if not text or not _same_file_path(
            self._source, Path(text).expanduser()
        ):
            return
        self._cached_names = [str(name) for name in names]

    def _load_in_thread(self, path: str, token: int) -> None:
        try:
            rows = load_session_summary(path)
        except Exception as exc:
            self._failed.emit(token, str(exc))
        else:
            self._loaded.emit(token, rows)

    def _on_loaded(self, token: int, rows: list) -> None:
        if token != self._token:
            return
        self._loading = False
        self._rows = rows
        self._cached_names = [str(name) for name, _seconds in rows]
        shown = rows[: self.MAX_ROWS]
        self._table.setRowCount(len(shown))
        for row, (name, seconds) in enumerate(shown):
            name_item = QTableWidgetItem(str(name))
            time_item = QTableWidgetItem(f"{seconds:.1f}")
            time_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self._table.setItem(row, 0, name_item)
            self._table.setItem(row, 1, time_item)
        if not rows:
            set_hint(self._hint, "MAT 中没有任何已分析录制", "warn")
        elif len(rows) > len(shown):
            set_hint(
                self._hint,
                f"共 {len(rows)} 个录制，仅显示前 {len(shown)} 个",
                "warn",
            )
        else:
            set_hint(
                self._hint, f"共 {len(rows)} 个录制，按 MAT 内顺序分析", "hint"
            )

    def _on_failed(self, token: int, message: str) -> None:
        if token != self._token:
            return
        self._loading = False
        self._rows = None
        self._cached_names = None
        self._table.setRowCount(0)
        set_hint(self._hint, f"无法读取 MAT：{message}", "error")

    def _clear_source(self, hint: str) -> None:
        self._token += 1
        self._source = None
        self._rows = None
        self._cached_names = None
        self._loading = False
        self._reset(hint)

    def _reset(self, hint: str) -> None:
        self._table.setRowCount(0)
        set_hint(self._hint, hint, "hint")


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


class ResultTable(QWidget):
    """只读结果表：行=文件，列=各时间段的 AUC / Mean / Peak / N。

    数据来自管线返回的内存矩阵，不读取 Excel。表头用两行文字表示
    「段名 + 指标」；未统计峰数量时不出现 N 列。整表可复制为制表符
    分隔文本，或导出带 BOM 的 CSV。
    """

    EMPTY_HINT = "运行完成后在此显示各时间段的 AUC、均值、峰值与峰数量"
    BASIC_METRICS = ("AUC", "Mean", "Peak")
    COUNT_METRIC = "N"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._headers: list[str] = []
        self._csv_headers: list[str] = []
        self._rows: list[list[str]] = []

        self._table = QTableWidget(0, 0)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(
            METRICS["table_row_h"]
        )
        self._table.setShowGrid(False)
        self._table.setAlternatingRowColors(True)
        self._table.setWordWrap(False)
        self._table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self._table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectItems
        )
        self._table.setHorizontalScrollMode(
            QAbstractItemView.ScrollMode.ScrollPerPixel
        )
        header = self._table.horizontalHeader()
        header.setFixedHeight(34)
        header.setHighlightSections(False)
        self._table.hide()

        self._hint = QLabel(self.EMPTY_HINT)
        self._hint.setObjectName("Hint")
        self._hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._hint)

        self.toolbar = self._build_toolbar()

    # ---- 工具条 ----
    def _build_toolbar(self) -> QWidget:
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._copy_button = text_button("复制")
        self._copy_button.setToolTip("把整张表复制为制表符分隔文本，可直接粘贴到 Excel")
        self._copy_button.setEnabled(False)
        self._copy_button.clicked.connect(self.copy_to_clipboard)

        self._export_button = text_button("导出 CSV")
        self._export_button.setToolTip("把结果表导出为 CSV 文件")
        self._export_button.setEnabled(False)
        self._export_button.clicked.connect(self.export_csv)

        layout.addWidget(self._copy_button)
        layout.addSpacing(4)
        layout.addWidget(self._export_button)
        return widget

    # ---- 数据 ----
    def set_result(
        self,
        filenames: Sequence[str],
        names: Sequence[str],
        auc: np.ndarray,
        mean: np.ndarray,
        peak: np.ndarray,
        peak_count: np.ndarray | None = None,
    ) -> None:
        """整体替换表格内容；peak_count 为 None 时不显示 N 列。"""
        if auc is None or mean is None or peak is None or not len(filenames):
            self.clear()
            return

        metrics = list(self.BASIC_METRICS)
        if peak_count is not None:
            metrics.append(self.COUNT_METRIC)

        headers = ["文件"]
        csv_headers = ["文件"]
        for name in names:
            for metric in metrics:
                headers.append(f"{name}\n{metric}")
                csv_headers.append(f"{name} · {metric}")

        rows: list[list[str]] = []
        for index, filename in enumerate(filenames):
            row = [str(filename)]
            for segment in range(len(names)):
                row.append(self._format_value(auc[index, segment]))
                row.append(self._format_value(mean[index, segment]))
                row.append(self._format_value(peak[index, segment]))
                if peak_count is not None:
                    row.append(self._format_count(peak_count[index, segment]))
            rows.append(row)

        self._headers = headers
        self._csv_headers = csv_headers
        self._rows = rows
        self._fill_table()
        self._hint.setText(
            f"{len(rows)} 个文件，{len(names)} 个时间段；数值与 Excel 一致"
        )
        self._copy_button.setEnabled(True)
        self._export_button.setEnabled(True)

    def clear(self) -> None:
        """清空表格并恢复占位提示。"""
        self._headers = []
        self._csv_headers = []
        self._rows = []
        self._table.clear()
        self._table.setRowCount(0)
        self._table.setColumnCount(0)
        self._table.hide()
        self._hint.setText(self.EMPTY_HINT)
        self._copy_button.setEnabled(False)
        self._export_button.setEnabled(False)

    def to_tsv(self) -> str:
        """返回制表符分隔的整表文本，用于复制。"""
        if not self._rows:
            return ""
        lines = ["\t".join(self._csv_headers)]
        lines.extend("\t".join(row) for row in self._rows)
        return "\n".join(lines)

    def copy_to_clipboard(self) -> None:
        text = self.to_tsv()
        if text:
            QApplication.clipboard().setText(text)

    def export_csv(self) -> None:
        if not self._rows:
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出结果表",
            str(Path.home() / "photokit_results.csv"),
            "CSV 文件 (*.csv)",
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(self._csv_headers)
            writer.writerows(self._rows)
        self._hint.setText(f"已导出：{path}")

    # ---- 内部 ----
    def _fill_table(self) -> None:
        self._table.clear()
        self._table.setColumnCount(len(self._headers))
        self._table.setRowCount(len(self._rows))
        self._table.setHorizontalHeaderLabels(self._headers)
        for row_index, row in enumerate(self._rows):
            for column, text in enumerate(row):
                item = QTableWidgetItem(text)
                if column == 0:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignLeft
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                else:
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight
                        | Qt.AlignmentFlag.AlignVCenter
                    )
                self._table.setItem(row_index, column, item)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(0, 160)
        for column in range(1, len(self._headers)):
            self._table.setColumnWidth(column, 78)
        self._table.show()

    @staticmethod
    def _format_value(value: float) -> str:
        if not np.isfinite(value):
            return ""
        return f"{value:.2f}"

    @staticmethod
    def _format_count(value: float) -> str:
        if not np.isfinite(value):
            return ""
        return str(int(round(value)))


__all__ = [
    "ElidedLabel",
    "block_button",
    "text_button",
    "FONT_FAMILIES",
    "FileRow",
    "InputSelector",
    "LogView",
    "MatRecordingList",
    "Panel",
    "PathEdit",
    "ResultTable",
    "SegmentTable",
    "field_label",
    "h_separator",
    "set_hint",
    "set_status_text",
    "unit_label",
]
