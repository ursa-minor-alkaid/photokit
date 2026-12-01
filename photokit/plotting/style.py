# -*- coding: utf-8 -*-
"""全局绘图样式。"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import matplotlib.pyplot as plt

from photokit.config.constants import DEFAULT_FIGURE_DPI


def apply_style() -> None:
    """设置全局绘图参数。"""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": [
                "Arial",
                "Microsoft YaHei",
                "SimHei",
                "DejaVu Sans",
            ],
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "none",
            "figure.dpi": DEFAULT_FIGURE_DPI,
            "savefig.dpi": DEFAULT_FIGURE_DPI,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.labelsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "legend.frameon": False,
            "axes.linewidth": 0.8,
            "xtick.direction": "in",
            "ytick.direction": "in",
            "xtick.major.size": 4,
            "ytick.major.size": 4,
            "xtick.major.width": 0.8,
            "ytick.major.width": 0.8,
            "lines.linewidth": 1.0,
            "text.usetex": False,
            "mathtext.fontset": "dejavusans",
        }
    )


def hide_top_right_spines(ax) -> None:
    """隐藏上方与右侧坐标轴边框，只保留左侧和下侧。"""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def save_figure(
    fig,
    base_path: str | Path,
    formats: Iterable[str],
) -> list[Path]:
    """按指定格式保存图片，返回实际文件路径列表。

    文件名本身可能含小数点（例如 mouse.1_Preprocess），因此不用
    `with_suffix`，而是直接拼接扩展名。
    """
    base = Path(base_path)
    saved: list[Path] = []
    for fmt in formats:
        fmt = fmt.lower().lstrip(".")
        # base_path 是不含扩展名的前缀，不能替换可能属于文件名的点号。
        path = base.parent / f"{base.name}.{fmt}"
        fig.savefig(
            path,
            format=fmt,
            dpi=DEFAULT_FIGURE_DPI,
            facecolor="white",
            edgecolor="none",
            bbox_inches=None,
        )
        saved.append(path)
    return saved
