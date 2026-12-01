# -*- coding: utf-8 -*-
"""命令行入口集合。"""

from photokit.cli.stage1 import cli as stage1_cli
from photokit.cli.stage2 import cli as stage2_cli

__all__ = ["stage1_cli", "stage2_cli"]
