# -*- coding: utf-8 -*-
"""颜色配置控件。

每个可配置项一行，三种设置方式并列：

    名称  色块  预设  色盘  #RRGGBB

预设打开色板菜单（色块网格），色盘打开系统取色对话框，输入框接受
``#RGB`` / ``#RRGGBB`` / 颜色名。任何来源的取值都会先经过
`photokit.utils.colors.normalize_color`，非法值不会外泄到绘图层。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Sequence

from PySide6.QtCore import QPoint, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QColorDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from photokit.config.defaults import PRESET_COLORS
from photokit.gui.theme import COLORS, METRICS, MONO_FAMILIES
from photokit.gui.widgets import ElidedLabel, h_separator, text_button
from photokit.utils.colors import normalize_color, normalize_color_list

_PRESET_COLUMNS = 8


class ColorSwatch(QLabel):
    """只读色块：自绘 1px 描边，不依赖样式表。"""

    def __init__(self, color: str = "#000000", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(METRICS["swatch_w"], METRICS["swatch_h"])
        self._color = color
        self.setToolTip(color)

    def set_color(self, color: str) -> None:
        """更新色块与悬停提示。"""
        self._color = color
        self.setToolTip(color)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.fillRect(rect, QColor(self._color))
        painter.setPen(QColor(COLORS["control_border"]))
        painter.drawRect(rect)
        painter.end()


class ColorField(QWidget):
    """单行颜色配置：色块 + 预设菜单 + 取色对话框 + 手动输入。"""

    changed = Signal(str)  # 规范化后的 #RRGGBB，仅在取值真正变化时发出

    def __init__(
        self,
        label: str,
        value: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._value = normalize_color(value) or "#000000"
        self._menu: QMenu | None = None

        self._name = ElidedLabel(label)
        self._name.setObjectName("FieldLabel")
        self._name.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )

        self._swatch = ColorSwatch(self._value)

        self._preset_button = text_button("预设")
        self._preset_button.setToolTip("从预设色板中选择")
        self._dialog_button = text_button("色盘")
        self._dialog_button.setToolTip("打开可视化色盘自由取色")

        self._edit = QLineEdit(self._value)
        self._edit.setFixedWidth(METRICS["color_edit_w"])
        self._edit.setFixedHeight(METRICS["ctrl_h"])
        font = QFont(MONO_FAMILIES[0])
        font.setFamilies(MONO_FAMILIES)
        font.setPixelSize(11)
        self._edit.setFont(font)
        self._edit.setToolTip("手动输入颜色值：#RGB、#RRGGBB 或颜色名")

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self._name, 1)
        row.addWidget(self._swatch)
        row.addWidget(self._preset_button)
        row.addWidget(self._dialog_button)
        row.addWidget(self._edit)

        self._preset_button.clicked.connect(self._open_presets)
        self._dialog_button.clicked.connect(self._open_dialog)
        self._edit.textEdited.connect(self._on_text_edited)
        self._edit.editingFinished.connect(self._on_editing_finished)

    # ---- 取值 ----
    def value(self) -> str:
        """当前颜色，始终是 ``#RRGGBB``。"""
        return self._value

    def set_label(self, text: str) -> None:
        """更新显示名，用于分段数量变化后的动态行。"""
        self._name.setText(text)

    def set_value(self, color: str, *, emit: bool = False) -> None:
        """写入颜色；emit=False 用于批量恢复，不触发重绘。"""
        normalized = normalize_color(color) or self._value
        changed = normalized != self._value
        self._value = normalized
        self._swatch.set_color(normalized)
        self._set_invalid(False)
        self._edit.blockSignals(True)
        self._edit.setText(normalized)
        self._edit.blockSignals(False)
        if emit and changed:
            self.changed.emit(normalized)

    # ---- 交互 ----
    def _open_presets(self) -> None:
        """弹出预设色板；色块按钮点击后立即生效并关闭菜单。"""
        menu = QMenu(self)  # 挂在字段上，避免被垃圾回收
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(8, 8, 8, 8)
        grid.setSpacing(4)
        for index, (name, color) in enumerate(PRESET_COLORS):
            button = QPushButton()
            button.setObjectName("ColorPreset")
            button.setFixedSize(METRICS["swatch_w"] + 6, METRICS["swatch_h"] + 6)
            button.setStyleSheet(f"background: {color};")
            button.setToolTip(f"{name}  {color}")
            button.setProperty("current", color == self._value)
            button.clicked.connect(
                lambda _checked=False, picked=color: self._pick_from_menu(picked)
            )
            grid.addWidget(button, index // _PRESET_COLUMNS, index % _PRESET_COLUMNS)
        action = QWidgetAction(menu)
        action.setDefaultWidget(container)
        menu.addAction(action)
        self._menu = menu
        menu.exec(
            self._preset_button.mapToGlobal(
                QPoint(0, self._preset_button.height() + 2)
            )
        )

    def _pick_from_menu(self, color: str) -> None:
        if self._menu is not None:
            self._menu.close()
        self.set_value(color, emit=True)

    def _open_dialog(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._value), self, "选择颜色")
        if chosen.isValid():  # 取消时 isValid() 为 False
            self.set_value(chosen.name(), emit=True)

    def _on_text_edited(self, text: str) -> None:
        """输入过程中：合法即生效，不合法只标红，不改动当前颜色。"""
        normalized = normalize_color(text)
        if normalized is None:
            self._set_invalid(True)
            return
        self._set_invalid(False)
        if normalized == self._value:
            return
        self._value = normalized
        self._swatch.set_color(normalized)
        self.changed.emit(normalized)

    def _on_editing_finished(self) -> None:
        """失焦或回车时把输入框收敛到合法值，非法输入静默回滚。"""
        normalized = normalize_color(self._edit.text())
        if normalized is None:
            self.set_value(self._value)
            return
        self.set_value(normalized, emit=True)

    def _set_invalid(self, invalid: bool) -> None:
        if bool(self._edit.property("invalid")) == invalid:
            return
        self._edit.setProperty("invalid", invalid)
        self._edit.style().unpolish(self._edit)
        self._edit.style().polish(self._edit)


