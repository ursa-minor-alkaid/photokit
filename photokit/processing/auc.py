# -*- coding: utf-8 -*-
"""第二段核心算法：分段 AUC。

AUC 是 dF/F 对时间的定积分，时间由秒换算为分钟，因此单位是 %·min。
区间采用左闭右开：[start, end)。
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from photokit.models import Segment
from photokit.numerics.signals import trapezoid_integral


def segment_mask(
    time_seconds: np.ndarray,
    start: float,
    end: float,
) -> np.ndarray:
    """返回落在 [start, end) 内的样本掩码。"""
    return (time_seconds >= start) & (time_seconds < end)


def integrate_auc(t_seconds: np.ndarray, values: np.ndarray) -> float:
    """对一段信号做梯形积分，时间由秒换算为分钟。"""
    return trapezoid_integral(values, np.asarray(t_seconds, dtype=float) / 60.0)


def compute_auc_row(
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
) -> np.ndarray:
    """计算一只动物在各时间段的 AUC。

    Args:
        time_seconds: 时间轴，单位秒。
        dff: 与时间轴等长的 dF/F。
        segments: 时间窗序列。

    Returns:
        与 segments 等长的数组；某段时间窗内没有样本时对应位置为 NaN。
    """
    values = np.full(len(segments), np.nan, dtype=float)
    for index, (start, end) in enumerate(segments):
        mask = segment_mask(time_seconds, start, end)
        if not np.any(mask):
            # 无样本的时间窗保留 NaN，避免把缺失数据误报为面积为 0。
            continue
        values[index] = integrate_auc(time_seconds[mask], dff[mask])
    return values
