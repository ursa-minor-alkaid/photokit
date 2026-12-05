# -*- coding: utf-8 -*-
"""用户可见参数的默认值。

参数解耦后只保留一个 stage1 与一个 stage2。这里定义的那一份取值就是
两段流程唯一的默认值，GUI、CLI 与 API 共用，避免三处各写一份。

颜色属于用户可见参数，因此默认配色也放在这里；线宽、字号、标注位置等
版式细节仍固定在 `photokit.plotting` 的模块级常量中。
"""

from __future__ import annotations

from typing import Final

from photokit.models import Segment

# --------------------------------------------------------------------------
# 第一段：PPD 预处理
# --------------------------------------------------------------------------
DEFAULT_TOTAL_MINUTES: Final = 15.0
# 默认降采样后应保留高于 20 Hz 的采样率，才能使用 10 Hz 低通。
DEFAULT_COMBINE_EVERY_N: Final = 5
# 偶数平滑跨度在计算时自动减 1，使窗口以当前样本为中心。
DEFAULT_SMOOTH_SPAN: Final = 10
DEFAULT_FIT_METHOD: Final = "ols"
DEFAULT_SAVE_PARAMS: Final = True

FIT_METHOD_CHOICES: Final = ("ols", "irls")

# --------------------------------------------------------------------------
# 第二段：分段 AUC
# --------------------------------------------------------------------------
# 与默认 15 min 对齐的三段；段名直接成为 Excel 列头。
DEFAULT_SEGMENTS: Final[tuple[Segment, ...]] = (
    (0.0, 300.0),
    (300.0, 600.0),
    (600.0, 900.0),
)
DEFAULT_SEGMENT_NAMES: Final[tuple[str, ...]] = ("0-5min", "5-10min", "10-15min")
# 峰数量默认不统计；只有勾选复选框或给出 --peak-threshold 时才输出。
DEFAULT_COUNT_PEAKS: Final = False
DEFAULT_PEAK_THRESHOLD: Final = 2.0
# 默认在分段图上标注均值、峰值与峰数量。
DEFAULT_ANNOTATE_METRICS: Final = True
# 均值与峰值各自的显示开关，默认都与当前行为一致（显示）。
DEFAULT_SHOW_MEAN: Final = True
DEFAULT_SHOW_PEAK: Final = True

# --------------------------------------------------------------------------
# 颜色（用户可见）
# --------------------------------------------------------------------------
# 第一段双联图的曲线与零线，取值由原绘图层浮点常量换算而来。
DEFAULT_STAGE1_CURVE_COLORS: Final[dict[str, str]] = {
    "gcamp": "#00BF33",
    "isosbestic": "#0026D9",
    "fitted_isos": "#00B3BF",
    "dff": "#1AA640",
    "zero_line": "#000000",
}
# 第二段分段 AUC 图的曲线、零线与段间分界线。
DEFAULT_STAGE2_CURVE_COLORS: Final[dict[str, str]] = {
    "full_line": "#333333",
    "zero_line": "#000000",
    "separator": "#000000",
}
# 第二段各指标的标注文字颜色，可按指标独立设置。
DEFAULT_STAGE2_METRIC_COLORS: Final[dict[str, str]] = {
    "auc_text": "#000000",
    "mean_text": "#000000",
    "peak_text": "#000000",
    "count_text": "#000000",
}
# 各段 AUC 面积的填充色，段数超过长度时循环取色。
DEFAULT_SEGMENT_FILL_COLORS: Final[tuple[str, ...]] = (
    "#CCCCFF",
    "#CCFFCC",
    "#FFE6CC",
)
# 预设色板：界面下拉菜单用，名称只用于提示。
PRESET_COLORS: Final[tuple[tuple[str, str], ...]] = (
    ("黑", "#000000"),
    ("深灰", "#333333"),
    ("浅灰", "#999999"),
    ("白", "#FFFFFF"),
    ("红", "#D62728"),
    ("橙", "#FF7F0E"),
    ("黄", "#F2C200"),
    ("绿", "#2CA02C"),
    ("青", "#17BECF"),
    ("蓝", "#1F77B4"),
    ("紫", "#9467BD"),
    ("粉", "#E377C2"),
    ("棕", "#8C564B"),
    ("淡蓝", "#CCCCFF"),
    ("淡绿", "#CCFFCC"),
    ("淡橙", "#FFE6CC"),
)

# --------------------------------------------------------------------------
# 共用
# --------------------------------------------------------------------------
DEFAULT_FIGURE_FORMAT: Final = "png"
FIGURE_FORMAT_CHOICES: Final = ("png", "eps", "both")
