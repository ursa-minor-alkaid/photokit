# -*- coding: utf-8 -*-
"""图形界面主窗口。

窗口内不再放品牌标题条：应用名进原生标题栏，不随标签页变化；菜单栏
下面直接是两段处理的标签页，最底部是状态栏。第一段结束后会把生成的
MAT 自动填入第二段，「下一步」按钮同时切换标签页。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from photokit import __version__
from photokit.gui.panels import Stage1Panel, Stage2Panel
from photokit.gui.theme import METRICS, apply_theme

_APP_TITLE = "photokit 光纤光度法钙信号分析"

_HELP_TEXT = """两段流程：

① 预处理
   添加一个或多个 .ppd 文件，或整个文件夹 → 设置分析时长、降采样、平滑 →
   输出逐文件图片与一个 MAT 文件。
   MAT 与图片目录可分别指定；留空时沿用上次的输出位置。

② 分段 AUC
   选择上一步生成的 MAT → 在表格里编辑时间段（开始秒 / 结束秒 / 段名）→
   输出逐文件图片与 Excel。
   表格下方的「分析参数」控制平均值 / 峰值显示与峰数量阈值；
   输出面板分别指定 Excel、图片目录与图片格式。
   Excel 按指标分表：AUC、均值、峰值；勾选阈值后另加峰数量表。

快捷键：
   F5 / Ctrl+Enter    运行当前这一段
   Ctrl+O             添加当前这一段的输入（PPD 文件 / MAT）
   Ctrl+1 / Ctrl+2    切换标签页
   Ctrl+L             清空日志
   Insert             在时间段表格里添加一行
   Delete             在输入清单里移除选中文件

几点说明：
· 输入支持一次拖入多个文件或文件夹，清单可逐项移除或整体清空。
· 不同文件夹里出现同名 .ppd 时，结果与图片名会自动加父目录前缀。
· 参数会自动记住，下次打开沿用上次的设置。
· 输出文件已存在时，运行前会先确认是否覆盖。
· MAT 的 Params 字段与 Excel 的 Params 表记录本次运行参数，用于复现。
· 曲线与 AUC 指标的颜色可在右侧「颜色配置」中修改，提供预设色板、
  可视化色盘与手动输入三种方式；颜色立即作用于预览，导出图片在下次
  运行时按当前颜色生成。
· 「设置 → 刷新窗口」会重新应用界面样式并重绘全部面板，用于恢复
  偶发的显示残留。
· 「设置 → 重载程序」会重新读取已保存的配置并刷新界面状态，内存中的
  分析结果、输出目录与日志保持不变。
· 「设置 → 退出」与原来的退出行为一致，运行中的任务会先请求停止。
"""


class MainWindow(QMainWindow):
    """两段处理的标签页窗口。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(940, 600)
        self._resize_to_screen()
        self.setWindowTitle(_APP_TITLE)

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
        layout.addWidget(self.tabs)

        self.setCentralWidget(central)
        self._build_menu()
        self._build_status_bar()
        self._build_shortcuts()
        self._connect()

    # ------------------------------------------------------------------
    # 界面
    # ------------------------------------------------------------------
    def _resize_to_screen(self) -> None:
        """初始尺寸不超过屏幕可用区域，避免小屏上窗口右侧被裁掉。"""
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1340, 940)
            return
        available = screen.availableGeometry()
        width = min(1340, max(940, available.width() - 24))
        height = min(940, max(600, available.height() - 48))
        self.resize(width, height)

    def _build_menu(self) -> None:
        self.menuBar().setFixedHeight(24)

        file_menu = self.menuBar().addMenu("文件(&F)")
        self._pick_action = QAction("选择数据…", self)
        self._pick_action.setShortcut(QKeySequence("Ctrl+O"))
        self._pick_action.triggered.connect(self._pick_current)
        file_menu.addAction(self._pick_action)

        settings_menu = self.menuBar().addMenu("设置(&S)")
        self._refresh_action = QAction("刷新窗口", self)
        self._refresh_action.setStatusTip("重新应用界面样式并重绘窗口")
        self._refresh_action.triggered.connect(self._refresh_window)
        settings_menu.addAction(self._refresh_action)

        self._reload_action = QAction("重载程序", self)
        self._reload_action.setStatusTip("重新读取已保存的配置并刷新界面状态")
        self._reload_action.triggered.connect(self._reload_program)
        settings_menu.addAction(self._reload_action)

        settings_menu.addSeparator()
        self._quit_action = QAction("退出", self)
        self._quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        self._quit_action.triggered.connect(self.close)
        settings_menu.addAction(self._quit_action)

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

    def _refresh_window(self) -> None:
        """重新应用主题、重算布局并整体重绘，用于恢复显示残留。"""
        app = QApplication.instance()
        if app is not None:
            apply_theme(app)
        # 样式表重新应用后逐个控件重新抛光，尺寸与字体才会全部刷新。
        for widget in self.findChildren(QWidget):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
            widget.updateGeometry()
        central = self.centralWidget()
        if central is not None and central.layout() is not None:
            central.layout().activate()
        self.stage1_panel.refresh_view()
        self.stage2_panel.refresh_view()
        self.update()
        self.repaint()
        self.statusBar().showMessage("窗口已刷新", 3000)

    def _reload_program(self) -> None:
        """重新加载两段的配置与界面状态，保留结果、输出目录与日志。"""
        try:
            self.stage1_panel.reload_settings()
            self.stage2_panel.reload_settings()
        except Exception as exc:
            self.statusBar().showMessage("重载失败", 5000)
            QMessageBox.critical(
                self, "重载失败", f"程序配置重载失败：\n{exc}"
            )
            return
        self._refresh_window()
        self.statusBar().showMessage(
            "程序已重载，配置与界面状态已重新加载", 5000
        )

    def _on_tab_changed(self, index: int) -> None:
        self._pick_action.setText(
            "添加 PPD 文件…" if index == 0 else "打开 MAT 文件…"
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
            "结果参数与配色全部开放，线宽与版式统一固定。",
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
