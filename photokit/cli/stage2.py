# -*- coding: utf-8 -*-
"""第二段命令行入口。

分段通过重复的 ``--segment START,END`` 给出，段名通过重复的 ``--name``
给出；两者都可省略，省略时使用默认三段与自动段名。
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from photokit.config.defaults import DEFAULT_SAVE_SUMMARY
from photokit.models import Segment
from photokit.pipelines.stage2 import run_stage2
from photokit.utils.files import formats_from_choice

_EPILOG = """\
示例：
  弹窗选择 MAT，使用默认三段
    python -m photokit stage2
  自定义两段
    python -m photokit stage2 --mat-file "D:\\data\\BatchAnalysis_15min_Data.mat" \\
        --segment 0,120 --segment 120,300 --name baseline --name stim
  不保存汇总图，输出 EPS
    python -m photokit stage2 --mat-file data.mat --no-summary --figure-format eps
"""


def parse_segments(values: Sequence[str] | None) -> list[Segment] | None:
    """把 ``["0,300", "300,600"]`` 解析成时间段列表。

    Args:
        values: 命令行给出的原始字符串列表；None 表示未提供。

    Returns:
        时间段列表；未提供时返回 None，由管线回落到默认值。

    Raises:
        ValueError: 不是 ``START,END`` 两段式，或不是数字。
    """
    if not values:
        return None
    segments: list[Segment] = []
    for raw in values:
        parts = [item.strip() for item in str(raw).replace("，", ",").split(",")]
        if len(parts) != 2 or not all(parts):
            raise ValueError(
                f"时间段格式应为 START,END（单位秒），实际收到：{raw}"
            )
        try:
            start, end = float(parts[0]), float(parts[1])
        except ValueError as exc:
            raise ValueError(f"时间段必须是数字：{raw}") from exc
        segments.append((start, end))
    return segments


def build_parser(prog: str | None = None) -> argparse.ArgumentParser:
    """构造第二段命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog=prog,
        description="第二段：分段 AUC 分析，输出 Excel 与图片",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--mat-file",
        help="第一段生成的 .mat 文件；省略则弹出选择窗口",
    )
    parser.add_argument(
        "--segment",
        action="append",
        metavar="START,END",
        help="时间段（秒，左闭右开），可重复；省略时用默认 0-300/300-600/600-900",
    )
    parser.add_argument(
        "--name",
        action="append",
        metavar="NAME",
        help="段名，可重复，顺序对应 --segment，同时作为 Excel 列头",
    )
    parser.add_argument(
        "--excel-path",
        default=None,
        help="Excel 输出路径；省略时在 MAT 同目录生成 AUC_Results.xlsx",
    )
    parser.add_argument(
        "--figure-format",
        choices=("png", "eps", "both"),
        default=None,
        help="图片格式，默认 png",
    )
    parser.add_argument(
        "--no-summary",
        action="store_true",
        default=not DEFAULT_SAVE_SUMMARY,
        help="不保存汇总柱状图",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="弹出汇总柱状图窗口（默认只保存，不弹窗）",
    )
    return parser


def cli(argv: Sequence[str] | None = None, prog: str | None = None) -> None:
    """解析命令行参数并执行第二段分析。

    Args:
        argv: 参数列表；None 表示使用 sys.argv。
        prog: 帮助信息中显示的程序名；None 表示由 argparse 推断。
    """
    args = build_parser(prog=prog).parse_args(argv)

    formats = (
        formats_from_choice(args.figure_format) if args.figure_format else None
    )
    try:
        segments = parse_segments(args.segment)
    except ValueError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    try:
        run_stage2(
            mat_file=args.mat_file,
            segments=segments,
            names=args.name,
            excel_path=args.excel_path,
            figure_formats=formats,
            save_summary=not args.no_summary,
            show=args.show,
        )
    except Exception as exc:
        print(f"错误: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
