# -*- coding: utf-8 -*-
"""用户可见参数的默认值。

参数解耦后只保留一个 stage1 与一个 stage2。这里定义的那一份取值就是
两段流程唯一的默认值，GUI、CLI 与 API 共用，避免三处各写一份。

绘图样式不在这里：样式已收拢到 `photokit.plotting` 的模块级常量，
不出现在任何用户界面上。
"""

from __future__ import annotations

from typing import Final

from photokit.models import Segment

# --------------------------------------------------------------------------
# 第一段：PPD 预处理
# --------------------------------------------------------------------------
DEFAULT_TOTAL_MINUTES: Final = 15.0
# 默认降采样后应保留高于 20 Hz 的采样率，才能使用 10 Hz 低通。
DEFAULT_COMBINE_EVERY_N: Final = 5
# 偶数平滑跨度在计算时自动减 1，使窗口以当前样本为中心。
DEFAULT_SMOOTH_SPAN: Final = 10
DEFAULT_FIT_METHOD: Final = "ols"
DEFAULT_SAVE_PARAMS: Final = True

FIT_METHOD_CHOICES: Final = ("ols", "irls")

# --------------------------------------------------------------------------
# 第二段：分段 AUC
# --------------------------------------------------------------------------
# 与默认 15 min 对齐的三段；段名直接成为 Excel 列头。
DEFAULT_SEGMENTS: Final[tuple[Segment, ...]] = (
    (0.0, 300.0),
    (300.0, 600.0),
    (600.0, 900.0),
)
DEFAULT_SEGMENT_NAMES: Final[tuple[str, ...]] = ("0-5min", "5-10min", "10-15min")
DEFAULT_SAVE_SUMMARY: Final = True

# --------------------------------------------------------------------------
# 共用
# --------------------------------------------------------------------------
DEFAULT_FIGURE_FORMAT: Final = "png"
FIGURE_FORMAT_CHOICES: Final = ("png", "eps", "both")
