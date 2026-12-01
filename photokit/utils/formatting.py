# -*- coding: utf-8 -*-
"""数值格式化工具。"""

from __future__ import annotations


def format_minutes(value: float) -> str:
    """把分钟数格式化成简短字符串：15.0 -> "15"，12.5 -> "12.5"。"""
    value = float(value)
    if value.is_integer():
        return str(int(value))
    return f"{value:g}"


def format_number(value: float) -> str:
    """把秒数等一般数值格式化成简短字符串：300.0 -> "300"。"""
    return format_minutes(value)


def format_span_name(start: float, end: float) -> str:
    """按时间窗自动生成段名，用于用户未提供 --name 的场合。

    整分钟边界用 ``0-5min`` 这种写法，否则退回秒：``0-90s``。

    Args:
        start: 开始秒。
        end: 结束秒。

    Returns:
        可直接作为 Excel 列头的段名。
    """
    start = float(start)
    end = float(end)
    if start % 60.0 == 0 and end % 60.0 == 0:
        return f"{int(start // 60)}-{int(end // 60)}min"
    return f"{format_number(start)}-{format_number(end)}s"


def format_seconds(value: float) -> str:
    """把秒数格式化成 ``5 min`` 或 ``90 s``，用于界面提示。"""
    value = float(value)
    if value >= 60.0 and value % 60.0 == 0:
        return f"{int(value // 60)} min"
    return f"{format_number(value)} s"
