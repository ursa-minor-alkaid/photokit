# -*- coding: utf-8 -*-
"""通用工具层：与业务无关的格式化、文件发现等辅助函数。"""

from photokit.utils.colors import (
    normalize_color,
    normalize_color_list,
    normalize_color_mapping,
)
from photokit.utils.files import (
    collect_ppd_files,
    disambiguate_names,
    formats_from_choice,
    normalize_figure_formats,
    resolve_input_files,
    resolve_output_dir,
)
from photokit.utils.formatting import (
    format_minutes,
    format_number,
    format_seconds,
    format_span_name,
)

__all__ = [
    "collect_ppd_files",
    "disambiguate_names",
    "format_minutes",
    "format_number",
    "format_seconds",
    "format_span_name",
    "formats_from_choice",
    "normalize_color",
    "normalize_color_list",
    "normalize_color_mapping",
    "normalize_figure_formats",
    "resolve_input_files",
    "resolve_output_dir",
]
