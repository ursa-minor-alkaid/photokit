# -*- coding: utf-8 -*-
"""颜色文本的规范化与校验。

界面输入、设置持久化与绘图层共用同一套规则：任何来源的颜色值都先
规范成大写 ``#RRGGBB``，无法识别时回落到默认值，绝不把非法值交给
Matplotlib。
"""

from __future__ import annotations

import re
from typing import Mapping, Sequence

from matplotlib.colors import is_color_like, to_hex

_HEX3 = re.compile(r"^[0-9a-fA-F]{3}$")
_HEX6 = re.compile(r"^[0-9a-fA-F]{6}$")


def normalize_color(text: object) -> str | None:
    """把任意颜色写法规范成 ``#RRGGBB``；无法识别返回 None。

    接受 ``#RGB``、``#RRGGBB``、不带井号的三位/六位十六进制，以及
    Matplotlib 认识的颜色名与灰度串（如 ``red``、``0.5``）。
    """
    if text is None:
        return None
    raw = str(text).strip()
    if not raw:
        return None
    candidate = raw
    if _HEX3.fullmatch(raw) or _HEX6.fullmatch(raw):
        candidate = f"#{raw}"
    if not is_color_like(candidate):
        return None
    try:
        return to_hex(candidate, keep_alpha=False).upper()
    except (ValueError, TypeError):
        return None


def normalize_color_mapping(
    values: Mapping[str, object] | None,
    defaults: Mapping[str, str],
) -> dict[str, str]:
    """逐键校验颜色映射；缺失或非法键回落到默认值，多余键忽略。"""
    source: Mapping[str, object] = values or {}
    resolved: dict[str, str] = {}
    for key, fallback in defaults.items():
        resolved[key] = normalize_color(source.get(key)) or fallback
    return resolved


def normalize_color_list(
    values: Sequence[object] | None,
    defaults: Sequence[str],
) -> list[str]:
    """校验颜色序列；空序列回落到默认值，非法项按位置替换为默认值。

    返回长度与输入一致（输入为空时返回默认序列的副本），供按段循环取色。
    """
    if not defaults:
        return []
    if not values:
        return list(defaults)
    resolved: list[str] = []
    for index, item in enumerate(values):
        fallback = defaults[index % len(defaults)]
        resolved.append(normalize_color(item) or fallback)
    return resolved


__all__ = [
    "normalize_color",
    "normalize_color_list",
    "normalize_color_mapping",
]
