# -*- coding: utf-8 -*-
"""第一段处理管线：PPD 批量预处理、绘图与 MAT 保存。

管线只编排流程，具体计算、IO 和绘图分别委托给 processing、io 和
plotting 层。通过 `reporter` 与 `cancel_event` 两个可选参数接入外部
界面：命令行使用默认的 ConsoleReporter，GUI 传入自己的实现即可。

输入既可以是文件夹，也可以是单个文件，或两者的混合；输出目录可显式
指定，留空时回落到基准目录（首个输入文件所在目录）。

所有影响结果的参数都是显式的关键字参数，默认值来自
`photokit.config.defaults`。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Mapping, Sequence

from photokit.config.constants import (
    MAT_NAME_TEMPLATE,
    MAT_SUFFIX,
    PREPROCESSING_FIGURE_DIR,
)
from photokit.config.defaults import (
    DEFAULT_COMBINE_EVERY_N,
    DEFAULT_FIT_METHOD,
    DEFAULT_SAVE_PARAMS,
    DEFAULT_SMOOTH_SPAN,
    DEFAULT_STAGE1_CURVE_COLORS,
    DEFAULT_TOTAL_MINUTES,
    FIT_METHOD_CHOICES,
)
from photokit.io.mat import save_session_mat
from photokit.io.ppd import read_ppd
from photokit.models import SessionSignals, Stage1Result
from photokit.plotting.preprocessing import plot_preprocessing_figure
from photokit.plotting.style import apply_style
from photokit.processing.preprocessing import preprocess_traces
from photokit.ui.reporting import ConsoleReporter, ProgressReporter
from photokit.utils.colors import normalize_color_mapping
from photokit.utils.files import (
    disambiguate_names,
    normalize_figure_formats,
    resolve_input_files,
    resolve_output_dir,
)
from photokit.utils.formatting import format_minutes


def default_mat_name(total_minutes: float) -> str:
    """按分析时长生成默认 MAT 文件名。

    Args:
        total_minutes: 分析时长，单位分钟。

    Returns:
        形如 ``BatchAnalysis_15min_Data.mat`` 的文件名。
    """
    return MAT_NAME_TEMPLATE.format(minutes=format_minutes(total_minutes))


def resolve_output_mat(
    base_dir: str | Path,
    output_mat: str | Path | None,
    total_minutes: float,
) -> Path:
    """确定 MAT 输出路径。

    未指定时按动态名规则放在基准目录；指定相对路径时同样以基准目录为
    基准；缺少 ``.mat`` 后缀时自动补上。

    Args:
        base_dir: 输出基准目录，通常是首个输入文件所在目录。
        output_mat: 用户指定的输出路径，None 表示自动命名。
        total_minutes: 分析时长，用于自动命名。

    Returns:
        绝对或相对于基准目录的 MAT 路径。
    """
    base = Path(base_dir)
    if output_mat is None or str(output_mat).strip() == "":
        return base / default_mat_name(total_minutes)

    path = Path(str(output_mat).strip()).expanduser()
    if not path.is_absolute():
        path = base / path
    if path.suffix.lower() != MAT_SUFFIX:
        path = path.with_name(path.name + MAT_SUFFIX)
    return path


def run_stage1(
    *,
    input_dir: str | Path | None = None,
    input_files: Sequence[str | Path] | None = None,
    total_minutes: float = DEFAULT_TOTAL_MINUTES,
    combine_every_n: int = DEFAULT_COMBINE_EVERY_N,
    smooth_span: int = DEFAULT_SMOOTH_SPAN,
    fit_method: str = DEFAULT_FIT_METHOD,
    figure_formats: Sequence[str] | None = None,
    output_mat: str | Path | None = None,
    figure_dir: str | Path | None = None,
    save_params: bool = DEFAULT_SAVE_PARAMS,
    curve_colors: Mapping[str, str] | None = None,
    reporter: ProgressReporter | None = None,
    cancel_event: threading.Event | None = None,
) -> Stage1Result:
    """执行第一段处理。

    Args:
        input_dir: 含 .ppd 文件的目录；与 input_files 可以同时给出，
            至少提供其一，否则抛出 ValueError。
        input_files: .ppd 文件或文件夹的路径序列，两者可混合。
        total_minutes: 分析时长（分钟），只截取录制开头这么长。
        combine_every_n: 降采样因子，每 n 个样本取均值。
        smooth_span: dF/F 滑动平均点数，0 表示不平滑。
        fit_method: 对照通道拟合方法，"ols" 或 "irls"。
        figure_formats: 图片格式列表（png / eps），None 表示 png。
        output_mat: MAT 输出路径；None 表示在基准目录按动态名生成。
        figure_dir: 图片输出目录；None 表示基准目录下的
            ``Figures_Preprocessing``，相对路径按基准目录解析。
        save_params: 是否把本次运行参数写入 MAT 的 params 字段。
        curve_colors: 曲线颜色，键为 ``gcamp`` / ``isosbestic`` /
            ``fitted_isos`` / ``dff`` / ``zero_line``；None 表示默认配色。
        reporter: 进度汇报实现，None 时输出到终端。
        cancel_event: 取消信号；置位后在下一个检查点（每个文件开始前 /
            读文件后 / 预处理后绘图前 / 写 MAT 前）停止。

    Returns:
        含输出路径、图片列表、内存数据与错误列表的字典；用户取消时
        ``cancelled`` 为 True，且只包含已完成文件的结果（已写出的 MAT
        与图片保持完整成对，不会出现半条数据或孤儿图）。

    Raises:
        ValueError: 缺少输入（input_dir 与 input_files 均未提供）、
            输入路径无效，或参数越界、拟合方法未知。
        FileNotFoundError: 展开输入后没有任何 .ppd 文件。
    """
    reporter = reporter or ConsoleReporter()

    sources: list[str | Path] = []
    if input_files:
        sources.extend(input_files)
    if input_dir is not None and str(input_dir).strip():
        sources.append(input_dir)

    if not sources:
        raise ValueError(
            "缺少输入：必须提供 input_dir 或 input_files（至少一个 .ppd 文件或文件夹）"
        )

    files = resolve_input_files(sources)
    display_names = disambiguate_names(files)
    # 基准目录取首个输入文件所在目录，用于解析相对输出路径与自动命名。
    base_dir = files[0].parent

    total_minutes = float(total_minutes)
    combine_every_n = int(combine_every_n)
    smooth_span = int(smooth_span)
    fit_method = str(fit_method)
    if total_minutes <= 0:
        raise ValueError("分析时长必须大于 0 分钟")
    if combine_every_n < 1:
        raise ValueError("降采样因子必须 >= 1")
    if smooth_span < 0:
        raise ValueError("平滑参数不能为负数")
    if fit_method not in FIT_METHOD_CHOICES:
        raise ValueError(f"未知的拟合方法：{fit_method}")

    formats = normalize_figure_formats(figure_formats)
    resolved_colors = normalize_color_mapping(
        curve_colors, DEFAULT_STAGE1_CURVE_COLORS
    )

    mat_path = resolve_output_mat(base_dir, output_mat, total_minutes)
    figure_path = resolve_output_dir(
        base_dir, figure_dir, PREPROCESSING_FIGURE_DIR
    )
    # 输入校验通过后再建目录，无效输入不会留下空目录。
    figure_path.mkdir(parents=True, exist_ok=True)
    mat_path.parent.mkdir(parents=True, exist_ok=True)

    apply_style()

    signals: SessionSignals = {
        "analyzed_files": [],
        "dff": [],
        "time_axis": [],
        "gcamp": [],
        "isosbestic": [],
        "fitted_isos": [],
    }
    # 每次运行的有效参数随结果落盘，作为复现记录
    if save_params:
        signals["params"] = {
            "total_minutes": total_minutes,
            "combine_every_n": combine_every_n,
            "smooth_span": smooth_span,
            "fit_method": fit_method,
            "figure_formats": ",".join(formats),
            "input_files": "; ".join(str(item) for item in files),
            "input_dir": str(base_dir),
            "output_mat": str(mat_path),
            "figure_dir": str(figure_path),
            "save_params": True,
            "curve_colors": json.dumps(
                resolved_colors, ensure_ascii=False, sort_keys=True
            ),
        }

    total = len(files)
    reporter.info(f"开始处理：{total} 个 PPD 文件")
    reporter.info(
        f"参数：{format_minutes(total_minutes)} min，"
        f"降采样 {combine_every_n}，平滑 {smooth_span}，"
        f"图片 {', '.join(formats)}"
    )
    reporter.info(f"对照拟合方法：{fit_method}")
    errors: list[str] = []
    saved_figures: list[Path] = []
    cancelled = False

    for index, (path, display_name) in enumerate(
        zip(files, display_names), start=1
    ):
        # 取消检查放在文件边界：当前录制仍完整处理并保留结果。
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            break
        reporter.progress(index, total, f"处理中 ({index}/{total}): {path.name}")
        try:
            ppd = read_ppd(path)
            # 取消检查放在预处理与写盘之前，避免写出半条数据或孤儿图。
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break
            trace = preprocess_traces(
                ppd["time"],
                ppd["analog_1"],
                ppd["analog_2"],
                ppd["sampling_rate"],
                total_minutes=total_minutes,
                combine_every_n=combine_every_n,
                smooth_span=smooth_span,
                fit_method=fit_method,
            )
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break

            # 显示名已按同名规则去歧义，图片名与后续结果表直接沿用。
            signals["analyzed_files"].append(display_name)
            signals["dff"].append(trace.dff)
            signals["time_axis"].append(trace.time_seconds)
            signals["gcamp"].append(trace.gcamp)
            signals["isosbestic"].append(trace.isosbestic)
            signals["fitted_isos"].append(trace.fitted_isos)

            saved_figures.extend(
                plot_preprocessing_figure(
                    filename=display_name,
                    trace=trace,
                    total_minutes=total_minutes,
                    figure_dir=figure_path,
                    formats=formats,
                    curve_colors=resolved_colors,
                )
            )
        except Exception as exc:
            # 单个文件失败不影响其余录制；错误随返回值提供给调用方汇总。
            message = f"Error processing {path.name}: {exc}"
            reporter.error(message)
            errors.append(message)

    # 写盘之前再次检查取消：已完成文件的信号与图片成对完整，
    # 仍写出这些完整结果，只把取消状态如实返回。
    if cancel_event is not None and cancel_event.is_set():
        cancelled = True
    # 即使取消或部分失败，也写出已成功处理的信号，供第二段继续使用。
    save_session_mat(mat_path, signals)
    reporter.info("处理完成！")
    reporter.info(f"图片已保存至: {figure_path}")
    reporter.info(f"数据已保存至: {mat_path}")
    if errors:
        reporter.info(f"有 {len(errors)} 个文件处理失败，详见上方错误信息。")
    if cancelled:
        reporter.info("已取消，已保存处理完成的部分。")

    return {
        "cancelled": cancelled,
        "input_dir": base_dir,
        "input_files": files,
        "figure_dir": figure_path,
        "mat_file": mat_path,
        "figures": saved_figures,
        "data": signals,
        "errors": errors,
    }
