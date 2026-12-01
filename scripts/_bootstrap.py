# -*- coding: utf-8 -*-
"""让 scripts/ 下的入口脚本能够导入项目根目录的 photokit 包。"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def ensure_sys_path() -> None:
    """无需安装包即可从脚本目录导入源码；已安装包不会重复加入路径。"""
    root = str(PROJECT_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)
