# -*- coding: utf-8 -*-
"""文件发现与参数整理工具。"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Sequence

from photokit.config.constants import PPD_SUFFIX, SUPPORTED_FIGURE_FORMATS
from photokit.config.defaults import DEFAULT_FIGURE_FORMAT, FIGURE_FORMAT_CHOICES


def collect_ppd_files(directory: str | Path) -> list[Path]:
    """列出目录顶层的 .ppd 文件，按文件名不区分大小写排序。"""
    path = Path(directory)
    return sorted(
        [
            item
            for item in path.iterdir()
            if item.is_file() and item.suffix.lower() == PPD_SUFFIX
        ],
        key=lambda item: item.name.lower(),
    )


def resolve_input_files(sources: Sequence[str | Path]) -> list[Path]:
    """把文件与文件夹混合的来源展开成去重后的 .ppd 文件列表。

    目录只取顶层的 .ppd，不递归；多个来源按给出的顺序拼接，来源内部按
    文件名不区分大小写排序；重复路径保留首次出现的位置。

    Args:
        sources: 文件或文件夹路径序列，路径可以是绝对或相对路径。

    Returns:
        去重后的 .ppd 文件路径列表，顺序由来源顺序决定。

    Raises:
        ValueError: 存在不存在的路径，或文件后缀不是 .ppd。
        FileNotFoundError: 展开后没有任何 .ppd 文件。
    """
    files: list[Path] = []
    problems: list[str] = []
    seen: set[str] = set()

    for raw in sources:
        text = str(raw).strip()
        if not text:
            continue
        path = Path(text).expanduser()
        if path.is_dir():
            candidates = collect_ppd_files(path)
            if not candidates:
                problems.append(f"目录内没有 {PPD_SUFFIX} 文件：{path}")
                continue
        elif path.is_file():
            if path.suffix.lower() != PPD_SUFFIX:
                problems.append(f"不是 {PPD_SUFFIX} 文件：{path}")
                continue
            candidates = [path]
        else:
            problems.append(f"路径不存在：{path}")
            continue

        for item in candidates:
            key = str(item.resolve()).casefold()
            if key in seen:
                continue
            seen.add(key)
            files.append(item)

    if problems:
        raise ValueError("；".join(problems))
    if not files:
        raise FileNotFoundError(f"没有找到可处理的 {PPD_SUFFIX} 文件")
    return files


def disambiguate_names(files: Sequence[str | Path]) -> list[str]:
    """返回与输入等长的显示名，用于图片文件名与结果表。

    文件名互不重复时保持原样；同名文件加父目录前缀（如 ``dir1_a.ppd``）；
    不同盘符下父目录同名而再次冲突时，在前缀后追加序号。

    Args:
        files: 输入文件路径序列，顺序与返回值一致。

    Returns:
        显示名列表，每项只含文件名部分，不含目录。
    """
    names = [Path(item).name for item in files]
    lowered = [name.casefold() for name in names]
    counts = Counter(lowered)
    duplicates = {name for name, count in counts.items() if count > 1}

    # 不重复的名字会原样保留，生成前缀名时需要避开它们，避免二次冲突。
    used = {name for name in lowered if name not in duplicates}
    result: list[str] = []

    for path, name, low in zip(files, names, lowered):
        if low not in duplicates:
            result.append(name)
            continue
        parent = Path(path).parent.name
        prefix = f"{parent}_" if parent else ""
        index = 1
        candidate = f"{prefix}{name}"
        while candidate.casefold() in used:
            index += 1
            candidate = f"{prefix}{index}_{name}"
        used.add(candidate.casefold())
        result.append(candidate)

    return result


def resolve_output_dir(
    base_dir: str | Path,
    directory: str | Path | None,
    default_name: str,
) -> Path:
    """确定输出目录：留空时放在基准目录下的默认子目录。

    Args:
        base_dir: 输出基准目录，用于解析相对路径与默认值。
        directory: 用户指定的目录；None 或空串表示使用默认值。
        default_name: 默认子目录名，如 ``Figures_Preprocessing``。

    Returns:
        输出目录路径，尚未创建。
    """
    base = Path(base_dir)
    if directory is None or str(directory).strip() == "":
        return base / default_name

    path = Path(str(directory).strip()).expanduser()
    if not path.is_absolute():
        path = base / path
    return path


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
    "disambiguate_names",
    "formats_from_choice",
    "normalize_figure_formats",
    "resolve_input_files",
    "resolve_output_dir",
]
