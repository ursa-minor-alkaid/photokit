# -*- coding: utf-8 -*-
"""信号处理基础函数：中值滤波、滑动平均、低通、降采样、积分与配色。

这些函数由处理管线调用。模块统一约定输入转为一维浮点数组，
输出长度由管线参数与边界规则决定。

主要行为：
    median_filter_truncated : 滑动中值，偶数阶窗口在边界非对称截断
    moving_average          : 前缀和计算的对称缩窗滑动平均
    butter_lowpass          : 巴特沃斯低通滤波系数
    zero_phase_filter       : 零相位前向反向滤波
    downsample_mean         : 按整数因子取块均值
    default_color_cycle     : 7 色循环调色板
    nanmean                 : 忽略 NaN 的均值
    nanstd                  : 忽略 NaN 的标准差
    trapezoid_integral      : 梯形积分
    count_local_maxima_above : 统计高度不低于阈值的局部极大值个数

行为约定：
- 中值滤波的偶数阶窗口为 x(k-order/2 : k+order/2-1)，当前点之前取
  order/2 个样本，之后取 order/2-1 个样本。边界只取实际存在的样本。
  窗口内为偶数个样本时，中值取排序后中间两数的平均。
- 滑动平均的偶数 span 先减 1。两端按到边界的距离对称缩小窗口，
  不补零。前缀和用于在常数时间内求每个窗口的样本和。
- 零相位滤波先向前滤波，再反向滤波，抵消相位偏移。边界使用奇对称
  延拓，延拓长度为 3*(max(len(a),len(b))-1)。信号长度不足时直接报错。
- nanstd 对只有一个观测值的输入返回 0，而 numpy 会返回 NaN。
"""

from __future__ import annotations

import warnings

import numpy as np
from scipy.signal import butter, filtfilt as scipy_filtfilt, find_peaks


