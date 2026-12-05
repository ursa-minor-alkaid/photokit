# -*- coding: utf-8 -*-
"""信号处理层：纯计算，无文件读写与绘图。"""

from photokit.processing.auc import (
    compute_auc_row,
    compute_stats_row,
    integrate_auc,
    segment_mask,
)
from photokit.processing.preprocessing import (
    PreprocessedTrace,
    preprocess_traces,
)

__all__ = [
    "PreprocessedTrace",
    "compute_auc_row",
    "compute_stats_row",
    "integrate_auc",
    "preprocess_traces",
    "segment_mask",
]
