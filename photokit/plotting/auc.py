# -*- coding: utf-8 -*-
"""第二段 AUC 结果绘图。

与第一段一致，绘图拆成构造与保存两步：

    build_auc_figure       构造单只动物的分段 AUC 图
    plot_auc_figure        构造并保存

横轴一律自适应：末段结束 + 10 s，分段开放后不再假设固定的分析时长。

每段的标注默认包含 AUC、均值、峰值，给出阈值时另加峰数量，因此预览
图与导出图都能直接看到第二段的全部指标。四个指标各自可设颜色，因此
标注按行绘制：颜色相同时均值与峰值仍合并成一行，保持原有排版。

颜色由调用方按 `photokit.config.defaults` 的默认值给出，可在界面上
修改；线宽、字号与标注位置仍固定在本模块的常量里。
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.figure import Figure
from matplotlib.text import Text

from photokit.config.defaults import (
    DEFAULT_SEGMENT_FILL_COLORS,
    DEFAULT_STAGE2_CURVE_COLORS,
    DEFAULT_STAGE2_METRIC_COLORS,
)
from photokit.models import Segment
from photokit.numerics.signals import count_local_maxima_above, nanmean
from photokit.plotting.style import hide_top_right_spines, save_figure
from photokit.processing.auc import integrate_auc, segment_mask
from photokit.utils.colors import (
    normalize_color_list,
    normalize_color_mapping,
)

# ---- 固定版式（不开放调节）------------------------------------------------
PASTEL_COLORS = np.array(
    [to_rgb(color) for color in DEFAULT_SEGMENT_FILL_COLORS], dtype=float
)

FIGURE_SIZE = (10.0, 5.0)
SUBPLOT_MARGINS = {"left": 0.10, "right": 0.97, "top": 0.90, "bottom": 0.15}

FULL_LINE_WIDTH = 1.0
AREA_ALPHA = 0.6

ANNOTATION_FONT_SIZE = 8
ANNOTATION_OFFSET = 2.0  # 标注落在峰值上方多少 dF/F 单位
# 段宽不足画布宽度的该比例时，只标注 AUC 与峰值，避免文字溢出到相邻段
NARROW_SEGMENT_RATIO = 0.15

SEPARATOR_STYLE = "--"
SEPARATOR_ALPHA = 1.0
SEPARATOR_WIDTH = 0.8

ZERO_LINE_WIDTH = 0.8
X_PADDING_SECONDS = 10.0
# ---------------------------------------------------------------------------


def segment_colors(count: int) -> np.ndarray:
    """返回各时间段的填充颜色，默认色板循环取色。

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


def _renderer_for(ax):
    """取当前 Figure 的渲染器；画布没有 Agg 渲染器时临时挂一个。"""
    figure = ax.figure
    get_renderer = getattr(figure.canvas, "get_renderer", None)
    if get_renderer is None:
        from matplotlib.backends.backend_agg import FigureCanvasAgg

        get_renderer = FigureCanvasAgg(figure).get_renderer
    return get_renderer()


def _line_step_points(ax, fontsize: float) -> float:
    """实测同字号两行文字的行距（单位点）。

    标注按行绘制时需要与多行文字相同的行距。直接依赖 Matplotlib 内部
    的行距实现并不稳定，这里用两个探针文字量出单行高度之差，再换算
    成点；探针用完立即移除，不进入最终图像。
    """
    renderer = _renderer_for(ax)
    single = ax.text(0.0, 0.0, "0", fontsize=fontsize, alpha=0.0)
    double = ax.text(0.0, 0.0, "0\n0", fontsize=fontsize, alpha=0.0)
    try:
        step_px = (
            double.get_window_extent(renderer=renderer).height
            - single.get_window_extent(renderer=renderer).height
        )
    finally:
        single.remove()
        double.remove()
    return step_px * 72.0 / ax.figure.dpi


