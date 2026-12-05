# -*- coding: utf-8 -*-
"""领域数据结构定义。

本模块只描述数据形状与字段含义，不包含任何计算逻辑，供 IO、
处理管线、绘图和 GUI 层共同引用，避免各层各自维护一份隐式约定。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, TypedDict

import numpy as np

# 一个时间窗，单位秒：(开始秒, 结束秒)
Segment = tuple[float, float]


class PpdData(TypedDict, total=False):
    """`read_ppd` 读取 PPD 后返回的字典。

    除下列字段外，还会原样携带 PPD 头信息中的其它键（如 subject_ID、
    date_time、mode、LED_current、volts_per_division）。
    """

    subject_ID: str
    date_time: str
    mode: str
    sampling_rate: float
    analog_1: np.ndarray
    analog_2: np.ndarray
    digital_1: np.ndarray
    digital_2: np.ndarray
    time: np.ndarray


class _SessionSignalsRequired(TypedDict):
    """MAT 中必定存在的字段。"""

    analyzed_files: list[str]
    dff: list[np.ndarray]
    time_axis: list[np.ndarray]
    gcamp: list[np.ndarray]
    isosbestic: list[np.ndarray]
    fitted_isos: list[np.ndarray]


class SessionSignals(_SessionSignalsRequired, total=False):
    """一次批量分析得到的全部信号。

    `dff` 为 1xN 行向量语义，其余信号为 Nx1 列向量语义，具体形状在
    `photokit.io.mat.save_session_mat` 中确定。`params` 为可选字段。
    """

    params: dict[str, Any]


class Stage1Result(TypedDict, total=False):
    """第一段处理管线的返回结果。

    ``input_dir`` 是输出基准目录（首个输入文件所在目录），
    ``input_files`` 是实际处理的 .ppd 文件列表。
    """

    cancelled: bool
    input_dir: Path
    input_files: list[Path]
    figure_dir: Path
    mat_file: Path
    figures: list[Path]
    data: SessionSignals
    errors: list[str]


class Stage2Result(TypedDict, total=False):
    """第二段分析管线的返回结果。

    ``auc`` / ``mean`` / ``peak`` 的形状都是 (文件数, 时间段数)。
    ``peak_count`` 只在给定阈值时存在，``peak_threshold`` 为 None 表示
    本次运行未统计峰数量。
    """

    cancelled: bool
    mat_file: Path
    figure_dir: Path
    figures: list[Path]
    excel: Path
    auc: np.ndarray
    mean: np.ndarray
    peak: np.ndarray
    peak_count: np.ndarray
    peak_threshold: float | None
    annotate_metrics: bool
    show_mean: bool
    show_peak: bool
    headers: list[str]
    filenames: list[str]
    data: dict[str, Any]
