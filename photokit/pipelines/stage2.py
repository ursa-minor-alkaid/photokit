# -*- coding: utf-8 -*-
"""第二段分析管线：读取 MAT，计算分段指标，输出 Excel 与图片。

指标包括 AUC、均值、峰值，以及在给出阈值时统计的峰数量。与第一段
相同，界面交互通过 `reporter` 与 `cancel_event` 注入，核心逻辑不依赖
print 或 tkinter。

分段完全由调用方给出（GUI 分段编辑器 / CLI --segment），段名直接
成为 Excel 列头，两者始终一致。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from photokit.config.constants import (
    AUC_FIGURE_DIR,
    DEFAULT_EXCEL_NAME,
    EXCEL_SHEET_TITLE,
    EXCEL_SUFFIX,
    MEAN_SHEET_TITLE,
    PEAK_COUNT_SHEET_TITLE,
    PEAK_SHEET_TITLE,
)
from photokit.config.defaults import (
    DEFAULT_ANNOTATE_METRICS,
    DEFAULT_SEGMENT_FILL_COLORS,
    DEFAULT_SEGMENTS,
    DEFAULT_SHOW_MEAN,
    DEFAULT_SHOW_PEAK,
    DEFAULT_STAGE2_CURVE_COLORS,
    DEFAULT_STAGE2_METRIC_COLORS,
)
from photokit.io.excel import validate_segment_names, write_metric_excel
from photokit.io.mat import load_session_mat
from photokit.models import Segment, Stage2Result
from photokit.plotting.auc import plot_auc_figure
from photokit.plotting.style import apply_style
from photokit.processing.auc import compute_stats_row
from photokit.ui.reporting import ConsoleReporter, ProgressReporter
from photokit.utils.colors import (
    normalize_color_list,
    normalize_color_mapping,
)
from photokit.utils.files import normalize_figure_formats, resolve_output_dir
from photokit.utils.formatting import format_number, format_span_name


def default_excel_path(mat_file: str | Path) -> Path:
    """返回与 MAT 同目录的默认 Excel 路径。"""
    return Path(mat_file).parent / DEFAULT_EXCEL_NAME


def resolve_excel_path(mat_file: str | Path, excel_path: str | Path | None) -> Path:
    """确定 Excel 输出路径。

    未指定时放在 MAT 同目录并命名为 ``AUC_Results.xlsx``；指定相对
    路径时同样以 MAT 目录为基准；缺少 ``.xlsx`` 后缀时自动补上。

    Args:
        mat_file: 输入 MAT 路径。
        excel_path: 用户指定的输出路径，None 表示自动命名。

    Returns:
        Excel 输出路径。
    """
    mat_path = Path(mat_file)
    if excel_path is None or str(excel_path).strip() == "":
        return default_excel_path(mat_path)

    path = Path(str(excel_path).strip()).expanduser()
    if not path.is_absolute():
        path = mat_path.parent / path
    if path.suffix.lower() != EXCEL_SUFFIX:
        path = path.with_name(path.name + EXCEL_SUFFIX)
    return path


def resolve_segments(
    segments: Sequence[Segment] | None,
    names: Sequence[str] | None,
) -> tuple[list[Segment], list[str]]:
    """整理时间段与段名，缺省时回落到默认值或按时间自动命名。

    Args:
        segments: 时间窗序列；None 表示使用默认三段。
        names: 段名序列；None 或长度不足时按时间窗自动生成。

    Returns:
        (时间段列表, 段名列表)，两者长度一致。

    Raises:
        ValueError: 时间段为空、结束不大于开始，或段名数量不匹配、
            名称为空 / 重复。
    """
    resolved: Sequence[Segment] = DEFAULT_SEGMENTS if segments is None else segments
    segments_list: list[Segment] = [
        (float(start), float(end)) for start, end in resolved
    ]
    if not segments_list:
        raise ValueError("至少需要一个时间段")
    for start, end in segments_list:
        if end <= start:
            raise ValueError(
                f"时间段 {format_number(start)}-{format_number(end)} s 的"
                "结束时间必须大于开始时间"
            )

    if names is None:
        names_list = [format_span_name(start, end) for start, end in segments_list]
    else:
        names_list = [str(name) for name in names]
        if len(names_list) != len(segments_list):
            raise ValueError(
                f"段名数量（{len(names_list)}）必须与时间段数量"
                f"（{len(segments_list)}）一致"
            )

    validate_segment_names(names_list)
    return segments_list, names_list


def run_stage2(
    *,
    mat_file: str | Path | None = None,
    segments: Sequence[Segment] | None = None,
    names: Sequence[str] | None = None,
    excel_path: str | Path | None = None,
    figure_formats: Sequence[str] | None = None,
    figure_dir: str | Path | None = None,
    peak_threshold: float | None = None,
    annotate_metrics: bool = DEFAULT_ANNOTATE_METRICS,
    show_mean: bool = DEFAULT_SHOW_MEAN,
    show_peak: bool = DEFAULT_SHOW_PEAK,
    curve_colors: Mapping[str, str] | None = None,
    metric_colors: Mapping[str, str] | None = None,
    fill_colors: Sequence[str] | None = None,
    reporter: ProgressReporter | None = None,
    cancel_event: threading.Event | None = None,
) -> Stage2Result:
    """执行第二段分析。

    Args:
        mat_file: 第一段生成的 MAT；必填，None 或空字符串时抛出 ValueError。
        segments: 时间段列表（秒），None 时使用默认三段。
        names: 段名列表，None 时按时间窗自动命名；段名即 Excel 列头。
        excel_path: Excel 输出路径；None 时放在 MAT 同目录。
        figure_formats: 图片格式列表（png / eps），None 表示 png。
        figure_dir: 图片输出目录；None 表示 MAT 同目录下的
            ``Figures_AUC_Analysis``，相对路径按 MAT 目录解析。
        peak_threshold: 峰数量阈值（dF/F %），统计各时间段内高度不低于
            该值的局部极大值个数；None 表示不统计该指标。
        annotate_metrics: 是否在分段图上标注均值、峰值与峰数量；False
            时只标注 AUC。
        show_mean: 是否标注该段平均值；窄段空间不足时仍会省略。
        show_peak: 是否标注该段峰值；False 时同时省略峰数量标注。
        curve_colors: 曲线颜色，键为 ``full_line`` / ``zero_line`` /
            ``separator``；None 表示默认配色。
        metric_colors: 标注颜色，键为 ``auc_text`` / ``mean_text`` /
            ``peak_text`` / ``count_text``；None 表示默认配色。
        fill_colors: 各段面积填充色，段数超过长度时循环取色；None 表示
            默认色板。
        reporter: 进度汇报实现，None 时输出到终端。
        cancel_event: 取消信号；置位后在下一个检查点（每个文件开始前 /
            统计后绘图前 / 写 Excel 前）停止。

    Returns:
        含 Excel、图片、各指标矩阵与内存数据的字典；用户取消时
        ``cancelled`` 为 True，各指标矩阵与文件名按已完成文件截断。

    Raises:
        ValueError: 缺少 mat_file，或时间段、段名或图片格式不合法。
        FileNotFoundError: MAT 文件不存在。
    """
    reporter = reporter or ConsoleReporter()

    if mat_file is None or str(mat_file).strip() == "":
        raise ValueError("缺少输入：必须提供 mat_file（第一段生成的 MAT 文件路径）")

    mat_path = Path(mat_file)
    if not mat_path.is_file():
        raise FileNotFoundError(f"找不到 MAT 文件：{mat_path}")

    segments_list, names_list = resolve_segments(segments, names)
    excel_target = resolve_excel_path(mat_path, excel_path)
    excel_target.parent.mkdir(parents=True, exist_ok=True)
    formats = normalize_figure_formats(figure_formats)
    resolved_curves = normalize_color_mapping(
        curve_colors, DEFAULT_STAGE2_CURVE_COLORS
    )
    resolved_metrics = normalize_color_mapping(
        metric_colors, DEFAULT_STAGE2_METRIC_COLORS
    )
    resolved_fills = normalize_color_list(
        fill_colors, DEFAULT_SEGMENT_FILL_COLORS
    )

    data = load_session_mat(mat_path)
    filenames = data["analyzed_files"]
    count_files = len(filenames)
    if count_files == 0:
        raise ValueError("MAT 中没有任何已分析文件")

    apply_style()
    figure_path = resolve_output_dir(mat_path.parent, figure_dir, AUC_FIGURE_DIR)
    figure_path.mkdir(parents=True, exist_ok=True)

    auc_matrix = np.full((count_files, len(segments_list)), np.nan, dtype=float)
    mean_matrix = np.full((count_files, len(segments_list)), np.nan, dtype=float)
    peak_matrix = np.full((count_files, len(segments_list)), np.nan, dtype=float)
    count_values = peak_threshold is not None
    count_matrix = (
        np.full((count_files, len(segments_list)), np.nan, dtype=float)
        if count_values
        else None
    )
    saved_figures: list[Path] = []
    cancelled = False

    reporter.info(
        f"正在生成 AUC 分析图：{count_files} 个文件，"
        f"{len(segments_list)} 个时间段"
    )
    if count_values:
        reporter.info(
            f"峰数量阈值：{format_number(float(peak_threshold))} %，"
            "统计各时间段内高度不低于该值的局部极大值"
        )

    processed = 0
    for index in range(count_files):
        # 只中止尚未处理的文件；已生成的图片和各指标会进入最终结果。
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        filename = filenames[index]
        time_seconds = data["time_axis"][index]
        dff = data["dff"][index]
        if time_seconds.size != dff.size:
            raise ValueError(
                f"{filename} 的 time_axis 与 dff 长度不一致："
                f"{time_seconds.size} / {dff.size}"
            )

        reporter.progress(index + 1, count_files, f"分析中: {index + 1}/{count_files}")
        stats = compute_stats_row(
            time_seconds, dff, segments_list, peak_threshold
        )
        # 取消检查放在 compute_stats_row 之后、plot_auc_figure 与写盘之前：
        # 此时当前文件尚未产生图片或结果行，取消不会留下半条数据或孤儿图。
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        auc_values, saved = plot_auc_figure(
            filename=filename,
            time_seconds=time_seconds,
            dff=dff,
            segments=segments_list,
            figure_dir=figure_path,
            formats=formats,
            peak_threshold=peak_threshold,
            annotate_metrics=annotate_metrics,
            show_mean=show_mean,
            show_peak=show_peak,
            curve_colors=resolved_curves,
            metric_colors=resolved_metrics,
            fill_colors=resolved_fills,
        )
        auc_matrix[index, :] = auc_values
        mean_matrix[index, :] = stats["mean"]
        peak_matrix[index, :] = stats["peak"]
        if count_matrix is not None:
            count_matrix[index, :] = stats["peak_count"]
        saved_figures.extend(saved)
        processed = index + 1

    # 写 Excel 之前再次检查取消；此时已完成文件的行全部保留。
    if cancel_event is not None and cancel_event.is_set():
        cancelled = True
    if cancelled:
        # processed 为已完整写入矩阵的文件数，前面的行与名称全部保留。
        auc_matrix = auc_matrix[:processed, :]
        mean_matrix = mean_matrix[:processed, :]
        peak_matrix = peak_matrix[:processed, :]
        if count_matrix is not None:
            count_matrix = count_matrix[:processed, :]
        filenames = filenames[:processed]

    # 有效参数随结果落盘，作为复现记录；读取方不依赖这些字段
    params = {
        "mat_file": str(mat_path),
        "segments": "; ".join(
            f"{format_number(start)}-{format_number(end)}" for start, end in segments_list
        ),
        "segment_names": "; ".join(names_list),
        "excel_path": str(excel_target),
        "figure_formats": ",".join(formats),
        "figure_dir": str(figure_path),
        "peak_threshold": (
            float(peak_threshold) if count_values else "未统计"
        ),
        "annotate_metrics": annotate_metrics,
        "show_mean": show_mean,
        "show_peak": show_peak,
        "curve_colors": json.dumps(
            resolved_curves, ensure_ascii=False, sort_keys=True
        ),
        "metric_colors": json.dumps(
            resolved_metrics, ensure_ascii=False, sort_keys=True
        ),
        "fill_colors": json.dumps(resolved_fills, ensure_ascii=False),
    }
    metric_sheets: list[tuple[str, np.ndarray]] = [
        (EXCEL_SHEET_TITLE, auc_matrix),
        (MEAN_SHEET_TITLE, mean_matrix),
        (PEAK_SHEET_TITLE, peak_matrix),
    ]
    if count_matrix is not None:
        metric_sheets.append((PEAK_COUNT_SHEET_TITLE, count_matrix))
    write_metric_excel(
        excel_target, filenames, names_list, metric_sheets, params=params
    )

    reporter.info("分析完成！")
    reporter.info(f"Excel结果已保存至: {excel_target}")
    reporter.info(f"中间过程图片已保存至: {figure_path}")

    return {
        "cancelled": cancelled,
        "mat_file": mat_path,
        "figure_dir": figure_path,
        "figures": saved_figures,
        "excel": excel_target,
        "auc": auc_matrix,
        "mean": mean_matrix,
        "peak": peak_matrix,
        "peak_count": count_matrix,
        "peak_threshold": peak_threshold,
        "annotate_metrics": annotate_metrics,
        "show_mean": show_mean,
        "show_peak": show_peak,
        "headers": names_list,
        "filenames": filenames,
        "segments": segments_list,
        "names": names_list,
        "data": data,
    }
