# -*- coding: utf-8 -*-
"""Excel 结果导出。

第一张表：第一列为文件名，其余列为各时间段的 AUC 值，空值写为空
单元格。

第二张表 ``Params``：本次运行的全部有效参数，作为可复现记录。读取
方不依赖这张表，删掉也不影响后续分析。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from photokit.config.constants import (
    EXCEL_FILENAME_COLUMN,
    EXCEL_SHEET_TITLE,
    PARAMS_COLUMN_TITLES,
    PARAMS_SHEET_TITLE,
)

_MAX_COLUMN_WIDTH = 46
_MIN_COLUMN_WIDTH = 10


def validate_segment_names(names: Iterable[str]) -> None:
    """校验段名能否直接作为 Excel 列头。

    段名就是列头，因此只要求非空、不重复，且不占用文件名列。

    Args:
        names: 段名序列。

    Raises:
        ValueError: 段名为空、重复，或占用了文件名列。
    """
    seen: set[str] = set()
    for name in names:
        text = str(name).strip()
        if not text:
            raise ValueError("时间段名称不能为空")
        if text in seen:
            raise ValueError(f"Excel 表头名重复：{text}")
        seen.add(text)
    if EXCEL_FILENAME_COLUMN in seen:
        raise ValueError(
            f"Excel 表头名不能使用 {EXCEL_FILENAME_COLUMN}（已用于文件名列）"
        )


def _format_param(value: Any) -> object:
    """把参数值转成适合写进单元格的标量。"""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float, str)):
        return value
    return str(value)


def _fit_columns(sheet, widths: dict[int, int]) -> None:
    """按内容长度设置列宽，超出上限时截断。"""
    for column, width in widths.items():
        sheet.column_dimensions[get_column_letter(column)].width = min(
            max(width, _MIN_COLUMN_WIDTH), _MAX_COLUMN_WIDTH
        )


def write_auc_excel(
    path: str | Path,
    filenames: Sequence[str],
    headers: Sequence[str],
    values: np.ndarray,
    params: dict[str, Any] | None = None,
) -> Path:
    """写出 AUC 结果表，并按需附加参数记录表。

    Args:
        path: 目标 xlsx 路径。
        filenames: 每个文件对应的一行名称。
        headers: 时间段列名，与 values 的列一一对应。
        values: 形状为 (文件数, 时间段数) 的 AUC 矩阵，NaN 写为空单元格。
        params: 需要落盘的有效参数；None 表示不写第二张表。

    Returns:
        实际写入的路径。
    """
    target = Path(path)
    workbook = Workbook()

    sheet = workbook.active
    sheet.title = EXCEL_SHEET_TITLE
    sheet.append([EXCEL_FILENAME_COLUMN, *headers])
    for row_index, filename in enumerate(filenames):
        row: list[object] = [str(filename)]
        for column in range(values.shape[1]):
            value = values[row_index, column]
            # NaN 表示该文件在对应时间窗内没有样本，写为空单元格而不是 0。
            row.append(None if np.isnan(value) else float(value))
        sheet.append(row)

    widths = {
        1: max(
            [len(EXCEL_FILENAME_COLUMN)]
            + [len(str(name)) for name in filenames]
        )
        + 2
    }
    for offset, header in enumerate(headers, start=2):
        widths[offset] = len(str(header)) + 4
    _fit_columns(sheet, widths)
    sheet.freeze_panes = "B2"

    if params:
        param_sheet = workbook.create_sheet(PARAMS_SHEET_TITLE)
        param_sheet.append(list(PARAMS_COLUMN_TITLES))
        for key, value in params.items():
            param_sheet.append([str(key), _format_param(value)])
        _fit_columns(
            param_sheet,
            {
                1: max([len(str(key)) for key in params] + [len(PARAMS_COLUMN_TITLES[0])]) + 2,
                2: max(
                    [len(str(_format_param(value))) for value in params.values()]
                    + [len(PARAMS_COLUMN_TITLES[1])]
                )
                + 2,
            },
        )
        param_sheet.freeze_panes = "A2"

    workbook.save(target)
    return target