def median_filter_truncated(x: np.ndarray, order: int) -> np.ndarray:
    """滑动中值滤波，边界处只用实际存在的样本。

    偶数阶窗口为 x(k-order/2 : k+order/2-1)。窗口内样本数为偶数时，
    中值取排序后中间两个数的平均。到边界时窗口被截短，不做零填充，
    因此边界处的有效样本数可能少于阶数。
    """
    values = np.asarray(x, dtype=float).ravel()
    n = int(order)
    if n < 1:
        raise ValueError("中值滤波的阶数必须 >= 1")
    length = values.size
    if length == 0:
        return values.copy()

    before = n // 2                 # 偶数阶：当前点之前取 n/2 个
    after = n - before - 1          # 当前点之后取 n/2-1 个
    result = np.empty(length, dtype=float)

    for i in range(length):
        lo = max(0, i - before)
        hi = min(length, i + after + 1)
        window = np.sort(values[lo:hi])
        m = window.size
        if m % 2:
            result[i] = window[m // 2]
        else:
            result[i] = 0.5 * (window[m // 2 - 1] + window[m // 2])
    return result


def moving_average(x: np.ndarray, span: int) -> np.ndarray:
    """对称缩窗的滑动平均。

    - 偶数 span 自动减 1，保证窗口以当前样本为中心。
    - 两端窗口对称缩小，而不是补零或简单截断：
      y(1)=x(1), y(2)=(x(1)+x(2)+x(3))/3, ...
    """
    values = np.asarray(x, dtype=float).ravel()
    length = values.size
    if length == 0:
        return values.copy()

    span = int(span)
    if span < 1:
        return values.copy()
    if span > length:
        span = length
    if span % 2 == 0:
        span -= 1
    if span <= 1:
        return values.copy()

    half = span // 2
    # cumulative[i] 保存前 i 个样本之和。窗口 [lo, hi) 的和可由
    # cumulative[hi] - cumulative[lo] 得到，无需逐点重新求和。
    cumulative = np.concatenate(([0.0], np.cumsum(values)))
    result = np.empty(length, dtype=float)

    for i in range(length):
        # h 同时受名义半宽和两端剩余样本数限制，保证两端缩窗对称。
        h = min(half, i, length - 1 - i)
        lo = i - h
        hi = i + h + 1
        result[i] = (cumulative[hi] - cumulative[lo]) / (hi - lo)
    return result


def butter_lowpass(
    order: int,
    cutoff_hz: float,
    sampling_rate_hz: float,
) -> tuple[np.ndarray, np.ndarray]:
    """返回巴特沃斯低通滤波的 (b, a) 系数。"""
    if sampling_rate_hz <= 0:
        raise ValueError("采样率必须大于 0")
    wn = float(cutoff_hz) / (float(sampling_rate_hz) / 2.0)
    # scipy 的 butter 要求归一化截止频率严格位于 0 与 1 之间。
    if not (0.0 < wn < 1.0):
        raise ValueError(
            f"低通截止频率 {cutoff_hz} Hz 必须小于奈奎斯特频率 "
            f"{sampling_rate_hz / 2.0} Hz"
        )
    return butter(order, wn, btype="low")


def zero_phase_filter(b: np.ndarray, a: np.ndarray, x: np.ndarray) -> np.ndarray:
    """零相位前向反向滤波。

    前向与反向滤波的相位偏移相互抵消。边界使用奇对称延拓，延拓长度
    3*(max(len(a),len(b))-1)。信号长度不足该长度时直接报错，不改用其他
    边界策略静默降级。
    """
    values = np.asarray(x, dtype=float).ravel()
    padlen = 3 * (max(len(a), len(b)) - 1)
    if values.size <= padlen:
        raise ValueError(
            f"滤波要求信号长度大于 {padlen}，当前长度为 {values.size}"
        )
    return scipy_filtfilt(
        b,
        a,
        values,
        padtype="odd",
        padlen=padlen,
        method="pad",
    )


def downsample_mean(x: np.ndarray, combine_every_n: int) -> np.ndarray:
    """按整数因子取块均值。

    先截断到 n 的整数倍，再把每 n 个连续样本求平均，块内的 NaN 被忽略。
    """
    values = np.asarray(x, dtype=float).ravel()
    n = int(combine_every_n)
    if n <= 1:
        return values.copy()

    limit = (values.size // n) * n
    # 末尾不足一个完整块的样本直接丢弃，保证 reshape 不改变样本顺序。
    values = values[:limit]
    grouped = values.reshape(-1, n)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(grouped, axis=1)


def default_color_cycle(n: int) -> np.ndarray:
    """返回 n x 3 的 RGB 循环调色板。"""
    base = np.array(
        [
            [0.0000, 0.4470, 0.7410],
            [0.8500, 0.3250, 0.0980],
            [0.9290, 0.6940, 0.1250],
            [0.4940, 0.1840, 0.5560],
            [0.4660, 0.6740, 0.1880],
            [0.3010, 0.7450, 0.9330],
            [0.6350, 0.0780, 0.1840],
        ],
        dtype=float,
    )
    n = int(n)
    if n <= 0:
        return np.empty((0, 3), dtype=float)
    repeats = (n + base.shape[0] - 1) // base.shape[0]
    return np.tile(base, (repeats, 1))[:n]


def nanmean(values: np.ndarray, axis: int | None = None):
    """忽略 NaN 的均值。"""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(np.asarray(values, dtype=float), axis=axis)


def nanstd(values: np.ndarray, axis: int | None = 0) -> np.ndarray:
    """忽略 NaN 的标准差，按 N-1 归一化。

    只有一个观测值时返回 0，而 numpy 会返回 NaN。
    """
    array = np.asarray(values, dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        result = np.nanstd(array, axis=axis, ddof=1)

    counts = np.sum(~np.isnan(array), axis=axis)
    result = np.asarray(result, dtype=float)
    # 单样本的样本标准差没有定义，这里按 0 处理，避免调用方得到 NaN。
    result = np.where(counts == 1, 0.0, result)
    return result


def trapezoid_integral(y: np.ndarray, x: np.ndarray) -> float:
    """梯形积分，兼容 NumPy 1.x 与 2.x。"""
    if hasattr(np, "trapezoid"):
        return float(np.trapezoid(y, x))
    return float(np.trapz(y, x))


def count_local_maxima_above(values: np.ndarray, threshold: float) -> int:
    """统计高度不低于阈值的局部极大值个数。

    局部极大值需要严格大于左右相邻样本，因此首尾样本不计入。平台
    （连续相等值）按 scipy 的约定只取中点一个峰。阈值比较用 ``>=``，
    峰值恰好等于阈值时计入。
    """
    samples = np.asarray(values, dtype=float).ravel()
    if samples.size < 3:
        return 0
    peaks, _ = find_peaks(samples)
    return int(np.count_nonzero(samples[peaks] >= float(threshold)))
