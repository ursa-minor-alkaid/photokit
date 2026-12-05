# -*- coding: utf-8 -*-
"""绘图层：统一样式、Figure 构造与文件保存。

每个绘图模块都提供 `build_*_figure` 与 `plot_*` 两组接口。前者返回
未保存的 Figure，供 GUI 嵌入；后者保持原有的保存与关闭行为。

线宽、字号、标注位置等版式参数固定在本层的模块级常量里；颜色属于
用户可见参数，默认值在 `photokit.config.defaults`，由调用方按需传入。
"""

from photokit.plotting.auc import (
    PASTEL_COLORS,
    build_auc_figure,
    plot_auc_figure,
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
    "hide_top_right_spines",
    "plot_auc_figure",
    "plot_preprocessing_figure",
    "save_figure",
    "segment_colors",
]
