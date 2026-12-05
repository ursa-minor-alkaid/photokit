# -*- coding: utf-8 -*-
"""第二段核心算法：分段统计。

AUC 是 dF/F 对时间的定积分，时间由秒换算为分钟，因此单位是 %·min。
均值与峰值的单位是 %，峰数量是无量纲计数，三者都由同一套时间窗
掩码决定。区间采用左闭右开：[start, end)。
"""

from __future__ import annotations

from typing import Sequence

import numpy as np

from photokit.models import Segment
from photokit.numerics.signals import (
    count_local_maxima_above,
    nanmean,
    trapezoid_integral,
)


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


def compute_stats_row(
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
    peak_threshold: float | None = None,
) -> dict[str, np.ndarray]:
    """计算一只动物在各时间段的均值、峰值与阈值上峰数量。

    Args:
        time_seconds: 时间轴，单位秒。
        dff: 与时间轴等长的 dF/F。
        segments: 时间窗序列。
        peak_threshold: 峰数量阈值，单位 %；None 表示不统计该指标。

    Returns:
        键为 ``mean`` / ``peak``（以及启用阈值时的 ``peak_count``）的
        字典，每个值都是与 segments 等长的数组。时间窗内没有样本时
        保留 NaN，与 AUC 的处理保持一致，避免把缺失数据误报为 0。
    """
    count_segments = len(segments)
    mean_values = np.full(count_segments, np.nan, dtype=float)
    peak_values = np.full(count_segments, np.nan, dtype=float)
    count_values = (
        np.full(count_segments, np.nan, dtype=float)
        if peak_threshold is not None
        else None
    )

    for index, (start, end) in enumerate(segments):
        mask = segment_mask(time_seconds, start, end)
        if not np.any(mask):
            continue
        segment_values = np.asarray(dff[mask], dtype=float)
        mean_values[index] = float(nanmean(segment_values))
        peak_values[index] = float(np.max(segment_values))
        if count_values is not None:
            count_values[index] = float(
                count_local_maxima_above(segment_values, float(peak_threshold))
            )

    stats: dict[str, np.ndarray] = {
        "mean": mean_values,
        "peak": peak_values,
    }
    if count_values is not None:
        stats["peak_count"] = count_values
    return stats
