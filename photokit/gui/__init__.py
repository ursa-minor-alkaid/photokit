# -*- coding: utf-8 -*-
"""PySide6 图形界面层。

该子包依赖可选的 PySide6，未安装时不影响命令行与 API 的使用。

界面层统一使用 Agg 后端：Figure 由管线在工作线程里创建，再交给 Qt 画布
显示。若沿用交互式后端，在线程中绘图会触发 Matplotlib 的线程告警。
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg", force=True)