def _annotation_top(ax, annotations: Sequence[Text]) -> float:
    """返回所有标注文字块顶端的最大 y 数据坐标。

    只取渲染器测量字体布局，不调用 ``canvas.draw``，因此在工作线程里
    构造 Figure 时也不会触碰界面绘制。
    """
    renderer = _renderer_for(ax)
    inverse = ax.transData.inverted()
    tops = [
        float(
            inverse.transform(
                (0.0, text.get_window_extent(renderer=renderer).y1)
            )[1]
        )
        for text in annotations
    ]
    return max(tops)


def _segment_annotation_lines(
    *,
    area_value: float,
    y_seg: np.ndarray,
    start: float,
    end: float,
    x_span: float,
    peak_threshold: float | None,
    annotate_metrics: bool,
    show_mean: bool,
    show_peak: bool,
    metric_colors: Mapping[str, str],
) -> list[tuple[str, str]]:
    """生成某一段的标注行，每行带各自的颜色。

    均值与峰值颜色相同时合并为一行，与多行文字的原始排版一致；颜色
    不同时拆成两行，顺序固定为 AUC → 峰值 → 均值 → 峰数量。
    """
    lines: list[tuple[str, str]] = [
        (f"AUC={area_value:.2f}", metric_colors["auc_text"])
    ]
    if not annotate_metrics:
        return lines

    peak_value = float(np.max(y_seg))
    narrow = end - start < NARROW_SEGMENT_RATIO * x_span
    mean_text = f"mean={float(nanmean(y_seg)):.2f}%"
    peak_text = f"peak={peak_value:.2f}%"
    mean_color = metric_colors["mean_text"]
    peak_color = metric_colors["peak_text"]

    if show_peak:
        if show_mean and not narrow and mean_color == peak_color:
            lines.append((f"{mean_text}  {peak_text}", peak_color))
        else:
            lines.append((peak_text, peak_color))
            if show_mean and not narrow:
                lines.append((mean_text, mean_color))
    elif show_mean and not narrow:
        lines.append((mean_text, mean_color))

    if peak_threshold is not None and show_peak and not narrow:
        count = count_local_maxima_above(y_seg, float(peak_threshold))
        lines.append(
            (f"n={count} (≥{float(peak_threshold):g}%)", metric_colors["count_text"])
        )
    return lines


