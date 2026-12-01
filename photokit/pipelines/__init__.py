# -*- coding: utf-8 -*-
"""两段处理管线。"""

from photokit.pipelines.stage1 import run_stage1
from photokit.pipelines.stage2 import run_stage2

__all__ = ["run_stage1", "run_stage2"]
