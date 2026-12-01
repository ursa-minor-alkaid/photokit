# -*- coding: utf-8 -*-
"""第一段核心算法：从原始双通道信号得到 dF/F。

处理链：

    降采样 -> 截取时长（+10 s buffer） -> 中值滤波 -> 10 Hz 低通
    -> GCaMP 对 Isosbestic 线性拟合（可选 IRLS 稳健回归） -> dF/F
    -> 滑动平均

本模块为纯函数，不读写文件、不绘图、不与用户交互。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from photokit.config.constants import (
    DEFAULT_LOWPASS_CUTOFF_HZ,
    DEFAULT_LOWPASS_ORDER,
    DEFAULT_MEDFILT_ORDER,
    PREPROCESSING_BUFFER_SECONDS,
)
from photokit.numerics.signals import (
    butter_lowpass,
    downsample_mean,
    median_filter_truncated,
    moving_average,
    zero_phase_filter,
)
from photokit.numerics.robust import irls_line


@dataclass(frozen=True)
class PreprocessedTrace:
    """一只动物经过预处理后的信号。

    Attributes:
        time_seconds: 降采样并截取后的时间轴，单位秒。
        gcamp: GCaMP 通道，已完成中值滤波与低通。
        isosbestic: Isosbestic 通道，已完成中值滤波与低通。
        fitted_isos: 以 Isosbestic 为自变量、GCaMP 为因变量的拟合值。
        dff: 百分比 dF/F，已按配置做滑动平均。
    """

    time_seconds: np.ndarray
    gcamp: np.ndarray
    isosbestic: np.ndarray
    fitted_isos: np.ndarray
    dff: np.ndarray


def preprocess_traces(
    time_ms: np.ndarray,
    analog_gcamp: np.ndarray,
    analog_isosbestic: np.ndarray,
    sampling_rate: float,
    *,
    total_minutes: float,
    combine_every_n: int,
    smooth_span: int,
    fit_method: str = "ols",
) -> PreprocessedTrace:
    """把一只动物的原始电压信号转换成 dF/F。

    Args:
        time_ms: 原始时间轴，单位毫秒。
        analog_gcamp: GCaMP（470 nm）通道电压。
        analog_isosbestic: Isosbestic（415 nm）通道电压。
        sampling_rate: 原始采样率，单位 Hz。
        total_minutes: 分析时长，单位分钟。
        combine_every_n: 降采样因子。
        smooth_span: dF/F 滑动平均点数，0 表示不平滑。
        fit_method: 对照通道的拟合方法，"ols" 或 "irls"。

    Returns:
        PreprocessedTrace 实例。

    Raises:
        ValueError: 所选时长内没有数据，两个通道长度不一致，或拟合
            方法无法识别。
    """
    time_seconds = downsample_mean(
        np.asarray(time_ms, dtype=float) / 1000.0, combine_every_n
    )
    # 多取 10 秒作为滤波缓冲；绘图横轴仍由 total_minutes 限定。
    valid = time_seconds <= total_minutes * 60.0 + PREPROCESSING_BUFFER_SECONDS
    if not np.any(valid):
        raise ValueError("所选时长内没有数据")

    time_seconds = time_seconds[valid]
    raw_gcamp = downsample_mean(analog_gcamp, combine_every_n)[valid]
    raw_isos = downsample_mean(analog_isosbestic, combine_every_n)[valid]
    if raw_gcamp.size != raw_isos.size:
        raise ValueError("GCaMP 与 Isosbestic 通道长度不一致")

    fs_new = float(sampling_rate) / combine_every_n
    # 截止频率相对降采样后的奈奎斯特频率设计；两通道共用同一组系数。
    filter_b, filter_a = butter_lowpass(
        DEFAULT_LOWPASS_ORDER, DEFAULT_LOWPASS_CUTOFF_HZ, fs_new
    )
    gcamp = zero_phase_filter(
        filter_b, filter_a, median_filter_truncated(raw_gcamp, DEFAULT_MEDFILT_ORDER)
    )
    isosbestic = zero_phase_filter(
        filter_b, filter_a, median_filter_truncated(raw_isos, DEFAULT_MEDFILT_ORDER)
    )

    if fit_method == "irls":
        slope, intercept, _ = irls_line(isosbestic, gcamp)
        fitted_isos = slope * isosbestic + intercept
    elif fit_method == "ols":
        coefficients = np.polyfit(isosbestic, gcamp, 1)
        fitted_isos = np.polyval(coefficients, isosbestic)
    else:
        raise ValueError(f"未知的拟合方法：{fit_method}")

    dff = (gcamp - fitted_isos) / fitted_isos * 100.0
    # 百分比 dF/F 保留符号；平滑仅作用于最终曲线，不改变拟合输入。
    if smooth_span > 0:
        dff = moving_average(dff, smooth_span)

    return PreprocessedTrace(
        time_seconds=time_seconds,
        gcamp=gcamp,
        isosbestic=isosbestic,
        fitted_isos=fitted_isos,
        dff=dff,
    )