@dataclass(frozen=True)
class ColorGroup:
    """一组颜色项。

    ``dynamic`` 为 True 时行数随分段数量变化，取值以列表形式保存在
    ``key`` 下；其余组每行对应一个固定的 ``keys`` 项。
    """

    key: str
    title: str
    labels: tuple[str, ...] = ()
    keys: tuple[str, ...] = ()
    defaults: tuple[str, ...] = ()
    dynamic: bool = False


class ColorConfigPanel(QWidget):
    """颜色配置区：分组列出全部可配置项，统一发一个 changed 信号。"""

    changed = Signal()

    def __init__(
        self,
        groups: Sequence[ColorGroup],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._groups = tuple(groups)
        self._values: dict[str, str] = {}
        self._fields: dict[str, ColorField] = {}
        self._defaults: dict[str, str] = {}
        self._lists: dict[str, list[str]] = {}
        self._list_fields: dict[str, list[ColorField]] = {}
        self._list_layouts: dict[str, QVBoxLayout] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        for index, group in enumerate(self._groups):
            if index:
                layout.addWidget(h_separator())
            title = QLabel(group.title)
            title.setObjectName("SectionLabel")
            layout.addWidget(title)
            if group.dynamic:
                self._lists[group.key] = list(group.defaults)
                self._list_fields[group.key] = []
                container = QWidget()
                inner = QVBoxLayout(container)
                inner.setContentsMargins(0, 0, 0, 0)
                inner.setSpacing(4)
                self._list_layouts[group.key] = inner
                layout.addWidget(container)
                continue
            for key, label, default in zip(
                group.keys, group.labels, group.defaults
            ):
                field = ColorField(label, default)
                field.changed.connect(
                    lambda color, name=key: self._on_scalar_changed(name, color)
                )
                self._fields[key] = field
                self._defaults[key] = default
                self._values[key] = field.value()
                layout.addWidget(field)

        layout.addStretch(1)
        hint = QLabel("颜色立即作用于预览；导出图片在下次运行时按当前颜色生成")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

    # ---- 取值 ----
    def values(self) -> dict[str, str]:
        """全部标量项的颜色，键即绘图层使用的颜色名。"""
        return dict(self._values)

    def list_values(self, key: str) -> list[str]:
        """按段颜色列表；行数变化时保留历史取值。"""
        return list(self._lists.get(key, ()))

    def payload(self) -> dict[str, object]:
        """可 JSON 序列化的完整配置，用于 QSettings 持久化。"""
        data: dict[str, object] = {"values": dict(self._values)}
        for key, colors in self._lists.items():
            data[key] = list(colors)
        return data

    # ---- 写入 ----
    def apply_payload(self, payload: Mapping[str, object] | None) -> None:
        """恢复配置；缺失或非法项回落默认值，批量写入不触发重绘。"""
        source: Mapping[str, object] = payload if isinstance(payload, Mapping) else {}
        raw_values = source.get("values")
        values: Mapping[str, object] = (
            raw_values if isinstance(raw_values, Mapping) else {}
        )
        for key, field in self._fields.items():
            field.set_value(normalize_color(values.get(key)) or self._defaults[key])
            self._values[key] = field.value()

        for group in self._groups:
            if not group.dynamic or not group.defaults:
                continue
            colors = normalize_color_list(source.get(group.key), group.defaults)
            self._lists[group.key] = colors
            for index, field in enumerate(self._list_fields[group.key]):
                field.set_value(colors[index % len(colors)])

    def set_list_labels(self, key: str, labels: Sequence[str]) -> None:
        """同步动态组的行数与显示名，保留已有颜色。"""
        group = next((item for item in self._groups if item.key == key), None)
        if group is None or not group.dynamic or not group.defaults:
            return
        fields = self._list_fields[key]
        layout = self._list_layouts[key]
        colors = self._lists[key]
        defaults = group.defaults

        while len(colors) < max(len(labels), len(fields)):
            colors.append(defaults[len(colors) % len(defaults)])
        while len(fields) < len(labels):
            index = len(fields)
            field = ColorField(labels[index], colors[index])
            field.changed.connect(
                lambda color, name=key, position=index: self._on_list_changed(
                    name, position, color
                )
            )
            fields.append(field)
            layout.addWidget(field)
        while len(fields) > len(labels):
            field = fields.pop()
            layout.removeWidget(field)
            field.setParent(None)
            field.deleteLater()
        for field, label in zip(fields, labels):
            field.set_label(label)

    def reset_defaults(self) -> None:
        """恢复全部默认颜色，只发一次 changed。"""
        for group in self._groups:
            if group.dynamic:
                if not group.defaults:
                    continue
                self._lists[group.key] = list(group.defaults)
                for index, field in enumerate(self._list_fields[group.key]):
                    field.set_value(
                        self._lists[group.key][index % len(group.defaults)]
                    )
                continue
            for key, default in zip(group.keys, group.defaults):
                field = self._fields.get(key)
                if field is None:
                    continue
                field.set_value(default)
                self._values[key] = field.value()
        self.changed.emit()

    # ---- 内部 ----
    def _on_scalar_changed(self, key: str, color: str) -> None:
        if self._values.get(key) == color:
            return
        self._values[key] = color
        self.changed.emit()

    def _on_list_changed(self, key: str, index: int, color: str) -> None:
        colors = self._lists[key]
        if index < len(colors) and colors[index] == color:
            return
        while len(colors) <= index:
            colors.append(color)
        colors[index] = color
        self.changed.emit()


__all__ = ["ColorConfigPanel", "ColorField", "ColorGroup", "ColorSwatch"]
