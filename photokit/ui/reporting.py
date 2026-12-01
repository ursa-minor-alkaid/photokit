# -*- coding: utf-8 -*-
"""进度与消息输出接口。

处理管线不直接调用 `print`，而是向 `ProgressReporter` 汇报。默认实现
`ConsoleReporter` 输出到终端，保持命令行行为；GUI 只需实现同一协议即可
把进度接到进度条或日志窗口，无需改动管线代码。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class ProgressReporter(Protocol):
    """处理管线向外汇报状态的协议。"""

    def info(self, message: str) -> None:
        """输出一条普通信息。"""
        ...

    def progress(self, current: int, total: int, message: str) -> None:
        """汇报单步进度；current 从 1 开始，total 为总步数。"""
        ...

    def error(self, message: str) -> None:
        """输出一条错误信息。"""
        ...


class ConsoleReporter:
    """把消息打印到终端的默认实现。"""

    def info(self, message: str) -> None:
        print(message)

    def progress(self, current: int, total: int, message: str) -> None:
        print(message)

    def error(self, message: str) -> None:
        print(message)


class SilentReporter:
    """不输出任何内容的实现，供批量调用或测试使用。"""

    def info(self, message: str) -> None:
        return None

    def progress(self, current: int, total: int, message: str) -> None:
        return None

    def error(self, message: str) -> None:
        return None
