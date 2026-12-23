# -*- coding: utf-8 -*-
"""第一段命令行入口。

参数与 GUI 表单一一对应，全部由命令行显式给出。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from photokit.config.defaults import (
    DEFAULT_COMBINE_EVERY_N,
    DEFAULT_FIT_METHOD,
    DEFAULT_SAVE_PARAMS,
    DEFAULT_SMOOTH_SPAN,
    DEFAULT_TOTAL_MINUTES,
    FIT_METHOD_CHOICES,
)
from photokit.pipelines.stage1 import default_mat_name, run_stage1
from photokit.ui.dialogs import ask_directory
from photokit.utils.files import formats_from_choice

_EPILOG = """\
示例：
  弹窗选择数据目录
    python -m photokit stage1
  指定目录，输出 EPS
    python -m photokit stage1 --input-dir "D:\\data\\mouse01" --figure-format eps
  混合多个文件与文件夹
    python -m photokit stage1 --input-file "D:\\data\\a.ppd" \\
        --input-file "D:\\data\\mouse02"
  自定义输出 MAT、图片目录与平滑参数
    python -m photokit stage1 --input-dir data --smooth-span 30 \\
        --output-mat result/BatchAnalysis.mat --figure-dir result/figures
"""


def build_parser(prog: str | None = None) -> argparse.ArgumentParser:
    """构造第一段命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog=prog,
        description="第一段：PPD 批量预处理，输出 dF/F 图与 MAT",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input-dir",
        help="包含 .ppd 文件的文件夹；省略则弹出选择窗口",
    )
    parser.add_argument(
        "--input-file",
        dest="input_files",
        action="append",
        metavar="PATH",
        help=".ppd 文件或文件夹，可重复；与 --input-dir 可同时使用",
    )
    parser.add_argument(
        "--total-minutes",
        dest="total_minutes",
        type=float,
        default=DEFAULT_TOTAL_MINUTES,
        help=f"分析时长（分钟），默认 {DEFAULT_TOTAL_MINUTES:g}",
    )
    parser.add_argument(
        "--combine-every-n",
        type=int,
        default=DEFAULT_COMBINE_EVERY_N,
        help=f"降采样因子，每 n 点取均值，默认 {DEFAULT_COMBINE_EVERY_N}",
    )
    parser.add_argument(
        "--smooth-span",
        type=int,
        default=DEFAULT_SMOOTH_SPAN,
        help=(
            "dF/F 滑动平均点数（偶数自动减 1，0 表示不平滑），"
            f"默认 {DEFAULT_SMOOTH_SPAN}"
        ),
    )
    parser.add_argument(
        "--fit-method",
        choices=FIT_METHOD_CHOICES,
        default=DEFAULT_FIT_METHOD,
        help="对照通道拟合方法；ols 为普通最小二乘，irls 为稳健回归",
    )
    parser.add_argument(
        "--figure-format",
        choices=("png", "eps", "both"),
        default=None,
        help="图片格式，默认 png",
    )
    parser.add_argument(
        "--output-mat",
        default=None,
        help=(
            "MAT 输出路径；省略时在输出基准目录生成 "
            f"{default_mat_name(DEFAULT_TOTAL_MINUTES)}"
        ),
    )
    parser.add_argument(
        "--figure-dir",
        default=None,
        help="图片输出目录；省略时放在输出基准目录下的 Figures_Preprocessing",
    )
    parser.add_argument(
        "--save-params",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_SAVE_PARAMS,
        help=(
            "把本次运行参数写入 MAT 的 Params 字段（复现记录），"
            f"默认 {'开启' if DEFAULT_SAVE_PARAMS else '关闭'}"
        ),
    )
    return parser


def cli(argv: Sequence[str] | None = None, prog: str | None = None) -> None:
    """解析命令行参数并执行第一段处理。

    Args:
        argv: 参数列表；None 表示使用 sys.argv。
        prog: 帮助信息中显示的程序名；None 表示由 argparse 推断。
    """
    args = build_parser(prog=prog).parse_args(argv)

    formats = (
        formats_from_choice(args.figure_format) if args.figure_format else None
    )

    try:
        input_dir = args.input_dir
        input_files = args.input_files
        if not input_files and (
            input_dir is None or str(input_dir).strip() == ""
        ):
            selected = ask_directory(Path.cwd())
            if selected is None:
                print("已取消。")
                return
            input_dir = selected
        run_stage1(
            input_dir=input_dir,
            input_files=input_files,
            total_minutes=args.total_minutes,
            combine_every_n=args.combine_every_n,
            smooth_span=args.smooth_span,
            fit_method=args.fit_method,
            figure_formats=formats,
            output_mat=args.output_mat,
            figure_dir=args.figure_dir,
            save_params=args.save_params,
        )
    except Exception as exc:
        print(f"错误: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
