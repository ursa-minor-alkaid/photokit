# -*- coding: utf-8 -*-
"""数值层：滤波、平滑、积分等基础函数，以及稳健回归。"""

from photokit.numerics.signals import (
    butter_lowpass,
    count_local_maxima_above,
    default_color_cycle,
    downsample_mean,
    median_filter_truncated,
    moving_average,
    nanmean,
    nanstd,
    trapezoid_integral,
    zero_phase_filter,
)
from photokit.numerics.robust import irls_line

__all__ = [
    "butter_lowpass",
    "count_local_maxima_above",
    "default_color_cycle",
    "downsample_mean",
    "irls_line",
    "median_filter_truncated",
    "moving_average",
    "nanmean",
    "nanstd",
    "trapezoid_integral",
    "zero_phase_filter",
]
