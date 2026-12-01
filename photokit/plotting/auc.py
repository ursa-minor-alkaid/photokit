# -*- coding: utf-8 -*-
"""第二段 AUC 结果绘图。

与第一段一致，绘图拆成构造与保存两步：

    build_auc_figure       构造单只动物的分段 AUC 图
    plot_auc_figure        构造并保存
    build_summary_figure   构造汇总柱状图
    plot_summary           构造、保存并按需显示

样式统一固定在本模块的常量里，不通过函数参数暴露。横轴一律自适应：
末段结束 + 10 s，分段开放后不再假设固定的分析时长。
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

from photokit.models import Segment
from photokit.numerics.signals import nanmean, nanstd
from photokit.plotting.style import hide_top_right_spines, save_figure
from photokit.processing.auc import integrate_auc, segment_mask

# ---- 统一样式（不开放调节）------------------------------------------------
PASTEL_COLORS = np.array(
    [
        [0.80, 0.80, 1.00],  # 淡蓝
        [0.80, 1.00, 0.80],  # 淡绿
        [1.00, 0.90, 0.80],  # 淡橙
    ],
    dtype=float,
)

FIGURE_SIZE = (10.0, 5.0)
SUBPLOT_MARGINS = {"left": 0.10, "right": 0.97, "top": 0.90, "bottom": 0.15}

FULL_LINE_COLOR = (0.2, 0.2, 0.2)
FULL_LINE_WIDTH = 1.0
AREA_ALPHA = 0.6

ANNOTATION_FONT_SIZE = 8
ANNOTATION_OFFSET = 2.0  # 标注落在峰值上方多少 dF/F 单位
ANNOTATION_COLOR = "k"

SEPARATOR_COLOR = "k"
SEPARATOR_STYLE = "--"
SEPARATOR_ALPHA = 1.0
SEPARATOR_WIDTH = 0.8

ZERO_LINE_COLOR = "k"
ZERO_LINE_WIDTH = 0.8
X_PADDING_SECONDS = 10.0

SUMMARY_MIN_WIDTH_PX = 600
SUMMARY_SEGMENT_WIDTH_PX = 100
SUMMARY_FIGURE_HEIGHT = 5.0
SUMMARY_BAR_WIDTH = 0.8
SUMMARY_BAR_ALPHA = 1.0
SUMMARY_EDGE_COLOR = "black"
SUMMARY_EDGE_WIDTH = 0.5
SUMMARY_ERROR_COLOR = "k"
SUMMARY_ERROR_WIDTH = 1.5
SUMMARY_CAP_SIZE = 3
SUMMARY_MARKER_SIZE = 6
# ---------------------------------------------------------------------------


def segment_colors(count: int) -> np.ndarray:
    """返回各时间段的填充颜色，pastel 循环取色。

    Args:
        count: 时间段数量。

    Returns:
        形状为 (count, 3) 的 RGB 数组。
    """
    count = int(count)
    if count <= 0:
        return np.empty((0, 3), dtype=float)
    repeats = (count + PASTEL_COLORS.shape[0] - 1) // PASTEL_COLORS.shape[0]
    return np.tile(PASTEL_COLORS, (repeats, 1))[:count]


def build_auc_figure(
    filename: str,
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
) -> tuple[np.ndarray, Figure]:
    """构造单只动物的分段 AUC 图。

    Args:
        filename: 文件名，用于标题。
        time_seconds: 时间轴，单位秒。
        dff: 与时间轴等长的 dF/F。
        segments: 时间窗序列，左闭右开。

    Returns:
        (各时间段 AUC 数组, 未保存的 Figure)
    """
    colors = segment_colors(len(segments))

    fig, ax = plt.subplots(figsize=FIGURE_SIZE, dpi=100)
    fig.subplots_adjust(**SUBPLOT_MARGINS)

    ax.plot(
        time_seconds,
        dff,
        color=FULL_LINE_COLOR,
        linewidth=FULL_LINE_WIDTH,
    )

    auc_values = np.full(len(segments), np.nan, dtype=float)
    annotation_tops: list[float] = []
    for index, (start, end) in enumerate(segments):
        mask = segment_mask(time_seconds, start, end)
        if not np.any(mask):
            # 空时间窗不填充面积，也不添加 AUC 标注，对应结果保持 NaN。
            continue
        t_seg = time_seconds[mask]
        y_seg = dff[mask]
        area_value = integrate_auc(t_seg, y_seg)
        auc_values[index] = area_value

        ax.fill_between(
            t_seg,
            0.0,
            y_seg,
            color=colors[index],
            alpha=AREA_ALPHA,
            linewidth=0.0,
        )

        ax.text(
            0.5 * (start + end),
            float(np.max(y_seg)) + ANNOTATION_OFFSET,
            f"AUC={area_value:.2f}",
            horizontalalignment="center",
            fontsize=ANNOTATION_FONT_SIZE,
            color=ANNOTATION_COLOR,
        )
        annotation_tops.append(float(np.max(y_seg)) + ANNOTATION_OFFSET)

        # 段间分界线画在每段末尾，最后一段不需要
        if index < len(segments) - 1:
            ax.axvline(
                end,
                color=SEPARATOR_COLOR,
                linestyle=SEPARATOR_STYLE,
                alpha=SEPARATOR_ALPHA,
                linewidth=SEPARATOR_WIDTH,
            )

    ax.axhline(0.0, color=ZERO_LINE_COLOR, linewidth=ZERO_LINE_WIDTH)

    # 标注默认落在峰值上方；峰值过高时抬高上边界，避免文字被裁掉
    low, high = ax.get_ylim()
    needed = max(annotation_tops) if annotation_tops else high
    if needed > high:
        ax.set_ylim(low, needed + 0.06 * (needed - low))

    ax.set_title(f"{filename} - Segmented AUC", fontsize=11, fontweight="bold")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("dF/F (%)")
    ax.set_xlim(0.0, float(segments[-1][1]) + X_PADDING_SECONDS)
    hide_top_right_spines(ax)
    return auc_values, fig


def plot_auc_figure(
    filename: str,
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
    figure_dir: str | Path,
    formats: Sequence[str],
) -> tuple[np.ndarray, list[Path]]:
    """绘制并保存单只动物的分段 AUC 图。

    Returns:
        (各时间段 AUC 数组, 实际生成的图片路径列表)
    """
    auc_values, fig = build_auc_figure(filename, time_seconds, dff, segments)
    base = Path(figure_dir) / f"{Path(filename).stem}_AUC"
    saved = save_figure(fig, base, formats)
    plt.close(fig)
    return auc_values, saved


def build_summary_figure(
    auc_values: np.ndarray,
    names: Sequence[str],
) -> Figure:
    """构造各时间段平均 AUC 的汇总柱状图。

    Args:
        auc_values: 形状为 (文件数, 时间段数) 的 AUC 矩阵。
        names: 各时间段显示名称。

    Returns:
        未保存的 Figure。
    """
    count_files, count_segments = auc_values.shape
    mean_values = nanmean(auc_values, axis=0)
    std_values = nanstd(auc_values, axis=0)
    # 汇总忽略缺失 AUC；误差线为均值标准误，不是标准差或置信区间。
    sem_values = std_values / np.sqrt(count_files)
    colors = segment_colors(count_segments)

    width_px = max(
        SUMMARY_MIN_WIDTH_PX, count_segments * SUMMARY_SEGMENT_WIDTH_PX
    )
    fig, ax = plt.subplots(
        figsize=(width_px / 100.0, SUMMARY_FIGURE_HEIGHT), dpi=100
    )
    fig.subplots_adjust(left=0.12, right=0.97, top=0.88, bottom=0.25)

    positions = np.arange(1, count_segments + 1)
    for position, mean_value, color in zip(positions, mean_values, colors):
        ax.bar(
            position,
            mean_value,
            width=SUMMARY_BAR_WIDTH,
            color=color,
            alpha=SUMMARY_BAR_ALPHA,
            edgecolor=SUMMARY_EDGE_COLOR,
            linewidth=SUMMARY_EDGE_WIDTH,
        )

    ax.errorbar(
        positions,
        mean_values,
        yerr=sem_values,
        fmt=".",
        color=SUMMARY_ERROR_COLOR,
        linewidth=SUMMARY_ERROR_WIDTH,
        capsize=SUMMARY_CAP_SIZE,
        markersize=SUMMARY_MARKER_SIZE,
    )
    ax.set_ylabel(r"Mean AUC (% $\cdot$ min)")
    ax.set_xticks(positions)
    ax.set_xticklabels([str(name) for name in names])
    ax.set_title(f"Summary of {count_files} Files", fontsize=11, fontweight="bold")
    hide_top_right_spines(ax)
    return fig


def plot_summary(
    auc_values: np.ndarray,
    names: Sequence[str],
    save_path: str | Path | None,
    formats: Sequence[str],
    show: bool,
) -> list[Path]:
    """绘制汇总柱状图，按需保存与显示。

    Args:
        auc_values: 形状为 (文件数, 时间段数) 的 AUC 矩阵。
        names: 各时间段显示名称。
        save_path: 保存路径；None 表示不保存。
        formats: 保存格式。
        show: 是否弹出窗口显示。

    Returns:
        实际保存的文件路径列表。
    """
    fig = build_summary_figure(auc_values, names)

    saved: list[Path] = []
    if save_path is not None:
        base = Path(save_path)
        if base.suffix:
            saved = [base]
            fig.savefig(
                base,
                dpi=100,
                facecolor="white",
                edgecolor="none",
                bbox_inches=None,
            )
        else:
            saved = save_figure(fig, base, formats)

    if show:
        plt.show()
    plt.close(fig)
    return saved
