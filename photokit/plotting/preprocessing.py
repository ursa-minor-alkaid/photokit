# -*- coding: utf-8 -*-
"""第一段预处理结果绘图。

绘图拆成两步：

    build_preprocessing_figure  只构造 Figure，不落盘
    plot_preprocessing_figure   构造并保存为文件

GUI 可以直接取 Figure 嵌入画布，命令行仍走保存流程。

颜色由调用方按 `photokit.config.defaults` 的默认值给出，可在界面上
修改；线宽、图例位置与版式仍固定在本模块的常量里。
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from photokit.config.defaults import DEFAULT_STAGE1_CURVE_COLORS
from photokit.plotting.style import hide_top_right_spines, save_figure
from photokit.processing.preprocessing import PreprocessedTrace
from photokit.utils.colors import normalize_color_mapping
from photokit.utils.formatting import format_minutes

# ---- 固定版式（不开放调节）------------------------------------------------
FIGURE_SIZE = (12.0, 8.0)
SUBPLOT_MARGINS = {
    "left": 0.08,
    "right": 0.98,
    "top": 0.94,
    "bottom": 0.08,
    "hspace": 0.30,
}
GCAMP_WIDTH = 1.0
ISOSBESTIC_WIDTH = 0.5
FITTED_ISOS_WIDTH = 1.0
DFF_WIDTH = 1.5
ZERO_LINE_WIDTH = 0.8
LEGEND_LOCATION = "best"
# ---------------------------------------------------------------------------


def build_preprocessing_figure(
    filename: str,
    trace: PreprocessedTrace,
    total_minutes: float,
    curve_colors: Mapping[str, str] | None = None,
) -> Figure:
    """构造单只动物的原始信号与 dF/F 双联图。

    Args:
        filename: 原始 PPD 文件名，用于标题。
        trace: 预处理结果。
        total_minutes: 分析时长，用于设置横轴范围。
        curve_colors: 曲线颜色，键为 ``gcamp`` / ``isosbestic`` /
            ``fitted_isos`` / ``dff`` / ``zero_line``；缺失或非法时回落
            默认值。

    Returns:
        未保存的 Matplotlib Figure，由调用方负责保存或关闭。
    """
    colors = normalize_color_mapping(curve_colors, DEFAULT_STAGE1_CURVE_COLORS)
    time_seconds = trace.time_seconds
    # 上图画原始电压与对照拟合，下图只展示最终 dF/F，避免混淆处理阶段。
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=FIGURE_SIZE, dpi=100)
    fig.subplots_adjust(**SUBPLOT_MARGINS)

    ax1.plot(
        time_seconds,
        trace.gcamp,
        color=colors["gcamp"],
        linewidth=GCAMP_WIDTH,
        label="GCaMP (470)",
    )
    ax1.plot(
        time_seconds,
        trace.isosbestic,
        color=colors["isosbestic"],
        linewidth=ISOSBESTIC_WIDTH,
        label="Isosbestic (415)",
    )
    ax1.plot(
        time_seconds,
        trace.fitted_isos,
        color=colors["fitted_isos"],
        linewidth=FITTED_ISOS_WIDTH,
        label="Fitted Isos",
    )
    ax1.set_title(f"{filename} - Raw Signals", fontsize=11, fontweight="bold")
    ax1.set_ylabel("Voltage (V)")
    ax1.set_xlim(0, total_minutes * 60.0)
    ax1.legend(loc=LEGEND_LOCATION)
    hide_top_right_spines(ax1)

    ax2.plot(
        time_seconds,
        trace.dff,
        color=colors["dff"],
        linewidth=DFF_WIDTH,
    )
    ax2.axhline(
        0.0,
        color=colors["zero_line"],
        linestyle=":",
        linewidth=ZERO_LINE_WIDTH,
    )
    ax2.set_title(
        f"dF/F (%) - Total {format_minutes(total_minutes)} min",
        fontsize=11,
        fontweight="bold",
    )
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("dF/F (%)")
    ax2.set_xlim(0, total_minutes * 60.0)
    hide_top_right_spines(ax2)
    return fig


def preprocessing_figure_stem(filename: str) -> str:
    """预处理图文件名前缀，不含目录与扩展名。

    Args:
        filename: 录制文件名，可带 ``.ppd`` 后缀。

    Returns:
        形如 ``mouse-A_Preprocess`` 的前缀。
    """
    return f"{Path(filename).stem}_Preprocess"


def plot_preprocessing_figure(
    filename: str,
    trace: PreprocessedTrace,
    total_minutes: float,
    figure_dir: str | Path,
    formats: Sequence[str],
    curve_colors: Mapping[str, str] | None = None,
) -> list[Path]:
    """绘制并保存单只动物的预处理图。

    Returns:
        实际生成的图片路径列表。
    """
    fig = build_preprocessing_figure(
        filename, trace, total_minutes, curve_colors=curve_colors
    )
    base = Path(figure_dir) / preprocessing_figure_stem(filename)
    saved = save_figure(fig, base, formats)
    plt.close(fig)
    return saved
