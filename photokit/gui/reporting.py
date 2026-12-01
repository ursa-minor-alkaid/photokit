# -*- coding: utf-8 -*-
"""把处理进度转换成 Qt 信号。

工作线程调用本对象的方法后，消息通过信号进入主线程的事件队列。
这样日志和进度条无需直接访问后台线程中的控件。
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class QtReporter(QObject):
    """实现 ProgressReporter 协议，用信号把消息送回主线程。"""

    message = Signal(str)
    progress_changed = Signal(int, int, str)
    failed = Signal(str)

    def info(self, text: str) -> None:
        self.message.emit(text)

    def progress(self, current: int, total: int, text: str) -> None:
        self.progress_changed.emit(current, total, text)

    def error(self, text: str) -> None:
        self.failed.emit(text)
