# -*- coding: utf-8 -*-
"""端到端自检。

生成合成 PPD 文件，跑完两段流程，检查：

    - 滤波与平滑函数的边界行为
    - PPD 读写
    - 第一段：默认参数、自定义参数、输出路径规则、MAT Params 落盘
    - 第一段：文件与文件夹混合输入、同名去歧义、自定义图片目录
    - 第二段：默认分段、自定义分段、段名即表头、Excel Params 表
    - 第二段：自定义图片输出目录
    - AUC / 均值 / 峰值 / 峰数量是否等于对 MAT 中 dF/F 独立计算的结果
    - 图片是否成功生成
    - 颜色规范化、绘图取色、管线透传与界面颜色控件
    - 主窗口菜单结构、「刷新窗口」动作与默认折叠状态
    - 预览缩放滑块的时间窗映射（未安装 PySide6 时跳过）

用法：
    python -m tests.e2e            # 在临时目录中测试，结束后删除
    python -m tests.e2e --keep     # 保留临时目录，便于查看图片
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path
from typing import Sequence

import numpy as np
from openpyxl import load_workbook
from scipy.signal import find_peaks

from photokit.config.constants import (
    EXCEL_SHEET_TITLE,
    MEAN_SHEET_TITLE,
    PARAMS_SHEET_TITLE,
    PEAK_COUNT_SHEET_TITLE,
    PEAK_SHEET_TITLE,
)
from photokit.config.defaults import DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES
from photokit.io.mat import load_session_mat, save_session_mat
from photokit.io.ppd import read_ppd, write_ppd
from photokit.numerics.signals import (
    count_local_maxima_above,
    median_filter_truncated,
    moving_average,
    trapezoid_integral,
)
from photokit.pipelines.stage1 import run_stage1
from photokit.pipelines.stage2 import run_stage2


def _make_ppd(path: Path, seed: int, duration_seconds: float = 960.0) -> None:
    """构造包含漂白、运动伪影和钙事件的合成录制。

    两个通道共享漂白与运动成分，模拟真实录制中共存的信号与干扰；
    不同文件使用不同随机种子，避免所有录制完全相同。
    """
    # pyPhotometry 常见采样率为 130 Hz；降采样 5 倍后 26 Hz，
    # 10 Hz 低通不会碰到奈奎斯特频率。
    fs = 130.0
    time = np.arange(int(duration_seconds * fs), dtype=float) / fs
    rng = np.random.default_rng(seed)

    bleaching = np.exp(-time / 600.0)
    breathing = 0.01 * np.sin(2 * np.pi * 0.25 * time + 0.3)
    motion = 0.005 * np.sin(2 * np.pi * 0.9 * time) + 0.003 * np.sin(
        2 * np.pi * 1.7 * time + 0.5
    )

    calcium = np.zeros_like(time)
    for start in (120.0, 280.0, 430.0, 610.0, 760.0):
        calcium += 0.02 * np.exp(-0.5 * ((time - start) / 4.0) ** 2)

    gcamp = (
        1.0
        + 0.12 * bleaching
        + 0.010 * np.sin(2 * np.pi * 0.02 * time)
        + motion
        + calcium
        + breathing
        + 0.0004 * rng.standard_normal(time.size)
    )
    isosbestic = (
        0.90
        + 0.10 * bleaching
        + 0.008 * np.sin(2 * np.pi * 0.02 * time + 0.1)
        + 0.9 * motion
        + 0.0004 * rng.standard_normal(time.size)
    )
    write_ppd(path, gcamp, isosbestic, fs, subject_ID=f"selftest-{seed}")


def _check(condition: bool, message: str) -> None:
    """断言单个检查项；失败时立即中止，避免后续检查依赖无效结果。"""
    if not condition:
        raise AssertionError(message)
    print(f"  [通过] {message}")


def _test_helpers() -> None:
    """验证基础数值函数的长度、端点和退化窗口行为。"""
    print("检查滤波与平滑函数 ...")
    ramp = np.arange(1.0, 21.0)
    filtered = median_filter_truncated(ramp, 20)
    _check(filtered.shape == ramp.shape, "中值滤波输出长度不变")

    smooth5 = moving_average(ramp[:10], 5)
    _check(
        np.allclose(smooth5[:3], [1.0, 2.0, 3.0]),
        "滑动平均的端点按对称缩窗处理",
    )
    smooth4 = moving_average(ramp[:10], 4)
    _check(np.allclose(smooth4, ramp[:10]), "滑动平均偶数 span 自动减 1")
    _check(np.allclose(moving_average(ramp, 1), ramp), "span=1 时不平滑")

    peaks = np.array([0.0, 1.0, 0.0, 2.0, 1.0, 0.0])
    _check(
        count_local_maxima_above(peaks, 1.5) == 1,
        "峰数量只统计不低于阈值的局部极大值",
    )
    _check(
        count_local_maxima_above(peaks, 1.0) == 2,
        "峰值等于阈值时计入峰数量",
    )
    _check(
        count_local_maxima_above(np.array([1.0, 2.0, 3.0]), -1.0) == 0,
        "单调序列的端点不计为峰",
    )


def _test_ppd_roundtrip(workdir: Path) -> Path:
    """检查模拟通道的量化精度与采样率元数据能否完整往返。"""
    print("检查 PPD 读写 ...")
    path = workdir / "roundtrip.ppd"
    fs = 100.0
    t = np.arange(200) / fs
    a1 = 1.0 + 0.1 * np.sin(2 * np.pi * t)
    a2 = 0.9 + 0.05 * np.sin(2 * np.pi * t + 0.2)
    write_ppd(path, a1, a2, fs)
    loaded = read_ppd(path)
    _check(loaded["sampling_rate"] == fs, "PPD 采样率读取正确")
    _check(loaded["analog_1"].size == a1.size, "PPD 通道长度读取正确")
    _check(
        np.max(np.abs(loaded["analog_1"] - a1)) < 0.0004,
        "PPD 电压量化误差在 1 个最小刻度内",
    )
    return path


def _test_cli_parsers() -> None:
    """验证可重复参数、布尔开关和默认值能正确进入解析结果。"""
    print("检查命令行解析 ...")
    from photokit.cli.stage1 import build_parser as build_stage1
    from photokit.cli.stage2 import build_parser as build_stage2
    from photokit.cli.stage2 import parse_segments

    args = build_stage1().parse_args(["--total-minutes", "10", "--no-save-params"])
    _check(args.total_minutes == 10.0, "stage1 的 --total-minutes 生效")
    _check(args.save_params is False, "stage1 的 --no-save-params 生效")

    args = build_stage2().parse_args(
        [
            "--segment",
            "0,300",
            "--segment",
            "300,600",
            "--peak-threshold",
            "2.5",
        ]
    )
    _check(
        parse_segments(args.segment) == [(0.0, 300.0), (300.0, 600.0)],
        "stage2 的 --segment 可重复且解析正确",
    )
    _check(args.peak_threshold == 2.5, "stage2 的 --peak-threshold 生效")
    _check(
        build_stage2().parse_args([]).peak_threshold is None,
        "省略 --peak-threshold 时默认不统计峰数量",
    )
    _check(
        build_stage2().parse_args([]).no_annotate is False,
        "默认在分段图上标注指标",
    )
    _check(
        build_stage2().parse_args(["--no-annotate"]).no_annotate is True,
        "stage2 的 --no-annotate 生效",
    )
    _check(
        build_stage2().parse_args([]).show_mean is True
        and build_stage2().parse_args([]).show_peak is True,
        "stage2 默认标注平均值与峰值",
    )
    _check(
        build_stage2().parse_args(["--no-show-mean"]).show_mean is False,
        "stage2 的 --no-show-mean 生效",
    )
    _check(
        build_stage2().parse_args(["--no-show-peak"]).show_peak is False,
        "stage2 的 --no-show-peak 生效",
    )


def _run_stage1_checks(workdir: Path) -> dict:
    """覆盖第一段的默认流程、相对输出路径及可选参数关闭行为。"""
    print("运行第一段 ...")
    data_dir = workdir / "data"
    data_dir.mkdir()
    _make_ppd(data_dir / "mouse-A.ppd", seed=1)
    _make_ppd(data_dir / "mouse-B.ppd", seed=2)

    # 1) 全默认参数：只给输入目录
    result = run_stage1(input_dir=data_dir, figure_formats=["png"])
    _check(result["mat_file"].exists(), "默认参数生成 MAT")
    _check(
        result["mat_file"].name == "BatchAnalysis_15min_Data.mat",
        "默认 MAT 命名为 BatchAnalysis_15min_Data.mat",
    )
    _check(len(result["figures"]) == 2, "两个文件各生成一张预处理图")
    _check(not result["errors"], "默认参数下没有处理错误")
    _check(
        (data_dir / "Figures_Preprocessing" / "mouse-A_Preprocess.png").exists(),
        "预处理图落在 Figures_Preprocessing 目录",
    )

    mat = load_session_mat(result["mat_file"])
    _check(len(mat["analyzed_files"]) == 2, "MAT 中有两个文件")
    _check(mat["dff"][0].size == mat["time_axis"][0].size, "dF/F 与时间轴等长")
    _check(mat["analyzed_files"][0].endswith(".ppd"), "文件名保存正确")

    params = mat["params"]
    _check(isinstance(params, dict), "MAT 中存在 params 字段")
    _check(
        params.get("total_minutes") == 15.0
        and params.get("smooth_span") == 10
        and params.get("fit_method") == "ols",
        "params 记录了有效参数",
    )
    _check(
        params.get("figure_dir", "").endswith("Figures_Preprocessing"),
        "params 记录默认图片目录",
    )
    _check(
        "input_files" in params and "mouse-A.ppd" in params["input_files"],
        "params 记录输入文件路径",
    )
    _check(
        result["figure_dir"] == data_dir / "Figures_Preprocessing",
        "默认图片目录位于输入目录下",
    )
    _check(len(result["input_files"]) == 2, "返回实际处理的文件列表")

    default_samples = mat["dff"][0].size

    # 2) 自定义参数 + 自定义输出路径（相对路径，父目录不存在）
    custom = run_stage1(
        input_dir=data_dir,
        total_minutes=5.0,
        combine_every_n=2,
        smooth_span=0,
        fit_method="irls",
        output_mat="nested/Custom_5min.mat",
        save_params=False,
        figure_formats=["png"],
    )
    _check(
        custom["mat_file"].name == "Custom_5min.mat"
        and custom["mat_file"].parent.name == "nested",
        "output_mat 相对路径按输入目录解析，并自动创建父目录",
    )
    custom_mat = load_session_mat(custom["mat_file"])
    _check(
        custom_mat["dff"][0].size < default_samples,
        "缩短分析时长后 dF/F 采样点变少",
    )
    _check(custom_mat["params"] is None, "关闭 save_params 后 MAT 不含 params")


def _test_input_resolution(workdir: Path) -> None:
    """检查文件与文件夹混合输入、去重与同名去歧义。"""
    print("检查输入解析 ...")
    from photokit.utils.files import disambiguate_names, resolve_input_files

    dir_a = workdir / "group-a"
    dir_b = workdir / "group-b"
    dir_a.mkdir()
    dir_b.mkdir()
    _make_ppd(dir_a / "same.ppd", seed=11, duration_seconds=60.0)
    _make_ppd(dir_b / "same.ppd", seed=12, duration_seconds=60.0)
    _make_ppd(dir_a / "only.ppd", seed=13, duration_seconds=60.0)

    files = resolve_input_files([dir_a, dir_a / "only.ppd", dir_b])
    _check(len(files) == 3, "文件与文件夹混合输入并去重")

    names = disambiguate_names(files)
    _check(
        "group-a_same.ppd" in names and "group-b_same.ppd" in names,
        "同名文件加父目录前缀",
    )
    _check("only.ppd" in names, "不重名的文件保持原名")

    try:
        resolve_input_files([workdir / "not-exist"])
    except ValueError:
        pass
    else:
        raise AssertionError("不存在的输入路径应当报错")


def _test_multi_inputs(workdir: Path) -> None:
    """检查多来源输入、自定义多级图片目录与同名图片命名。"""
    print("运行多来源输入 ...")
    out = workdir / "multi"
    figure_dir = out / "nested" / "figs"
    result = run_stage1(
        input_files=[workdir / "group-a", workdir / "group-b"],
        total_minutes=1.0,
        smooth_span=0,
        output_mat=out / "Merged.mat",
        figure_dir=figure_dir,
        figure_formats=["png"],
    )
    _check(figure_dir.is_dir(), "自定义多级图片目录自动创建")
    _check(result["mat_file"].exists(), "多来源输入生成 MAT")

    mat = load_session_mat(result["mat_file"])
    _check(
        mat["analyzed_files"]
        == ["only.ppd", "group-a_same.ppd", "group-b_same.ppd"],
        "MAT 中的同名文件已按父目录前缀区分",
    )
    _check(
        (figure_dir / "group-a_same_Preprocess.png").exists()
        and (figure_dir / "group-b_same_Preprocess.png").exists()
        and (figure_dir / "only_Preprocess.png").exists(),
        "同名输入生成互不覆盖的图片，不重名的保持原名",
    )
    params = mat["params"]
    _check(
        isinstance(params, dict)
        and Path(params["figure_dir"]) == figure_dir,
        "params 记录自定义图片目录",
    )
    _check(
        "group-a" in params.get("input_files", "")
        and "group-b" in params.get("input_files", ""),
        "params 记录全部输入文件路径",
    )


def _annotation_groups(figure) -> list[str]:
    """把按行绘制的标注按段合并，返回每段的完整文字（按横坐标排序）。

    标注用 ``ax.annotate`` 绘制，文字位置是偏移量，数据锚点在 ``xy``
    上，因此取 ``xy`` 的横坐标分组。
    """
    groups: dict[float, list[str]] = {}
    for text in figure.axes[0].texts:
        anchor = getattr(text, "xy", text.get_position())
        key = round(float(anchor[0]), 3)
        groups.setdefault(key, []).append(text.get_text())
    return ["\n".join(lines) for _, lines in sorted(groups.items())]


def _test_annotation() -> None:
    """检查分段图的指标标注、关闭开关与窄段降级。"""
    print("检查分段图标注 ...")
    from matplotlib import pyplot as plt

    from photokit.plotting.auc import build_auc_figure

    time = np.arange(0.0, 900.0, 0.1)
    dff = np.sin(time / 5.0)
    segments = [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)]

    _, figure = build_auc_figure("ann", time, dff, segments, peak_threshold=0.5)
    texts = _annotation_groups(figure)
    _check(len(texts) == 3, "每个时间段各一条标注")
    _check(all("AUC=" in text for text in texts), "标注包含 AUC")
    _check(
        all("mean=" in text and "peak=" in text for text in texts),
        "标注包含均值与峰值",
    )
    _check(all("(≥" in text for text in texts), "给出阈值时标注峰数量")
    _check(
        all(
            any("mean=" in line and "peak=" in line for line in text.split("\n"))
            for text in texts
        ),
        "默认同色时均值与峰值合并为一行",
    )
    plt.close(figure)

    _, figure = build_auc_figure("ann", time, dff, segments)
    texts = _annotation_groups(figure)
    _check(all("(≥" not in text for text in texts), "未给阈值时不标注峰数量")
    _check(all("mean=" in text for text in texts), "默认标注均值与峰值")
    plt.close(figure)

    _, figure = build_auc_figure(
        "ann", time, dff, segments, annotate_metrics=False
    )
    texts = _annotation_groups(figure)
    _check(
        all(text.startswith("AUC=") and "\n" not in text for text in texts),
        "关闭标注后只保留单行 AUC",
    )
    plt.close(figure)

    _, figure = build_auc_figure(
        "ann", time, dff, [(0.0, 5.0), (5.0, 300.0)], peak_threshold=0.5
    )
    texts = _annotation_groups(figure)
    first = texts[0]
    _check(
        "mean=" not in first and "peak=" in first,
        "窄段只标注 AUC 与峰值",
    )
    plt.close(figure)

    _, figure = build_auc_figure(
        "ann", time, dff, segments, peak_threshold=0.5, show_mean=False
    )
    texts = _annotation_groups(figure)
    _check(all("mean=" not in text for text in texts), "关闭平均值后不标注 mean")
    _check(all("peak=" in text for text in texts), "关闭平均值不影响峰值标注")
    _check(all("(≥" in text for text in texts), "关闭平均值不影响峰数量标注")
    plt.close(figure)

    _, figure = build_auc_figure(
        "ann", time, dff, segments, peak_threshold=0.5, show_peak=False
    )
    texts = _annotation_groups(figure)
    _check(all("peak=" not in text for text in texts), "关闭峰值后不标注 peak")
    _check(
        all("(≥" not in text for text in texts),
        "关闭峰值后同时隐藏峰数量标注",
    )
    _check(all("mean=" in text for text in texts), "关闭峰值不影响平均值标注")
    plt.close(figure)

    _, figure = build_auc_figure(
        "ann", time, dff, segments, show_mean=False, show_peak=False
    )
    texts = _annotation_groups(figure)
    _check(
        all(text.startswith("AUC=") and "\n" not in text for text in texts),
        "两个显示开关都关闭时只标注 AUC",
    )
    plt.close(figure)


def _test_result_table() -> None:
    """离屏检查结果表的表头、数值格式与峰数量列；缺 PySide6 时跳过。"""
    print("检查结果表 ...")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("  [跳过] 未安装 PySide6，无法检查结果表")
        return

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from photokit.gui.widgets import ResultTable

    _app = QApplication.instance() or QApplication([])
    auc = np.array([[1.234, np.nan], [2.0, 3.0]])
    mean = np.array([[0.5, np.nan], [1.0, 1.5]])
    peak = np.array([[9.0, np.nan], [8.0, 7.0]])

    table = ResultTable()
    table.set_result(["a.ppd", "b.ppd"], ["s1", "s2"], auc, mean, peak)
    lines = table.to_tsv().splitlines()
    _check(len(lines) == 3, "结果表行数等于文件数加表头")
    _check(
        lines[0].split("\t") == [
            "文件",
            "s1 · AUC",
            "s1 · Mean",
            "s1 · Peak",
            "s2 · AUC",
            "s2 · Mean",
            "s2 · Peak",
        ],
        "结果表表头按段名与指标展开",
    )
    _check(lines[2].split("\t")[1] == "2.00", "结果表数值保留两位小数")
    _check(lines[1].split("\t")[4] == "", "缺失值写为空单元格")

    table.set_result(
        ["a.ppd", "b.ppd"],
        ["s1", "s2"],
        auc,
        mean,
        peak,
        np.array([[2.0, np.nan], [0.0, 1.0]]),
    )
    _check(
        "s1 · N" in table.to_tsv().splitlines()[0],
        "给出峰数量时增加 N 列",
    )
    table.clear()
    _check(table.to_tsv() == "", "清空后结果表为空")


def _test_zoom_preview() -> None:
    """离屏检查 AUC 预览的横轴缩放滑块；未安装 PySide6 时跳过。"""
    print("检查预览缩放滑块 ...")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("  [跳过] 未安装 PySide6，无法检查预览缩放")
        return

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from photokit.gui.preview import ZoomableFigurePreview
    from photokit.plotting.auc import build_auc_figure

    _app = QApplication.instance() or QApplication([])
    time = np.arange(0.0, 900.0, 0.1)
    dff = np.sin(time / 7.0)
    _, figure = build_auc_figure(
        "zoom", time, dff, [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)]
    )

    preview = ZoomableFigurePreview()
    preview.set_figure(figure, zoomable=True)
    axes = figure.axes[0]
    full_low, full_high = axes.get_xlim()
    _check(
        np.allclose(axes.get_xlim(), (0.0, 910.0), atol=1e-6),
        "预览初始为完整横轴",
    )
    _check(not preview._toolbar.isHidden(), "单文件图显示缩放工具条")
    _check(not preview._pos_slider.isEnabled(), "完整横轴时位置滑块禁用")

    preview._zoom_slider.setValue(preview.ZOOM_STEPS)
    low, high = axes.get_xlim()
    _check(
        np.isclose(
            high - low, (full_high - full_low) * preview.MIN_SPAN_RATIO
        ),
        "缩放滑块拉满后视窗为全长的 1/50",
    )
    _check(preview._pos_slider.isEnabled(), "缩放后位置滑块启用")

    preview._pos_slider.setValue(preview.POSITION_STEPS)
    _, high = axes.get_xlim()
    _check(np.isclose(high, full_high), "位置滑块拉满后视窗贴住右边界")

    preview.reset_view()
    _check(
        np.allclose(axes.get_xlim(), (full_low, full_high)),
        "重置恢复完整横轴",
    )
    preview.clear()

    # 第一段的双联图：上下两个子图必须同步缩放，横轴范围始终一致。
    from photokit.plotting.preprocessing import build_preprocessing_figure
    from photokit.processing.preprocessing import PreprocessedTrace

    trace = PreprocessedTrace(
        time_seconds=time,
        gcamp=np.sin(time / 30.0),
        isosbestic=np.cos(time / 40.0),
        fitted_isos=np.cos(time / 40.0) * 0.5,
        dff=dff,
    )
    dual = build_preprocessing_figure("zoom2", trace, 15.0)
    preview.set_figure(dual, zoomable=True)
    upper, lower = dual.axes
    _check(not preview._toolbar.isHidden(), "双联图显示缩放工具条")
    _check(
        np.allclose(upper.get_xlim(), lower.get_xlim()),
        "双联图初始横轴一致",
    )

    preview._zoom_slider.setValue(preview.ZOOM_STEPS)
    dual_full = 15.0 * 60.0
    _check(
        np.allclose(upper.get_xlim(), lower.get_xlim()),
        "缩放后双联图横轴仍一致",
    )
    _check(
        np.isclose(
            lower.get_xlim()[1] - lower.get_xlim()[0],
            dual_full * preview.MIN_SPAN_RATIO,
        ),
        "双联图缩放后视窗为全长的 1/50",
    )

    preview._pos_slider.setValue(preview.POSITION_STEPS)
    _check(
        np.allclose(upper.get_xlim(), lower.get_xlim()),
        "平移后双联图横轴仍一致",
    )
    _check(
        np.isclose(lower.get_xlim()[1], dual_full),
        "双联图平移到底贴住右边界",
    )

    preview.reset_view()
    _check(
        np.allclose(upper.get_xlim(), (0.0, dual_full))
        and np.allclose(lower.get_xlim(), (0.0, dual_full)),
        "双联图重置恢复完整横轴",
    )
    preview.clear()


def _test_color_config(workdir: Path) -> None:
    """检查颜色规范化、绘图取色与管线透传。"""
    print("检查颜色配置 ...")
    from unittest.mock import patch

    from matplotlib import pyplot as plt
    from matplotlib.colors import to_rgba

    from photokit.config.defaults import (
        DEFAULT_SEGMENT_FILL_COLORS,
        DEFAULT_STAGE1_CURVE_COLORS,
        DEFAULT_STAGE2_CURVE_COLORS,
        DEFAULT_STAGE2_METRIC_COLORS,
    )
    from photokit.io.mat import load_session_mat, save_session_mat
    from photokit.pipelines import stage1 as stage1_module
    from photokit.pipelines import stage2 as stage2_module
    from photokit.pipelines.stage1 import run_stage1
    from photokit.pipelines.stage2 import run_stage2
    from photokit.plotting.auc import build_auc_figure
    from photokit.plotting.preprocessing import build_preprocessing_figure
    from photokit.processing.preprocessing import PreprocessedTrace
    from photokit.utils.colors import (
        normalize_color,
        normalize_color_list,
        normalize_color_mapping,
    )

    # ---- 规范化 ----
    _check(normalize_color("#abc") == "#AABBCC", "三位十六进制补全为大写六位")
    _check(normalize_color("00bf33") == "#00BF33", "缺少井号的六位十六进制可识别")
    _check(normalize_color("red") == "#FF0000", "颜色名规范成十六进制")
    _check(normalize_color("0.5") == "#808080", "灰度串规范成十六进制")
    _check(
        normalize_color("") is None and normalize_color("zzz") is None,
        "空串与非法颜色返回 None",
    )
    _check(
        normalize_color_mapping({"gcamp": "nocolor"}, {"gcamp": "#112233"})
        == {"gcamp": "#112233"},
        "非法颜色回落到默认值",
    )
    _check(
        normalize_color_list(["#010203", "nocolor"], ["#111111", "#222222"])
        == ["#010203", "#222222"],
        "颜色列表按位置回落默认值",
    )

    time = np.arange(0.0, 900.0, 0.1)
    dff = np.sin(time / 5.0)
    segments = [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)]

    # ---- 第一段曲线取色 ----
    trace = PreprocessedTrace(
        time_seconds=time,
        gcamp=np.sin(time / 30.0),
        isosbestic=np.cos(time / 40.0),
        fitted_isos=np.cos(time / 40.0) * 0.5,
        dff=dff,
    )
    stage1_colors = {
        "gcamp": "#010203",
        "isosbestic": "#040506",
        "fitted_isos": "#070809",
        "dff": "#0A0B0C",
        "zero_line": "#0D0E0F",
    }
    figure = build_preprocessing_figure(
        "color", trace, 15.0, curve_colors=stage1_colors
    )
    upper, lower = figure.axes
    _check(
        to_rgba(upper.lines[0].get_color()) == to_rgba("#010203")
        and to_rgba(upper.lines[1].get_color()) == to_rgba("#040506")
        and to_rgba(upper.lines[2].get_color()) == to_rgba("#070809"),
        "第一段原始信号的三条曲线按配置取色",
    )
    _check(
        to_rgba(lower.lines[0].get_color()) == to_rgba("#0A0B0C"),
        "第一段 dF/F 曲线按配置取色",
    )
    _check(
        to_rgba(lower.lines[1].get_color()) == to_rgba("#0D0E0F"),
        "第一段零线按配置取色",
    )
    plt.close(figure)

    # ---- 第二段曲线、填充与标注取色 ----
    curve_colors = {
        "full_line": "#112233",
        "zero_line": "#445566",
        "separator": "#778899",
    }
    metric_colors = {
        "auc_text": "#AA0000",
        "mean_text": "#00AA00",
        "peak_text": "#0000AA",
        "count_text": "#AA00AA",
    }
    fill_colors = ["#101010", "#202020"]
    _, figure = build_auc_figure(
        "color",
        time,
        dff,
        segments,
        peak_threshold=0.5,
        curve_colors=curve_colors,
        metric_colors=metric_colors,
        fill_colors=fill_colors,
    )
    ax = figure.axes[0]
    _check(
        to_rgba(ax.get_lines()[0].get_color()) == to_rgba("#112233"),
        "第二段主曲线按配置取色",
    )
    separators = [
        line
        for line in ax.get_lines()
        if len(line.get_xdata()) == 2
        and len(set(np.ravel(line.get_xdata()))) == 1
    ]
    _check(
        len(separators) == 2
        and all(
            to_rgba(line.get_color()) == to_rgba("#778899")
            for line in separators
        ),
        "段间分界线按配置取色",
    )
    zero_lines = [
        line
        for line in ax.get_lines()
        if len(line.get_xdata()) == 2 and np.allclose(line.get_ydata(), 0.0)
    ]
    _check(
        bool(zero_lines)
        and all(to_rgba(line.get_color()) == to_rgba("#445566") for line in zero_lines),
        "第二段零线按配置取色",
    )
    fills = [collection.get_facecolor()[0] for collection in ax.collections]
    _check(
        np.allclose(fills[0][:3], to_rgba("#101010")[:3])
        and np.allclose(fills[1][:3], to_rgba("#202020")[:3]),
        "各段面积按列表顺序取色",
    )
    _check(
        np.allclose(fills[2][:3], to_rgba("#101010")[:3]),
        "段数超过颜色列表时循环取色",
    )
    texts = ax.texts
    _check(len(texts) == 12, "异色标注按四个指标拆成四行")
    _check(
        to_rgba(texts[0].get_color()) == to_rgba("#AA0000")
        and to_rgba(texts[1].get_color()) == to_rgba("#0000AA")
        and to_rgba(texts[2].get_color()) == to_rgba("#00AA00")
        and to_rgba(texts[3].get_color()) == to_rgba("#AA00AA"),
        "AUC、峰值、均值、峰数量标注各自取色",
    )
    plt.close(figure)

    # ---- 默认外观 ----
    _, figure = build_auc_figure("default", time, dff, segments)
    ax = figure.axes[0]
    _check(
        to_rgba(ax.get_lines()[0].get_color())
        == to_rgba(DEFAULT_STAGE2_CURVE_COLORS["full_line"]),
        "未传颜色时主曲线使用默认配色",
    )
    fills = [collection.get_facecolor()[0] for collection in ax.collections]
    _check(
        all(
            np.allclose(
                fills[index][:3], to_rgba(DEFAULT_SEGMENT_FILL_COLORS[index])[:3]
            )
            for index in range(len(segments))
        ),
        "未传颜色时各段使用默认填充色",
    )
    default_texts = _annotation_groups(figure)
    _check(
        all("mean=" in text and "peak=" in text for text in default_texts),
        "默认标注仍包含均值与峰值",
    )
    figure = build_preprocessing_figure("default", trace, 15.0)
    _check(
        to_rgba(figure.axes[0].lines[0].get_color())
        == to_rgba(DEFAULT_STAGE1_CURVE_COLORS["gcamp"]),
        "未传颜色时第一段使用默认配色",
    )
    plt.close(figure)
    plt.close("all")

    # ---- 第二段管线透传 ----
    mat_path = workdir / "color_passthrough.mat"
    save_session_mat(
        mat_path,
        {
            "analyzed_files": ["a.ppd"],
            "dff": [np.sin(np.arange(0.0, 90.0, 0.5))],
            "time_axis": [np.arange(0.0, 90.0, 0.5)],
            "gcamp": [np.ones(180)],
            "isosbestic": [np.ones(180) * 0.9],
            "fitted_isos": [np.ones(180) * 0.9],
        },
    )
    captured: dict = {}
    real_plot = stage2_module.plot_auc_figure

    def spy(*args, **kwargs):
        captured.update(kwargs)
        return real_plot(*args, **kwargs)

    excel_path = workdir / "color_passthrough.xlsx"
    figure_dir = workdir / "color_passthrough_figs"
    with patch.object(stage2_module, "plot_auc_figure", side_effect=spy):
        run_stage2(
            mat_file=mat_path,
            segments=[(0.0, 45.0), (45.0, 90.0)],
            names=["s1", "s2"],
            excel_path=excel_path,
            figure_dir=figure_dir,
            curve_colors=curve_colors,
            metric_colors=metric_colors,
            fill_colors=fill_colors,
        )
    _check(captured.get("curve_colors") == curve_colors, "run_stage2 透传曲线颜色")
    _check(captured.get("metric_colors") == metric_colors, "run_stage2 透传标注颜色")
    _check(captured.get("fill_colors") == fill_colors, "run_stage2 透传填充颜色")
    params = {
        row[0]: row[1]
        for row in _read_sheet(excel_path, PARAMS_SHEET_TITLE)[1:]
    }
    _check(
        json.loads(params["curve_colors"])["full_line"] == "#112233",
        "Excel Params 记录曲线颜色",
    )
    _check(
        json.loads(params["fill_colors"]) == fill_colors,
        "Excel Params 记录填充颜色",
    )

    # ---- 第一段管线透传 ----
    ppd_path = workdir / "color_stage1.ppd"
    _make_ppd(ppd_path, seed=91, duration_seconds=60.0)
    stage1_mat = workdir / "color_stage1.mat"
    stage1_captured: dict = {}
    real_stage1_plot = stage1_module.plot_preprocessing_figure

    def spy_stage1(*args, **kwargs):
        stage1_captured.update(kwargs)
        return real_stage1_plot(*args, **kwargs)

    stage1_colors = {"gcamp": "#0A0B0C", "isosbestic": "nocolor"}
    with patch.object(
        stage1_module, "plot_preprocessing_figure", side_effect=spy_stage1
    ):
        run_stage1(
            input_files=[str(ppd_path)],
            total_minutes=0.5,
            figure_formats=["png"],
            output_mat=stage1_mat,
            figure_dir=workdir / "color_stage1_figs",
            curve_colors=stage1_colors,
        )
    _check(
        stage1_captured.get("curve_colors", {}).get("gcamp") == "#0A0B0C",
        "run_stage1 透传曲线颜色",
    )
    _check(
        stage1_captured.get("curve_colors", {}).get("isosbestic")
        == DEFAULT_STAGE1_CURVE_COLORS["isosbestic"],
        "非法颜色在管线内回落默认值",
    )
    saved_params = load_session_mat(stage1_mat).get("params") or {}
    _check(
        json.loads(saved_params["curve_colors"])["gcamp"] == "#0A0B0C",
        "MAT Params 记录曲线颜色",
    )
    plt.close("all")


def _test_color_widgets() -> None:
    """离屏检查颜色字段、配置面板与改色后的视窗保持；缺 PySide6 时跳过。"""
    print("检查颜色控件 ...")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("  [跳过] 未安装 PySide6，无法检查颜色控件")
        return

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from photokit.config.defaults import (
        DEFAULT_STAGE1_CURVE_COLORS,
        DEFAULT_STAGE2_CURVE_COLORS,
        DEFAULT_STAGE2_METRIC_COLORS,
    )
    from photokit.gui.colors import ColorConfigPanel, ColorField, ColorGroup
    from photokit.gui.preview import ZoomableFigurePreview
    from photokit.plotting.auc import build_auc_figure

    _app = QApplication.instance() or QApplication([])

    # ---- 单行颜色字段 ----
    field = ColorField("测试", "#112233")
    events: list[str] = []
    field.changed.connect(events.append)
    field._edit.setText("#AABBCC")
    field._edit.editingFinished.emit()
    _check(
        field.value() == "#AABBCC" and events == ["#AABBCC"],
        "手动输入合法颜色后立即生效",
    )
    field._edit.setText("zzz")
    field._edit.editingFinished.emit()
    _check(
        field.value() == "#AABBCC" and field._edit.text() == "#AABBCC",
        "非法输入失焦后回滚且不改变颜色",
    )
    field.set_value("#010203")
    _check(
        field.value() == "#010203" and len(events) == 1,
        "批量写入颜色不触发变更信号",
    )

    # ---- 配置面板 ----
    groups = (
        ColorGroup(
            key="curves",
            title="曲线",
            labels=("A", "B"),
            keys=("a", "b"),
            defaults=("#111111", "#222222"),
        ),
        ColorGroup(
            key="fill",
            title="填充",
            defaults=("#AAAAAA", "#BBBBBB"),
            dynamic=True,
        ),
    )
    panel = ColorConfigPanel(groups)
    _check(
        panel.values() == {"a": "#111111", "b": "#222222"},
        "颜色面板按默认值初始化",
    )
    panel.apply_payload(
        {"values": {"a": "nocolor", "b": "#0B0C0D"}, "fill": ["#010101"]}
    )
    _check(
        panel.values()["a"] == "#111111" and panel.values()["b"] == "#0B0C0D",
        "恢复配置时非法项回落默认值",
    )
    _check(panel.list_values("fill") == ["#010101"], "按段颜色列表可恢复")
    panel.set_list_labels("fill", ["第 1 段", "第 2 段", "第 3 段"])
    _check(
        panel.list_values("fill")[1:] == ["#BBBBBB", "#AAAAAA"],
        "分段增加时按默认色板补齐颜色",
    )
    panel.set_list_labels("fill", ["第 1 段"])
    panel.set_list_labels("fill", ["第 1 段", "第 2 段", "第 3 段"])
    _check(
        panel.list_values("fill")[1] == "#BBBBBB",
        "分段减少再增加后历史颜色保留",
    )

    # ---- 改色后保持缩放视窗 ----
    time = np.arange(0.0, 900.0, 0.1)
    dff = np.sin(time / 7.0)
    _, first = build_auc_figure(
        "zoom", time, dff, [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)]
    )
    preview = ZoomableFigurePreview()
    preview.set_figure(first, zoomable=True)
    preview._zoom_slider.setValue(400)
    preview._pos_slider.setValue(200)
    window = preview.current_window()
    _, second = build_auc_figure(
        "zoom", time, dff, [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)]
    )
    preview.set_figure(second, zoomable=True)
    preview.restore_window(*window)
    _check(
        np.allclose(second.axes[0].get_xlim(), (window[0], window[0] + window[1])),
        "改色重建后恢复原缩放视窗",
    )
    preview.clear()

    # ---- 面板结构 ----
    from unittest.mock import patch

    from photokit.gui import panels as panels_module

    with patch.object(panels_module, "_SETTINGS_ORG", "PhotokitTest"), patch.object(
        panels_module, "_SETTINGS_APP", "ColorConfigTest"
    ):
        stage2 = panels_module.Stage2Panel()
        _check(
            stage2._right_split.count() == 4,
            "第二段右栏包含预览、颜色、结果表与日志四块",
        )
        expected = {**DEFAULT_STAGE2_CURVE_COLORS, **DEFAULT_STAGE2_METRIC_COLORS}
        _check(stage2._colors.values() == expected, "第二段颜色项覆盖曲线与全部指标")
        _check(
            len(stage2._colors.list_values("fill_colors")) >= 3,
            "默认三段各有填充颜色行",
        )

        stage2.resize(1200, 900)
        stage2.show()
        QApplication.processEvents()
        # 日志默认收起，先展开再收起，检查折叠后其余面板仍保有最小高度。
        stage2._toggle_log()
        stage2._toggle_log()
        sizes = stage2._right_split.sizes()
        if sum(sizes) > 0:
            _check(
                sizes[2] >= 120,
                "折叠日志后结果表高度不小于最小值",
            )

        # 改色后按内存数据重画，预览曲线取到新颜色。
        stage2._result = {
            "data": {
                "analyzed_files": ["a.ppd"],
                "time_axis": [time],
                "dff": [dff],
            },
            "segments": [(0.0, 300.0), (300.0, 600.0), (600.0, 900.0)],
            "peak_threshold": None,
            "annotate_metrics": True,
        }
        stage2._preview_combo.addItem("a.ppd")
        stage2._preview_combo.setCurrentIndex(0)
        stage2._colors._fields["full_line"].set_value("#00FF00", emit=True)
        stage2._color_timer.stop()
        stage2._apply_color_change()
        _check(
            stage2._preview._figure.axes[0].get_lines()[0].get_color() == "#00FF00",
            "改色后预览按新颜色重建",
        )
        stage2._colors.reset_defaults()
        stage2._color_timer.stop()
        stage2._apply_color_change()
        _check(
            stage2._preview._figure.axes[0].get_lines()[0].get_color()
            == DEFAULT_STAGE2_CURVE_COLORS["full_line"],
            "恢复默认后预览回到默认配色",
        )
        stage2.close()

        stage1 = panels_module.Stage1Panel()
        _check(
            stage1._right_split.count() == 3,
            "第一段右栏包含预览、颜色配置与日志三块",
        )
        stage1_values = stage1._colors.values()
        _check(
            set(stage1_values) == set(DEFAULT_STAGE1_CURVE_COLORS)
            and all(
                stage1_values[key] == DEFAULT_STAGE1_CURVE_COLORS[key]
                for key in DEFAULT_STAGE1_CURVE_COLORS
            ),
            "第一段颜色项覆盖全部曲线与零线",
        )
        stage1.close()


def _test_main_window() -> None:
    """离屏检查菜单结构、默认折叠状态与刷新、重载动作。"""
    print("检查主窗口菜单 ...")
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("  [跳过] 未安装 PySide6，无法检查主窗口")
        return

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from unittest.mock import patch

    from photokit.gui import panels as panels_module
    from photokit.gui.main_window import MainWindow

    _app = QApplication.instance() or QApplication([])

    with patch.object(panels_module, "_SETTINGS_ORG", "PhotokitTest"), patch.object(
        panels_module, "_SETTINGS_APP", "MainWindowTest"
    ):
        window = MainWindow()
        window.show()
        _app.processEvents()

        titles = [action.text() for action in window.menuBar().actions()]
        _check(
            titles == ["文件(&F)", "设置(&S)", "帮助(&H)"],
            "菜单顺序为文件、设置、帮助",
        )
        file_menu = window.menuBar().actions()[0].menu()
        file_texts = [action.text() for action in file_menu.actions()]
        _check(
            file_texts == ["选择数据…"],
            "文件菜单只保留选择数据，退出已移出",
        )

        settings_menu = window.menuBar().actions()[1].menu()
        settings_actions = settings_menu.actions()
        settings_texts = [
            action.text() for action in settings_actions if not action.isSeparator()
        ]
        _check(
            settings_texts == ["刷新窗口", "重载程序", "退出"],
            "设置菜单依次为刷新窗口、重载程序、退出",
        )
        _check(
            settings_actions[-2].isSeparator()
            and settings_actions[-1].text() == "退出",
            "退出位于设置菜单最底部并带分隔线",
        )
        refresh_action = settings_actions[0]
        reload_action = settings_actions[1]
        quit_action = settings_actions[-1]
        from PySide6.QtGui import QKeySequence

        _check(
            quit_action.shortcut()
            == QKeySequence(QKeySequence.StandardKey.Quit),
            "退出保留原有退出快捷键",
        )

        _check(
            window.stage2_panel._segment_panel._title.text() == "时间段",
            "时间段面板标题不再附带区间说明",
        )

        _check(
            window.stage1_panel._log_panel.is_collapsed()
            and window.stage2_panel._log_panel.is_collapsed(),
            "两段运行日志默认收起",
        )
        _check(
            window.stage1_panel._color_panel.is_collapsed()
            and window.stage2_panel._color_panel.is_collapsed(),
            "两段颜色配置默认收起",
        )

        # 颜色配置折叠交互可用：展开后内容可见，再收起恢复标题条。
        window.stage2_panel._color_fold_button.click()
        _app.processEvents()
        _check(
            not window.stage2_panel._color_panel.is_collapsed(),
            "点击后分段 AUC 颜色配置可展开",
        )
        window.stage2_panel._color_fold_button.click()
        _app.processEvents()
        _check(
            window.stage2_panel._color_panel.is_collapsed(),
            "再次点击分段 AUC 颜色配置可收起",
        )

        refresh_action.trigger()
        _app.processEvents()
        _check(
            "已刷新" in window.statusBar().currentMessage(),
            "刷新窗口后状态栏给出提示",
        )
        _check(window.tabs.count() == 2, "刷新后仍保留两个阶段标签页")

        reload_action.trigger()
        _app.processEvents()
        _check(
            "已重载" in window.statusBar().currentMessage(),
            "重载程序后状态栏给出成功提示",
        )
        _check(
            window.tabs.count() == 2 and window.isVisible(),
            "重载后窗口与阶段标签页保持可用",
        )

        # 日志折叠交互保持可用：展开后内容可见，再收起恢复标题条。
        window.stage1_panel._toggle_log()
        _check(
            not window.stage1_panel._log_panel.is_collapsed(),
            "点击后运行日志可展开",
        )
        window.stage1_panel._toggle_log()
        _check(
            window.stage1_panel._log_panel.is_collapsed(),
            "再次点击运行日志可收起",
        )
        window.close()


def _read_sheet(path: Path, title: str):
    """读取指定工作表，返回不含表头的原始行元组。"""
    workbook = load_workbook(path, data_only=True)
    sheet = workbook[title]
    return list(sheet.iter_rows(values_only=True))


def _run_stage2_checks(workdir: Path) -> None:
    """核对第二段的默认输出、各指标数值、参数表和自定义分段。"""
    print("运行第二段 ...")
    data_dir = workdir / "data"
    mat_file = data_dir / "BatchAnalysis_15min_Data.mat"
    mat = load_session_mat(mat_file)

    # 1) 默认分段与默认段名
    result = run_stage2(mat_file=mat_file, figure_formats=["png"])
    _check(result["excel"].exists(), "默认参数生成 Excel")
    _check(
        result["excel"].name == "AUC_Results.xlsx",
        "默认 Excel 命名为 AUC_Results.xlsx",
    )
    _check(len(result["figures"]) == 2, "两个文件各生成一张 AUC 图")
    _check(
        result["peak_threshold"] is None and result["peak_count"] is None,
        "默认不统计峰数量",
    )

    headers = result["headers"]
    _check(
        tuple(headers) == DEFAULT_SEGMENT_NAMES,
        "Excel 列头即默认段名（0-5min / 5-10min / 10-15min）",
    )

    rows = _read_sheet(result["excel"], EXCEL_SHEET_TITLE)
    _check(tuple(rows[0]) == ("Filename", *DEFAULT_SEGMENT_NAMES), "Excel 表头正确")
    _check(len(rows) - 1 == 2, "Excel 行数正确")

    mean_rows = _read_sheet(result["excel"], MEAN_SHEET_TITLE)
    peak_rows = _read_sheet(result["excel"], PEAK_SHEET_TITLE)
    _check(
        tuple(mean_rows[0]) == ("Filename", *DEFAULT_SEGMENT_NAMES),
        "Mean 表表头与 AUC 表一致",
    )
    _check(
        tuple(peak_rows[0]) == ("Filename", *DEFAULT_SEGMENT_NAMES),
        "Peak 表表头与 AUC 表一致",
    )
    sheet_names = load_workbook(result["excel"]).sheetnames
    _check(
        PEAK_COUNT_SHEET_TITLE not in sheet_names,
        "未给出阈值时不输出 PeakCount 表",
    )

    for file_index in range(2):
        t = mat["time_axis"][file_index]
        y = mat["dff"][file_index]
        for segment_index, (start, end) in enumerate(DEFAULT_SEGMENTS):
            # 独立按左闭右开区间重算各项指标，核对管线返回的矩阵；
            # 同时检查 Excel 中的数值，覆盖计算、传递和落盘三个环节。
            mask = (t >= start) & (t < end)
            has_samples = bool(np.any(mask))
            expected = (
                trapezoid_integral(y[mask], t[mask] / 60.0) if has_samples else np.nan
            )
            expected_mean = float(np.mean(y[mask])) if has_samples else np.nan
            expected_peak = float(np.nanmax(y[mask])) if has_samples else np.nan
            actual = result["auc"][file_index, segment_index]
            _check(
                np.isclose(actual, expected, rtol=0, atol=1e-10),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段 AUC 与重新积分一致",
            )
            excel_value = rows[file_index + 1][1 + segment_index]
            _check(
                np.isclose(float(excel_value), expected, rtol=0, atol=1e-10),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段 Excel 数值正确",
            )
            _check(
                np.isclose(
                    result["mean"][file_index, segment_index],
                    expected_mean,
                    rtol=0,
                    atol=1e-12,
                ),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段均值正确",
            )
            _check(
                np.isclose(
                    float(mean_rows[file_index + 1][1 + segment_index]),
                    expected_mean,
                    rtol=0,
                    atol=1e-12,
                ),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段 Excel 均值正确",
            )
            _check(
                np.isclose(
                    result["peak"][file_index, segment_index],
                    expected_peak,
                    rtol=0,
                    atol=1e-12,
                ),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段峰值正确",
            )
            _check(
                np.isclose(
                    float(peak_rows[file_index + 1][1 + segment_index]),
                    expected_peak,
                    rtol=0,
                    atol=1e-12,
                ),
                f"文件 {file_index + 1} 第 {segment_index + 1} 段 Excel 峰值正确",
            )

    param_rows = _read_sheet(result["excel"], PARAMS_SHEET_TITLE)
    _check(param_rows[0] == ("Parameter", "Value"), "Excel 含 Params 表")
    params = {row[0]: row[1] for row in param_rows[1:]}
    _check(
        {"mat_file", "segments", "segment_names", "figure_formats", "figure_dir"}
        <= set(params),
        "Params 表记录了分段、格式与图片目录",
    )
    _check(params.get("peak_threshold") == "未统计", "Params 注明未统计峰数量")
    _check(params.get("annotate_metrics") == "是", "Params 记录图中标注开关")
    _check(
        params.get("show_mean") == "是" and params.get("show_peak") == "是",
        "Params 记录均值与峰值显示开关的默认值",
    )

    # 2) 自定义分段与段名、自定义 Excel 路径、给出峰数量阈值
    custom_segments = [(0.0, 120.0), (120.0, 300.0)]
    custom = run_stage2(
        mat_file=mat_file,
        segments=custom_segments,
        names=["baseline", "stim"],
        excel_path="custom/Result.xlsx",
        figure_formats=["png"],
        figure_dir="custom_figures",
        peak_threshold=1.5,
        show_mean=False,
        show_peak=False,
    )
    _check(
        custom["excel"].name == "Result.xlsx"
        and custom["excel"].parent.name == "custom",
        "excel_path 相对路径按 MAT 目录解析",
    )
    _check(custom["headers"] == ["baseline", "stim"], "自定义段名成为列头")
    _check(
        custom["figure_dir"] == data_dir / "custom_figures"
        and (custom["figure_dir"] / "mouse-A_AUC.png").exists(),
        "自定义图片目录按 MAT 目录解析并自动创建",
    )
    _check(len(custom["auc"][0]) == 2, "AUC 矩阵列数等于段数")
    _check(
        custom["peak_count"] is not None and custom["peak_count"].shape == (2, 2),
        "给出阈值后返回峰数量矩阵",
    )

    custom_rows = _read_sheet(custom["excel"], EXCEL_SHEET_TITLE)
    _check(
        tuple(custom_rows[0]) == ("Filename", "baseline", "stim"),
        "自定义分段写入 Excel 表头",
    )
    count_rows = _read_sheet(custom["excel"], PEAK_COUNT_SHEET_TITLE)
    _check(
        tuple(count_rows[0]) == ("Filename", "baseline", "stim"),
        "PeakCount 表表头与自定义段名一致",
    )

    for file_index in range(2):
        t = mat["time_axis"][file_index]
        y = mat["dff"][file_index]
        for segment_index, (start, end) in enumerate(custom_segments):
            mask = (t >= start) & (t < end)
            segment_values = y[mask]
            peak_positions, _ = find_peaks(segment_values)
            expected_count = int(
                np.count_nonzero(segment_values[peak_positions] >= 1.5)
            )
            _check(
                int(custom["peak_count"][file_index, segment_index])
                == expected_count,
                f"文件 {file_index + 1} 第 {segment_index + 1} 段峰数量与独立统计一致",
            )
            _check(
                int(count_rows[file_index + 1][1 + segment_index])
                == expected_count,
                f"文件 {file_index + 1} 第 {segment_index + 1} 段 Excel 峰数量正确",
            )

    custom_params = {
        row[0]: row[1] for row in _read_sheet(custom["excel"], PARAMS_SHEET_TITLE)[1:]
    }
    _check(
        np.isclose(float(custom_params["peak_threshold"]), 1.5),
        "Params 记录了峰数量阈值",
    )
    _check(
        custom_params.get("show_mean") == "否"
        and custom_params.get("show_peak") == "否",
        "Params 记录关闭均值与峰值显示",
    )


def _test_nan_peak_semantics(workdir: Path) -> None:
    """含 NaN 的段按 nanmax 取峰值，全 NaN 段在 Excel 中写为空单元格。"""
    print("检查 NaN 峰值语义 ...")
    time_seconds = np.arange(0.0, 60.0, 1.0)
    dff = np.full(time_seconds.size, 0.5, dtype=float)
    # 第一段（0-20 s）含一个 NaN 与已知最大值 4.0；第二段（20-40 s）全 NaN。
    dff[3] = np.nan
    dff[5] = 4.0
    dff[20:40] = np.nan
    # 第三段（40-60 s）为正常数据，峰值 3.5。

    nan_mat = workdir / "nan_peak.mat"
    save_session_mat(
        nan_mat,
        {
            "analyzed_files": ["nan_mixed.ppd"],
            "dff": [dff],
            "time_axis": [time_seconds],
            "gcamp": [np.ones_like(time_seconds)],
            "isosbestic": [np.ones_like(time_seconds)],
            "fitted_isos": [np.ones_like(time_seconds)],
        },
    )
    result = run_stage2(
        mat_file=nan_mat,
        segments=[(0.0, 20.0), (20.0, 40.0), (40.0, 60.0)],
        names=["mixed", "allnan", "clean"],
        excel_path=workdir / "nan_peak.xlsx",
        figure_formats=["png"],
        figure_dir=workdir / "nan_peak_figs",
    )
    _check(
        np.isclose(result["peak"][0, 0], float(np.nanmax(dff[:20])), rtol=0, atol=1e-12)
        and np.isclose(result["peak"][0, 0], 4.0, rtol=0, atol=1e-12),
        "含 NaN 段的峰值等于 np.nanmax 并忽略 NaN",
    )
    _check(
        np.isnan(result["peak"][0, 1]),
        "全 NaN 段的峰值保持 NaN",
    )
    peak_rows = _read_sheet(result["excel"], PEAK_SHEET_TITLE)
    _check(
        np.isclose(float(peak_rows[1][1]), 4.0, rtol=0, atol=1e-12),
        "Excel Peak 表含 NaN 段写入 nanmax 结果",
    )
    _check(
        peak_rows[1][2] is None,
        "Excel Peak 表全 NaN 段为空单元格",
    )


def main(argv: Sequence[str] | None = None) -> None:
    """依次执行全部自检，并在结束时按参数清理或保留输出目录。"""
    parser = argparse.ArgumentParser(description="光度法两段流程自检")
    parser.add_argument("--keep", action="store_true", help="保留测试输出目录")
    parser.add_argument("--workdir", default=None, help="指定测试输出目录")
    args = parser.parse_args(argv)

    if args.workdir:
        # 显式指定目录时保留输出，便于反复检查同一个工作目录中的文件。
        workdir = Path(args.workdir).resolve()
        workdir.mkdir(parents=True, exist_ok=True)
        keep = True
    else:
        workdir = Path(tempfile.mkdtemp(prefix="photokit_selftest_"))
        keep = args.keep

    print(f"测试目录：{workdir}")
    try:
        _test_helpers()
        _test_ppd_roundtrip(workdir)
        _test_cli_parsers()
        _test_annotation()
        _test_result_table()
        _test_zoom_preview()
        _test_color_config(workdir)
        _test_color_widgets()
        _test_main_window()
        _run_stage1_checks(workdir)
        _test_input_resolution(workdir)
        _test_multi_inputs(workdir)
        _run_stage2_checks(workdir)
        _test_nan_peak_semantics(workdir)
        print("\n全部自检通过。")
    finally:
        if not keep:
            shutil.rmtree(workdir, ignore_errors=True)
        else:
            print(f"测试输出保留在：{workdir}")


if __name__ == "__main__":
    main()
