# -*- coding: utf-8 -*-
"""后台任务执行。

处理管线是同步函数，直接放在界面线程会阻塞窗口。本模块用 QThread
承载管线调用，任务完成后通过信号把结果或异常送回主线程。
"""

from __future__ import annotations

import threading
from typing import Callable

from PySide6.QtCore import QObject, QThread, Signal, Slot

from photokit.gui.reporting import QtReporter

Task = Callable[[], dict]


class PipelineWorker(QObject):
    """在工作线程中执行一次管线调用。"""

    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, task: Task) -> None:
        super().__init__()
        self._task = task

    @Slot()
    def run(self) -> None:
        """执行同步管线，并把返回值或异常转成跨线程信号。"""
        try:
            result = self._task()
        except Exception as exc:  # 管线对外抛出的错误统一在此转成信号
            self.failed.emit(f"错误: {exc}")
        else:
            self.finished.emit(result)


class TaskRunner(QObject):
    """管理工作线程与进度汇报器。

    信号：
        log            日志文本与级别（info / error）
        progress       当前进度、总数、文本
        finished       管线返回值
        failed         致命错误文本
        busy_changed   是否正在处理
    """

    log = Signal(str, str)
    progress = Signal(int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    busy_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.reporter = QtReporter(self)
        self.reporter.message.connect(self._on_info)
        self.reporter.progress_changed.connect(self.progress)
        self.reporter.failed.connect(self._on_error)
        self.cancel_event = threading.Event()
        self._thread: QThread | None = None
        self._worker: PipelineWorker | None = None

    @property
    def busy(self) -> bool:
        """是否正在执行任务。"""
        return self._thread is not None

    def start(self, task: Task) -> None:
        """在新线程中执行任务；已有任务在跑时忽略本次调用。"""
        if self.busy:
            return
        self.cancel_event.clear()
        # Worker 移入新线程，任务主体只在工作线程执行；结果信号由
        # TaskRunner 的槽函数转发到主线程，工作线程不直接操作界面。
        thread = QThread()
        worker = PipelineWorker(task)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        self._worker = worker
        self.busy_changed.emit(True)
        thread.start()

    def cancel(self) -> None:
        """只设置协作式取消标志；当前文件处理完后，管线才会响应。"""
        self.cancel_event.set()

    def wait(self, timeout_ms: int = 15000) -> bool:
        """通知线程退出并等待；返回 False 表示超时后任务仍在运行。"""
        if self._thread is None:
            return True
        self._thread.quit()
        return bool(self._thread.wait(timeout_ms))

    @Slot(str)
    def _on_info(self, message: str) -> None:
        self.log.emit(message, "info")

    @Slot(str)
    def _on_error(self, message: str) -> None:
        self.log.emit(message, "error")

    @Slot(object)
    def _on_finished(self, result: dict) -> None:
        self.finished.emit(result)

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self.failed.emit(message)

    @Slot()
    def _on_thread_finished(self) -> None:
        """线程退出后才解除运行态，避免任务结束与下一次启动重叠。"""
        self._worker = None
        self._thread = None
        self.busy_changed.emit(False)
