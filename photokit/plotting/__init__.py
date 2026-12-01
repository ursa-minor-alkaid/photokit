# -*- coding: utf-8 -*-
"""绘图层：统一样式、Figure 构造与文件保存。

每个绘图模块都提供 `build_*_figure` 与 `plot_*` 两组接口。前者返回
未保存的 Figure，供 GUI 嵌入；后者保持原有的保存与关闭行为。

所有外观参数都是本层的模块级常量，不出现在函数签名里——绘图样式不
属于分析结果，统一为一套取值，要换风格只改一处。
"""

from photokit.plotting.auc import (
    PASTEL_COLORS,
    build_auc_figure,
    build_summary_figure,
    plot_auc_figure,
    plot_summary,
    segment_colors,
)
from photokit.plotting.preprocessing import (
    build_preprocessing_figure,
    plot_preprocessing_figure,
)
from photokit.plotting.style import apply_style, hide_top_right_spines, save_figure

__all__ = [
    "PASTEL_COLORS",
    "apply_style",
    "build_auc_figure",
    "build_preprocessing_figure",
    "build_summary_figure",
    "hide_top_right_spines",
    "plot_auc_figure",
    "plot_preprocessing_figure",
    "plot_summary",
    "save_figure",
    "segment_colors",
]
