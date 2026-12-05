# -*- coding: utf-8 -*-
"""统一的模块入口。

用法：
    python -m photokit stage1 --input-dir "D:\\data\\mouse01"
    python -m photokit stage2 --mat-file "D:\\data\\BatchAnalysis_15min_Data.mat"
    python -m photokit gui
    python -m photokit selftest --keep
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from photokit.cli.stage1 import cli as stage1_cli
from photokit.cli.stage2 import cli as stage2_cli


def main(argv: Sequence[str] | None = None) -> None:
    """按子命令分发到对应的命令行入口。"""
    arguments = list(sys.argv[1:] if argv is None else argv)

    parser = argparse.ArgumentParser(
        prog="python -m photokit",
        description="photokit：光纤光度法钙信号预处理与分析",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser(
        "stage1",
        add_help=False,
        help="第一段：PPD 批量预处理，输出 dF/F 图与 MAT",
    )
    subparsers.add_parser(
        "stage2",
        add_help=False,
        help="第二段：分段 AUC、均值、峰值与峰数量分析，输出 Excel 与图",
    )
    subparsers.add_parser(
        "selftest",
        add_help=False,
        help="运行端到端自检",
    )
    subparsers.add_parser(
        "gui",
        add_help=False,
        help="启动 PySide6 图形界面",
    )

    known, rest = parser.parse_known_args(arguments)

    if known.command == "stage1":
        stage1_cli(argv=rest, prog="python -m photokit stage1")
    elif known.command == "stage2":
        stage2_cli(argv=rest, prog="python -m photokit stage2")
    elif known.command == "selftest":
        from tests.e2e import main as selftest_main

        selftest_main(rest)
    elif known.command == "gui":
        from photokit.gui.app import main as gui_main

        gui_main(rest)


if __name__ == "__main__":
    main()
