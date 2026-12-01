# -*- coding: utf-8 -*-
"""端到端自检。

生成合成 PPD 文件，跑完两段流程，检查：

    - 滤波与平滑函数的边界行为
    - PPD 读写
    - 第一段：默认参数、自定义参数、输出路径规则、MAT Params 落盘
    - 第二段：默认分段、自定义分段、段名即表头、Excel Params 表
    - AUC 数值是否等于对 MAT 中 dF/F 重新积分的结果
    - 图片是否成功生成

用法：
    python -m tests.e2e            # 在临时目录中测试，结束后删除
    python -m tests.e2e --keep     # 保留临时目录，便于查看图片
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path
from typing import Sequence

import numpy as np
from openpyxl import load_workbook

from photokit.config.constants import (
    AUC_FIGURE_DIR,
    EXCEL_SHEET_TITLE,
    PARAMS_SHEET_TITLE,
)
from photokit.config.defaults import DEFAULT_SEGMENTS, DEFAULT_SEGMENT_NAMES
from photokit.io.mat import load_session_mat
from photokit.io.ppd import read_ppd, write_ppd
from photokit.numerics.signals import (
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
        ["--segment", "0,300", "--segment", "300,600", "--no-summary"]
    )
    _check(
        parse_segments(args.segment) == [(0.0, 300.0), (300.0, 600.0)],
        "stage2 的 --segment 可重复且解析正确",
    )
    _check(args.no_summary is True, "stage2 的 --no-summary 生效")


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


def _read_sheet(path: Path, title: str):
    """读取指定工作表，返回不含表头的原始行元组。"""
    workbook = load_workbook(path, data_only=True)
    sheet = workbook[title]
    return list(sheet.iter_rows(values_only=True))


def _run_stage2_checks(workdir: Path) -> None:
    """核对第二段的默认输出、AUC 数值、参数表和自定义分段。"""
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
    _check(bool(result["summary"]), "默认保存汇总图")
    _check(
        (data_dir / AUC_FIGURE_DIR / "AUC_Summary.png").exists(),
        "汇总图落在 Figures_AUC_Analysis 目录",
    )

    headers = result["headers"]
    _check(
        tuple(headers) == DEFAULT_SEGMENT_NAMES,
        "Excel 列头即默认段名（0-5min / 5-10min / 10-15min）",
    )

    rows = _read_sheet(result["excel"], EXCEL_SHEET_TITLE)
    _check(tuple(rows[0]) == ("Filename", *DEFAULT_SEGMENT_NAMES), "Excel 表头正确")
    _check(len(rows) - 1 == 2, "Excel 行数正确")

    for file_index in range(2):
        t = mat["time_axis"][file_index]
        y = mat["dff"][file_index]
        for segment_index, (start, end) in enumerate(DEFAULT_SEGMENTS):
            # 独立按左闭右开区间积分，核对绘图管线返回的 AUC；
            # 同时检查 Excel 中的数值，覆盖计算、传递和落盘三个环节。
            mask = (t >= start) & (t < end)
            expected = (
                trapezoid_integral(y[mask], t[mask] / 60.0) if np.any(mask) else np.nan
            )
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

    param_rows = _read_sheet(result["excel"], PARAMS_SHEET_TITLE)
    _check(param_rows[0] == ("Parameter", "Value"), "Excel 第二张表为 Params")
    keys = {row[0] for row in param_rows[1:]}
    _check(
        {"mat_file", "segments", "segment_names", "figure_formats"} <= keys,
        "Params 表记录了分段与格式",
    )

    # 2) 自定义分段、自定义段名、自定义 Excel 路径、不保存汇总图
    custom = run_stage2(
        mat_file=mat_file,
        segments=[(0.0, 120.0), (120.0, 300.0)],
        names=["baseline", "stim"],
        excel_path="custom/Result.xlsx",
        figure_formats=["png"],
        save_summary=False,
    )
    _check(
        custom["excel"].name == "Result.xlsx"
        and custom["excel"].parent.name == "custom",
        "excel_path 相对路径按 MAT 目录解析",
    )
    _check(custom["headers"] == ["baseline", "stim"], "自定义段名成为列头")
    _check(not custom["summary"], "关闭 save_summary 后不生成汇总图")
    _check(len(custom["auc"][0]) == 2, "AUC 矩阵列数等于段数")

    custom_rows = _read_sheet(custom["excel"], EXCEL_SHEET_TITLE)
    _check(
        tuple(custom_rows[0]) == ("Filename", "baseline", "stim"),
        "自定义分段写入 Excel 表头",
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
        _run_stage1_checks(workdir)
        _run_stage2_checks(workdir)
        print("\n全部自检通过。")
    finally:
        if not keep:
            shutil.rmtree(workdir, ignore_errors=True)
        else:
            print(f"测试输出保留在：{workdir}")


if __name__ == "__main__":
    main()