def build_auc_figure(
    filename: str,
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
    peak_threshold: float | None = None,
    annotate_metrics: bool = True,
    show_mean: bool = True,
    show_peak: bool = True,
    curve_colors: Mapping[str, str] | None = None,
    metric_colors: Mapping[str, str] | None = None,
    fill_colors: Sequence[str] | None = None,
) -> tuple[np.ndarray, Figure]:
    """构造单只动物的分段 AUC 图。

    Args:
        filename: 文件名，用于标题。
        time_seconds: 时间轴，单位秒。
        dff: 与时间轴等长的 dF/F。
        segments: 时间窗序列，左闭右开。
        peak_threshold: 峰数量阈值；None 表示不标注峰数量。
        annotate_metrics: 是否标注均值、峰值与峰数量；False 时只标注
            AUC，与早期版本一致。
        show_mean: 是否在标注中显示该段平均值；窄段空间不足时仍会省略。
        show_peak: 是否在标注中显示该段峰值；False 时同时省略峰数量，
            避免留下孤立的峰相关文字。
        curve_colors: 曲线颜色，键为 ``full_line`` / ``zero_line`` /
            ``separator``；缺失或非法时回落默认值。
        metric_colors: 标注颜色，键为 ``auc_text`` / ``mean_text`` /
            ``peak_text`` / ``count_text``；缺失或非法时回落默认值。
        fill_colors: 各段面积填充色，段数超过长度时循环取色；None 或
            空序列回落默认色板。

    Returns:
        (各时间段 AUC 数组, 未保存的 Figure)
    """
    curves = normalize_color_mapping(curve_colors, DEFAULT_STAGE2_CURVE_COLORS)
    metrics = normalize_color_mapping(metric_colors, DEFAULT_STAGE2_METRIC_COLORS)
    fills = normalize_color_list(fill_colors, DEFAULT_SEGMENT_FILL_COLORS)

    fig, ax = plt.subplots(figsize=FIGURE_SIZE, dpi=100)
    fig.subplots_adjust(**SUBPLOT_MARGINS)
    line_step = _line_step_points(ax, ANNOTATION_FONT_SIZE)

    ax.plot(
        time_seconds,
        dff,
        color=curves["full_line"],
        linewidth=FULL_LINE_WIDTH,
    )

    auc_values = np.full(len(segments), np.nan, dtype=float)
    annotations: list[Text] = []
    x_span = float(segments[-1][1]) + X_PADDING_SECONDS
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
            color=fills[index % len(fills)],
            alpha=AREA_ALPHA,
            linewidth=0.0,
        )

        lines = _segment_annotation_lines(
            area_value=area_value,
            y_seg=y_seg,
            start=start,
            end=end,
            x_span=x_span,
            peak_threshold=peak_threshold,
            annotate_metrics=annotate_metrics,
            show_mean=show_mean,
            show_peak=show_peak,
            metric_colors=metrics,
        )
        anchor = (
            0.5 * (start + end),
            float(np.max(y_seg)) + ANNOTATION_OFFSET,
        )
        # 自下而上排列：首行贴近数据，后续行依次上移一个行距。
        for order, (text, color) in enumerate(lines):
            annotations.append(
                ax.annotate(
                    text,
                    xy=anchor,
                    xytext=(0.0, (len(lines) - 1 - order) * line_step),
                    textcoords="offset points",
                    horizontalalignment="center",
                    verticalalignment="bottom",
                    fontsize=ANNOTATION_FONT_SIZE,
                    color=color,
                )
            )

        # 段间分界线画在每段末尾，最后一段不需要
        if index < len(segments) - 1:
            ax.axvline(
                end,
                color=curves["separator"],
                linestyle=SEPARATOR_STYLE,
                alpha=SEPARATOR_ALPHA,
                linewidth=SEPARATOR_WIDTH,
            )

    ax.axhline(0.0, color=curves["zero_line"], linewidth=ZERO_LINE_WIDTH)

    ax.set_title(f"{filename} - Segmented AUC", fontsize=11, fontweight="bold")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("dF/F (%)")
    ax.set_xlim(0.0, x_span)
    hide_top_right_spines(ax)

    # 标注高度取决于行数与字体，测量包围盒后按需抬高上边界，避免裁字。
    if annotations:
        low, high = ax.get_ylim()
        needed = _annotation_top(ax, annotations)
        if needed > high:
            ax.set_ylim(low, needed + 0.06 * (needed - low))
    return auc_values, fig


def plot_auc_figure(
    filename: str,
    time_seconds: np.ndarray,
    dff: np.ndarray,
    segments: Sequence[Segment],
    figure_dir: str | Path,
    formats: Sequence[str],
    peak_threshold: float | None = None,
    annotate_metrics: bool = True,
    show_mean: bool = True,
    show_peak: bool = True,
    curve_colors: Mapping[str, str] | None = None,
    metric_colors: Mapping[str, str] | None = None,
    fill_colors: Sequence[str] | None = None,
) -> tuple[np.ndarray, list[Path]]:
    """绘制并保存单只动物的分段 AUC 图。

    Returns:
        (各时间段 AUC 数组, 实际生成的图片路径列表)
    """
    auc_values, fig = build_auc_figure(
        filename,
        time_seconds,
        dff,
        segments,
        peak_threshold=peak_threshold,
        annotate_metrics=annotate_metrics,
        show_mean=show_mean,
        show_peak=show_peak,
        curve_colors=curve_colors,
        metric_colors=metric_colors,
        fill_colors=fill_colors,
    )
    base = Path(figure_dir) / f"{Path(filename).stem}_AUC"
    saved = save_figure(fig, base, formats)
    plt.close(fig)
    return auc_values, saved
