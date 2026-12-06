# -*- coding: utf-8 -*-
"""photokit：光纤光度法钙信号预处理与分析。

包内分层：

    config     常量与用户参数默认值
    models     领域数据结构
    numerics   滤波、平滑、积分与稳健回归
    io         PPD / MAT / Excel 读写
    processing 纯信号处理算法
    plotting   统一样式、Figure 构造与保存
    pipelines  两段处理流程编排
    ui         进度汇报与文件选择对话框
    cli        命令行入口

只有两段流程。所有影响结果的参数都是显式关键字参数，绘图样式固定在
绘图层。

典型用法：

    from photokit import run_stage1, run_stage2
    result = run_stage1(input_dir=r"D:\\data\\mouse01")
    result = run_stage2(mat_file=result["mat_file"])
"""

from __future__ import annotations

from photokit.config import defaults
from photokit.models import PpdData, Segment, SessionSignals
from photokit.pipelines.stage1 import run_stage1
from photokit.pipelines.stage2 import run_stage2
from photokit.ui.reporting import (
    ConsoleReporter,
    ProgressReporter,
    SilentReporter,
)

__version__ = "0.2.1"

__all__ = [
    "ConsoleReporter",
    "PpdData",
    "ProgressReporter",
    "Segment",
    "SessionSignals",
    "SilentReporter",
    "__version__",
    "defaults",
    "run_stage1",
    "run_stage2",
]
