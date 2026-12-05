# -*- coding: utf-8 -*-
"""图形界面主题：色板、字号、密度与 QSS 样式表。

设计取向是「仪器面板」：灰阶承担结构，颜色只标注数据与状态。整体配色
为莫兰迪绿系——低饱和灰绿作为界面基色，深鼠尾草绿只留给唯一的主操作、
焦点与选中态，避免大面积上色带来的廉价感。

尺寸常量集中在 `METRICS` 里，面板代码只引用常量，避免色值与高度漂移。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# 语义色板：日志着色等代码使用；QSS 里写字面值
COLORS = {
    "window": "#E7E9E5",
    "panel": "#FFFFFF",
    "chrome": "#F1F3EF",
    "panel_head_top": "#F2F4F0",
    "panel_head_bottom": "#ECEFEA",
    "border": "#C6CBC3",
    "control_border": "#B4BAB2",
    "divider": "#E0E4DE",
    "text": "#26282B",
    "number": "#1B2620",
    "secondary": "#5A6058",
    "muted": "#6B7168",
    "placeholder": "#A7ADA5",
    "disabled_text": "#A7ADA5",
    "disabled_bg": "#EFF1ED",
    "accent": "#55745B",
    "accent_hover": "#4A6751",
    "accent_pressed": "#3F5845",
    "selection_bg": "#DCE6D8",
    "success": "#3F7D4E",
    "warning": "#A9640A",
    "danger": "#A6403A",
    "log_bg": "#FAFBF9",
    "log_text": "#33383D",
    "log_time": "#8A908A",
    "error_bg": "#F7EEED",
    "success_bg": "#EDF2EE",
    "warn_bg": "#F4EFE8",
}

# 尺寸常量（px）
METRICS = {
    "window_margin": 8,
    "panel_head_h": 28,
    "btn_in_head_h": 22,
    "ctrl_h": 24,
    "btn_h": 24,
    "btn_primary_h": 28,
    "table_row_h": 22,
    "table_head_h": 22,
    "left_width": 440,
    "toolbar_h": 48,
    "status_h": 24,
    "label_w": 84,
    "unit_w": 20,
    "swatch_w": 22,
    "swatch_h": 18,
    "color_edit_w": 92,
}

FONT_FAMILIES = ["Segoe UI", "Microsoft YaHei UI", "PingFang SC"]
MONO_FAMILIES = ["Consolas", "Cascadia Mono", "Microsoft YaHei UI"]
BASE_POINT_SIZE = 9  # 9pt ≈ 12px @96DPI

STYLESHEET = """
/* ---------- 基础 ---------- */
QWidget {
    color: #26282B;
    font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
    font-size: 12px;
}
QMainWindow, QWidget#RootPage, QTabWidget::pane, QScrollArea, QWidget#LeftColumn {
    background: #E7E9E5;
}

/* ---------- 面板 ---------- */
QFrame#Panel {
    background: #FFFFFF;
    border: 1px solid #C6CBC3;
    border-radius: 0;
}
QFrame#PanelHeader {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #F2F4F0, stop:1 #ECEFEA);
    border: none;
    border-bottom: 1px solid #D4D8D1;
}
QWidget#PanelBody { background: #FFFFFF; }
QLabel#PanelTitle { font-size: 12px; font-weight: 600; color: #26282B; }
QLabel#PanelMeta { font-size: 11px; color: #5A6058; }
QLabel#Caption { font-size: 11px; color: #5A6058; }
QLabel#FieldLabel { font-size: 12px; color: #5A6058; }
QLabel#SectionLabel { font-size: 11px; font-weight: 600; color: #4A4F48; }
QLabel#Unit { font-size: 11px; color: #6B7168; }
QLabel#Hint { font-size: 11px; color: #6B7168; }
QLabel#HintOk { font-size: 11px; color: #3F7D4E; }
QLabel#HintWarn { font-size: 11px; color: #A9640A; }
QLabel#HintError { font-size: 11px; color: #A6403A; }
QLabel#Status { font-size: 11px; color: #5A6058; }
QLabel#StatusOk { font-size: 11px; color: #3F7D4E; }
QLabel#StatusWarn { font-size: 11px; color: #A9640A; }
QLabel#StatusError { font-size: 11px; color: #A6403A; }

