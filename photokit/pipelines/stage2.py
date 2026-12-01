# -*- coding: utf-8 -*-
"""第二段分析管线：读取 MAT，计算分段 AUC，输出 Excel 与图片。

与第一段相同，界面交互通过 `reporter` 与 `cancel_event` 注入，核心
逻辑不依赖 print 或 tkinter。

分段完全由调用方给出（GUI 分段编辑器 / CLI --segment），段名直接
成为 Excel 列头，两者始终一致。
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Sequence

import numpy as np

from photokit.config.constants import (
    AUC_FIGURE_DIR,
    DEFAULT_EXCEL_NAME,
    EXCEL_SUFFIX,
    SUMMARY_FIGURE_BASENAME,
)
from photokit.config.defaults import DEFAULT_SAVE_SUMMARY, DEFAULT_SEGMENTS
from photokit.io.excel import validate_segment_names, write_auc_excel
from photokit.io.mat import load_session_mat
from photokit.models import Segment, Stage2Result
from photokit.plotting.auc import plot_auc_figure, plot_summary
from photokit.plotting.style import apply_style
from photokit.ui.dialogs import ask_mat_file
from photokit.ui.reporting import ConsoleReporter, ProgressReporter
from photokit.utils.files import normalize_figure_formats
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
    save_summary: bool = DEFAULT_SAVE_SUMMARY,
    show: bool = False,
    reporter: ProgressReporter | None = None,
    cancel_event: threading.Event | None = None,
) -> Stage2Result:
    """执行第二段分析。

    Args:
        mat_file: 第一段生成的 MAT；None 时弹出选择窗口。
        segments: 时间段列表（秒），None 时使用默认三段。
        names: 段名列表，None 时按时间窗自动命名；段名即 Excel 列头。
        excel_path: Excel 输出路径；None 时放在 MAT 同目录。
        figure_formats: 图片格式列表（png / eps），None 表示 png。
        save_summary: 是否保存汇总柱状图。
        show: 是否弹出汇总柱状图窗口（批处理与 GUI 保持 False）。
        reporter: 进度汇报实现，None 时输出到终端。
        cancel_event: 取消信号；置位后在下一个文件前停止。

    Returns:
        含 Excel、图片、AUC 矩阵与内存数据的字典；用户取消时只含
        {"cancelled": True}。

    Raises:
        FileNotFoundError: MAT 文件不存在。
        ValueError: 时间段、段名或图片格式不合法。
    """
    reporter = reporter or ConsoleReporter()

    if mat_file is None:
        selected = ask_mat_file(Path.cwd())
        if selected is None:
            reporter.info("已取消。")
            return {"cancelled": True}
        mat_file = selected

    mat_path = Path(mat_file)
    if not mat_path.is_file():
        raise FileNotFoundError(f"找不到 MAT 文件：{mat_path}")

    segments_list, names_list = resolve_segments(segments, names)
    excel_target = resolve_excel_path(mat_path, excel_path)
    excel_target.parent.mkdir(parents=True, exist_ok=True)
    formats = normalize_figure_formats(figure_formats)

    data = load_session_mat(mat_path)
    filenames = data["analyzed_files"]
    count_files = len(filenames)
    if count_files == 0:
        raise ValueError("MAT 中没有任何已分析文件")

    apply_style()
    figure_dir = mat_path.parent / AUC_FIGURE_DIR
    figure_dir.mkdir(exist_ok=True)

    auc_matrix = np.full((count_files, len(segments_list)), np.nan, dtype=float)
    saved_figures: list[Path] = []
    cancelled = False

    reporter.info(
        f"正在生成 AUC 分析图：{count_files} 个文件，"
        f"{len(segments_list)} 个时间段"
    )
    for index in range(count_files):
        # 只中止尚未处理的文件；已生成的图片和 AUC 会进入最终结果。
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
        auc_values, saved = plot_auc_figure(
            filename=filename,
            time_seconds=time_seconds,
            dff=dff,
            segments=segments_list,
            figure_dir=figure_dir,
            formats=formats,
        )
        auc_matrix[index, :] = auc_values
        saved_figures.extend(saved)

    if cancelled:
        # index 指向第一个未处理文件，因此前 index 行与名称需要保留。
        auc_matrix = auc_matrix[:index, :]
        filenames = filenames[:index]

    # 有效参数随结果落盘，作为复现记录；读取方不依赖这些字段
    params = {
        "mat_file": str(mat_path),
        "segments": "; ".join(
            f"{format_number(start)}-{format_number(end)}" for start, end in segments_list
        ),
        "segment_names": "; ".join(names_list),
        "excel_path": str(excel_target),
        "figure_formats": ",".join(formats),
        "save_summary": save_summary,
    }
    write_auc_excel(excel_target, filenames, names_list, auc_matrix, params=params)

    summary_path: Path | None = (
        figure_dir / SUMMARY_FIGURE_BASENAME if save_summary else None
    )
    summary_saved: list[Path] = []
    if filenames:
        # 全部被取消时没有可比的数据，跳过汇总图
        summary_saved = plot_summary(
            auc_values=auc_matrix,
            names=names_list,
            save_path=summary_path,
            formats=formats,
            show=show,
        )

    reporter.info("分析完成！")
    reporter.info(f"Excel结果已保存至: {excel_target}")
    reporter.info(f"中间过程图片已保存至: {figure_dir}")
    for path in summary_saved:
        reporter.info(f"汇总图已保存至: {path}")

    return {
        "cancelled": cancelled,
        "mat_file": mat_path,
        "figure_dir": figure_dir,
        "figures": saved_figures,
        "excel": excel_target,
        "auc": auc_matrix,
        "headers": names_list,
        "filenames": filenames,
        "segments": segments_list,
        "names": names_list,
        "summary": summary_saved,
        "data": data,
    }
