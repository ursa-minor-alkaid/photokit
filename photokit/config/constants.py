# -*- coding: utf-8 -*-
"""全局常量。

集中存放输出目录名、文件命名规则以及固定的信号处理参数。这里的取值
与用户可调参数无关，改这些值会改变整套流程的默认行为，因此只允许放
真正的常量；用户可见的默认参数见 `photokit.config.defaults`。
"""

from __future__ import annotations

from typing import Final

# 输出目录与文件命名
PREPROCESSING_FIGURE_DIR: Final = "Figures_Preprocessing"
AUC_FIGURE_DIR: Final = "Figures_AUC_Analysis"

# MAT 自动命名规则：BatchAnalysis_15min_Data.mat。
# 只在用户没有显式指定输出路径时使用，不再是特殊分支。
MAT_NAME_TEMPLATE: Final = "BatchAnalysis_{minutes}min_Data.mat"
MAT_SUFFIX: Final = ".mat"

# Excel 默认文件名（与 MAT 同目录）
DEFAULT_EXCEL_NAME: Final = "AUC_Results.xlsx"
EXCEL_SUFFIX: Final = ".xlsx"

# 输入文件
PPD_SUFFIX: Final = ".ppd"

# 导出格式
SUPPORTED_FIGURE_FORMATS: Final = frozenset({"png", "eps"})
DEFAULT_FIGURE_DPI: Final = 100

# 预处理固定参数（不开放给用户）
# 偶数阶中值窗在边界处左右截短；低通必须满足 cutoff < 降采样后采样率 / 2。
DEFAULT_MEDFILT_ORDER: Final = 20
DEFAULT_LOWPASS_ORDER: Final = 2
DEFAULT_LOWPASS_CUTOFF_HZ: Final = 10.0
PREPROCESSING_BUFFER_SECONDS: Final = 10.0

# Excel 导出
EXCEL_SHEET_TITLE: Final = "Sheet1"
EXCEL_FILENAME_COLUMN: Final = "Filename"
MEAN_SHEET_TITLE: Final = "Mean"
PEAK_SHEET_TITLE: Final = "Peak"
PEAK_COUNT_SHEET_TITLE: Final = "PeakCount"
PARAMS_SHEET_TITLE: Final = "Params"
PARAMS_COLUMN_TITLES: Final = ("Parameter", "Value")
