# -*- coding: utf-8 -*-
"""文件发现与参数整理工具。"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from photokit.config.constants import PPD_SUFFIX, SUPPORTED_FIGURE_FORMATS
from photokit.config.defaults import DEFAULT_FIGURE_FORMAT, FIGURE_FORMAT_CHOICES


def collect_ppd_files(directory: str | Path) -> list[Path]:
    """列出目录内的 .ppd 文件，按文件名不区分大小写排序。"""
    path = Path(directory)
    return sorted(
        [
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() == PPD_SUFFIX
        ],
        key=lambda item: item.name.lower(),
    )


def count_ppd_files(directory: str | Path | None) -> int:
    """统计目录内的 .ppd 文件数，用于界面提示；目录无效时返回 0。"""
    if directory is None or str(directory).strip() == "":
        return 0
    try:
        return len(collect_ppd_files(str(directory).strip()))
    except OSError:
        return 0


def normalize_figure_formats(
    formats: Sequence[str] | None,
    default: str = DEFAULT_FIGURE_FORMAT,
) -> list[str]:
    """把命令行或 GUI 传入的图片格式整理成小写、无点号的列表。

    Args:
        formats: 用户指定的格式列表；None 表示使用默认格式（png）。
        default: 未指定格式时使用的值。

    Raises:
        ValueError: 格式为空或包含不支持的值。
    """
    if formats is None:
        return [default]
    normalized = [fmt.lower().lstrip(".") for fmt in formats]
    if not normalized or any(
        fmt not in SUPPORTED_FIGURE_FORMATS for fmt in normalized
    ):
        raise ValueError(
            f"图片格式只支持 {'、'.join(sorted(SUPPORTED_FIGURE_FORMATS))} 或 both"
        )
    if len(set(normalized)) != len(normalized):
        raise ValueError("图片格式不能重复")
    return normalized


def formats_from_choice(choice: str) -> list[str]:
    """把界面上的 ``both`` 选项展开成格式列表。

    Args:
        choice: ``png``、``eps`` 或 ``both``。

    Returns:
        对应的格式列表。

    Raises:
        ValueError: 选项不在支持范围内。
    """
    text = str(choice).strip().lower()
    if text == "both":
        return ["png", "eps"]
    if text not in SUPPORTED_FIGURE_FORMATS:
        raise ValueError(f"未知的图片格式：{choice}")
    return [text]


__all__ = [
    "FIGURE_FORMAT_CHOICES",
    "collect_ppd_files",
    "count_ppd_files",
    "formats_from_choice",
    "normalize_figure_formats",
]