/* ---------- 按钮 ---------- */
QPushButton {
    background: #FFFFFF;
    border: 1px solid #B4BAB2;
    border-radius: 2px;
    padding: 0 12px;
    color: #26282B;
}
QPushButton:hover { background: #F3F5F1; border-color: #8B948A; }
QPushButton:pressed { background: #E7EBE4; }
QPushButton:disabled {
    background: #EFF1ED;
    border-color: #D4D8D1;
    color: #A7ADA5;
}
QPushButton#Primary {
    background: #55745B;
    border: 1px solid #55745B;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#Primary:hover { background: #4A6751; border-color: #4A6751; }
QPushButton#Primary:pressed { background: #3F5845; border-color: #3F5845; }
QPushButton#Primary:disabled {
    background: #DDE4DA;
    border-color: #D4D8D1;
    color: #A7ADA5;
}
QPushButton#TextButton {
    background: transparent;
    border: none;
    padding: 0 5px;
    color: #55745B;
}
QPushButton#TextButton:hover { color: #4A6751; background: #E3E9DF; }
QPushButton#TextButton:disabled { color: #A7ADA5; }
QPushButton#IconButton {
    background: transparent;
    border: 1px solid transparent;
    padding: 0;
    color: #5A6058;
}
QPushButton#IconButton:hover { background: #E9ECE6; border-color: #C6CBC3; }

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: #FFFFFF;
    border: 1px solid #B4BAB2;
    border-radius: 2px;
    padding: 0 6px;
    selection-background-color: #55745B;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #55745B;
    background: #FBFCFA;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background: #F4F6F2;
    border-color: #D4D8D1;
    color: #5A6058;
}
QLineEdit[readOnly="true"] { background: #F4F6F2; }
QSpinBox, QDoubleSpinBox {
    font-family: "Consolas", "Microsoft YaHei UI";
    font-weight: 500;
    color: #1B2620;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 16px;
    background: #EEF1EB;
    border-left: 1px solid #E0E4DE;
    border-top-right-radius: 1px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 16px;
    background: #EEF1EB;
    border-left: 1px solid #E0E4DE;
    border-bottom-right-radius: 1px;
}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background: #E1E6DD;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("__ARROW_UP__");
    width: 8px;
    height: 5px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("__ARROW_DOWN__");
    width: 8px;
    height: 5px;
}
QComboBox { padding-right: 22px; }
QComboBox::drop-down {
    subcontrol-origin: border;
    subcontrol-position: center right;
    width: 20px;
    background: #F5F7F3;
    border-left: 1px solid #E0E4DE;
    border-top-right-radius: 1px;
    border-bottom-right-radius: 1px;
}
QComboBox::down-arrow {
    image: url("__ARROW_DOWN__");
    width: 8px;
    height: 5px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #B4BAB2;
    border-radius: 0;
    padding: 0;
    outline: none;
    selection-background-color: #DCE6D8;
    selection-color: #1B2620;
}
QComboBox QAbstractItemView::item { min-height: 22px; padding: 0 6px; }
QCheckBox { spacing: 6px; color: #26282B; }
QCheckBox::indicator { width: 13px; height: 13px; }

/* ---------- 滑块 ---------- */
QSlider::groove:horizontal {
    height: 4px;
    background: #E1E5DE;
    border: none;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #8AA38C;
    border-radius: 2px;
}
QSlider::sub-page:horizontal:disabled { background: #E1E5DE; }
QSlider::handle:horizontal {
    width: 11px;
    margin: -5px 0;
    background: #55745B;
    border: 1px solid #4A6751;
    border-radius: 5px;
}
QSlider::handle:horizontal:hover { background: #4A6751; }
QSlider::handle:horizontal:pressed { background: #3F5845; }
QSlider::handle:horizontal:disabled {
    background: #CDD2CA;
    border-color: #B4BAB2;
}

/* ---------- 颜色配置 ---------- */
QPushButton#ColorPreset {
    border: 1px solid #D4D8D1;
    border-radius: 2px;
    padding: 0;
}
QPushButton#ColorPreset:hover { border-color: #55745B; }
QPushButton#ColorPreset[current="true"] { border: 2px solid #55745B; }
QLineEdit[invalid="true"] { border-color: #A6403A; background: #F7EEED; }

/* ---------- 表格 ---------- */
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #FAFBF9;
    border: 1px solid #C6CBC3;
    gridline-color: #E6EAE3;
    selection-background-color: #DCE6D8;
    selection-color: #1B2620;
}
QTableWidget::item { padding: 0 6px; }
QHeaderView::section {
    background: #EEF1EB;
    color: #4A4F48;
    font-size: 11px;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid #C6CBC3;
    padding: 0 6px;
}
QTableWidget QTableCornerButton::section { background: #EEF1EB; border: none; }

/* ---------- 标签页 ---------- */
QTabWidget::pane {
    border: none;
    border-top: 1px solid #D4D8D1;
}
QTabBar { background: #E7E9E5; }
QTabBar::tab {
    background: transparent;
    color: #5A6058;
    font-size: 13px;
    padding: 10px 24px;
    border: none;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #26282B;
    border-bottom: 2px solid #55745B;
}
QTabBar::tab:hover:!selected { color: #26282B; }

/* ---------- 进度条 ---------- */
QProgressBar {
    background: #ECEFE9;
    border: 1px solid #C6CBC3;
    border-radius: 0;
    text-align: center;
}
QProgressBar::chunk { background: #55745B; }
QProgressBar[state="done"]::chunk { background: #3F7D4E; }
QProgressBar[state="warn"]::chunk { background: #A9640A; }
QProgressBar[state="error"]::chunk { background: #A6403A; }

/* ---------- 日志 ---------- */
QTextEdit#Log {
    background: #FAFBF9;
    border: 1px solid #C6CBC3;
    border-radius: 0;
    color: #33383D;
    font-family: "Consolas", "Cascadia Mono", "Microsoft YaHei UI", monospace;
    font-size: 11px;
    selection-background-color: #DCE6D8;
    selection-color: #1B2620;
}

/* ---------- 滚动条 ---------- */
QScrollArea { border: none; }
QScrollBar:vertical { background: #EEF1EB; width: 12px; margin: 0; border: none; }
QScrollBar::handle:vertical {
    background: #B4BAB2;
    min-height: 24px;
    border-radius: 2px;
    margin: 0;
}
QScrollBar::handle:vertical:hover { background: #8B948A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: #EEF1EB; height: 12px; margin: 0; border: none; }
QScrollBar::handle:horizontal {
    background: #B4BAB2;
    min-width: 24px;
    border-radius: 2px;
}
QScrollBar::handle:horizontal:hover { background: #8B948A; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

/* ---------- 底部工具条 ---------- */
QWidget#RunBar {
    background: #F1F3EF;
    border: none;
    border-top: 1px solid #D4D8D1;
}

/* ---------- 分割条 ---------- */
QSplitter::handle { background: transparent; }
QSplitter::handle:horizontal { width: 6px; }
QSplitter::handle:vertical { height: 6px; }
QSplitter::handle:hover { background: #C6CBC3; }

/* ---------- 菜单与状态栏 ---------- */
QMenuBar {
    background: #F1F3EF;
    border-bottom: 1px solid #D4D8D1;
}
QMenuBar::item { background: transparent; padding: 2px 10px; }
QMenuBar::item:selected { background: #DCE6D8; color: #1B2620; }
QMenu {
    background: #FFFFFF;
    border: 1px solid #C6CBC3;
    padding: 2px;
}
QMenu::item { padding: 4px 24px 4px 16px; }
QMenu::item:selected { background: #DCE6D8; color: #1B2620; }
QMenu::separator { height: 1px; background: #E0E4DE; margin: 2px 8px; }
QStatusBar {
    background: #ECEFEA;
    border-top: 1px solid #C6CBC3;
    color: #5A6058;
    font-size: 11px;
}
QStatusBar::item { border: none; }
QToolTip {
    background: #26282B;
    color: #F5F7F3;
    border: 1px solid #1B2620;
    padding: 3px 6px;
    font-size: 11px;
}
"""

_ASSETS = Path(__file__).resolve().with_name("assets")
STYLESHEET = (
    STYLESHEET.replace("__ARROW_UP__", (_ASSETS / "arrow_up.png").as_posix())
    .replace("__ARROW_DOWN__", (_ASSETS / "arrow_down.png").as_posix())
)


def apply_theme(app: QApplication) -> None:
    """给应用套上统一主题。

    Args:
        app: 已创建的 QApplication 实例。
    """
    app.setStyle("Fusion")

    font = QFont(FONT_FAMILIES[0], BASE_POINT_SIZE)
    font.setFamilies(FONT_FAMILIES)
    app.setFont(font)

    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(COLORS["window"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(COLORS["panel"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#FAFBF9"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(COLORS["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["selection_bg"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(COLORS["number"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["placeholder"]))
    app.setPalette(palette)

    app.setStyleSheet(STYLESHEET)
