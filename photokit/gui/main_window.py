# -*- coding: utf-8 -*-
"""图形界面主窗口。

窗口内不再放品牌标题条：应用名进原生标题栏，并随标签页变化；菜单栏
下面直接是两段处理的标签页，最底部是状态栏。第一段结束后会把生成的
MAT 自动填入第二段，「下一步」按钮同时切换标签页。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from photokit import __version__
from photokit.gui.panels import Stage1Panel, Stage2Panel
from photokit.gui.theme import METRICS

_APP_TITLE = "photokit 光纤光度法钙信号分析"

_HELP_TEXT = """两段流程：

① 预处理
   选择存放 .ppd 文件的文件夹 → 设置分析时长、降采样、平滑 →
   输出 Figures_Preprocessing/ 图片与一个 MAT 文件。

② 分段 AUC
   选择上一步生成的 MAT → 在表格里编辑时间段（开始秒 / 结束秒 / 段名）→
   输出 Figures_AUC_Analysis/ 图片、汇总柱状图与 Excel。

快捷键：
   F5 / Ctrl+Enter    运行当前这一段
   Ctrl+O             选择当前这一段的输入（文件夹 / MAT）
   Ctrl+1 / Ctrl+2    切换标签页
   Ctrl+L             清空日志
   Insert             在时间段表格里添加一行

几点说明：
· 路径框支持把文件夹或文件直接拖进来。
· 参数会自动记住，下次打开沿用上次的设置。
· MAT 的 Params 字段与 Excel 的 Params 表记录本次运行参数，用于复现。
· 图片样式统一固定，不提供调节：样式不属于分析结果。
"""


class MainWindow(QMainWindow):
    """两段处理的标签页窗口。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.resize(1340, 940)
        self.setMinimumSize(1120, 720)
        self._apply_title(0)

        central = QWidget()
        central.setObjectName("RootPage")
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.stage1_panel = Stage1Panel()
        self.stage2_panel = Stage2Panel()
        self.tabs.addTab(self.stage1_panel, "预处理")
        self.tabs.addTab(self.stage2_panel, "分段 AUC")
        self.tabs.tabBar().setFixedHeight(METRICS["tab_h"] + 1)
        layout.addWidget(self.tabs)

        self.setCentralWidget(central)
        self._build_menu()
        self._build_status_bar()
        self._build_shortcuts()
        self._connect()

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _build_menu(self) -> None:
        self.menuBar().setFixedHeight(24)

        file_menu = self.menuBar().addMenu("文件(&F)")
        self._pick_action = QAction("选择数据…", self)
        self._pick_action.setShortcut(QKeySequence("Ctrl+O"))
        self._pick_action.triggered.connect(self._pick_current)
        file_menu.addAction(self._pick_action)
        file_menu.addSeparator()
        quit_action = QAction("退出", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        help_menu = self.menuBar().addMenu("帮助(&H)")
        help_action = QAction("使用说明", self)
        help_action.setShortcut(QKeySequence("F1"))
        help_action.triggered.connect(self._show_help)
        help_menu.addAction(help_action)
        about_action = QAction("关于", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    def _build_status_bar(self) -> None:
        status = self.statusBar()
        status.setFixedHeight(METRICS["status_h"])
        status.showMessage("就绪")
        version = QLabel(f"v{__version__}")
        version.setObjectName("PanelMeta")
        status.addPermanentWidget(version)
        status.setSizeGripEnabled(False)

    def _build_shortcuts(self) -> None:
        self._shortcuts: list[QShortcut] = []
        for sequence in ("F5", "Ctrl+Return", "Ctrl+Enter"):
            self._bind(sequence, self._run_current)
        self._bind("Ctrl+1", lambda: self.tabs.setCurrentIndex(0))
        self._bind("Ctrl+2", lambda: self.tabs.setCurrentIndex(1))
        self._bind("Ctrl+L", lambda: self._current_panel().clear_log())

    def _bind(self, sequence: str, slot) -> None:
        # 必须留住 Python 引用，否则 QShortcut 会被回收，快捷键静默失效
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.activated.connect(slot)
        self._shortcuts.append(shortcut)

    def _connect(self) -> None:
        # 两段共用 Matplotlib 的全局状态，任一时刻只允许一段运行
        self.stage1_panel.busy_changed.connect(self.stage2_panel.set_locked)
        self.stage2_panel.busy_changed.connect(self.stage1_panel.set_locked)
        self.stage1_panel.busy_changed.connect(
            lambda busy: self._on_busy("预处理", busy)
        )
        self.stage2_panel.busy_changed.connect(
            lambda busy: self._on_busy("分段分析", busy)
        )
        self.stage1_panel.completed.connect(self._on_stage1_completed)
        self.stage2_panel.completed.connect(self._on_stage2_completed)
        self.stage1_panel.next_stage_requested.connect(
            lambda: self.tabs.setCurrentIndex(1)
        )
        self.tabs.currentChanged.connect(self._on_tab_changed)

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def _current_panel(self):
        return self.stage1_panel if self.tabs.currentIndex() == 0 else self.stage2_panel

    def _run_current(self) -> None:
        self._current_panel().trigger_run()

    def _pick_current(self) -> None:
        self._current_panel().pick_input()

    def _apply_title(self, index: int) -> None:
        stage = "预处理" if index == 0 else "分段 AUC"
        self.setWindowTitle(f"{_APP_TITLE} — {stage}")

    def _on_tab_changed(self, index: int) -> None:
        self._apply_title(index)
        self._pick_action.setText(
            "选择 PPD 数据文件夹…" if index == 0 else "打开 MAT 文件…"
        )

    def _on_busy(self, stage: str, busy: bool) -> None:
        if busy:
            self.statusBar().showMessage(f"{stage}中…")
        elif self.statusBar().currentMessage().startswith(f"{stage}中"):
            self.statusBar().showMessage("就绪", 4000)

    def _on_stage1_completed(self, result: dict) -> None:
        """未取消时把 MAT 填入第二段；取消时不覆盖已有输入。"""
        if result.get("cancelled"):
            return
        mat_file = result.get("mat_file")
        figures = result.get("figures") or []
        if mat_file and Path(mat_file).is_file():
            self.stage2_panel.set_mat_file(mat_file)
            self.statusBar().showMessage(
                f"已写入 {Path(mat_file).name} 与 {len(figures)} 个图，MAT 已填入第二段",
                15000,
            )

    def _on_stage2_completed(self, result: dict) -> None:
        if result.get("cancelled"):
            return
        excel = result.get("excel")
        figures = result.get("figures") or []
        if excel:
            self.statusBar().showMessage(
                f"已写入 {Path(excel).name} 与 {len(figures)} 个图", 15000
            )

    def _show_help(self) -> None:
        QMessageBox.information(self, "使用说明", _HELP_TEXT)

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "关于",
            f"{_APP_TITLE}\n"
            f"版本 {__version__}\n\n"
            "两段式流程：PPD 预处理 → 分段 AUC，\n"
            "结果参数全部开放，绘图样式统一固定。",
        )

    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:
        """先请求两段任务停止；任一线程未退出时阻止窗口关闭。"""
        stopped = self.stage1_panel.shutdown()
        stopped = self.stage2_panel.shutdown() and stopped
        if not stopped:
            QMessageBox.warning(
                self,
                "任务未结束",
                "后台任务仍在运行，请稍后再关闭窗口。",
            )
            event.ignore()
            return
        event.accept()
