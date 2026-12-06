# -*- coding: utf-8 -*-
"""MAT 文件读写。

在两段处理之间传递一次批量分析的结果。保存时按固定形状写入：文件名为
1xN 数组，dff 为 1xN 行向量，其余信号为 Nx1 列向量。读取时字段名先做
归一化（去掉下划线并转小写）再匹配，因此早期版本输出的 MAT 也能直接
读入。

    session_signals
    ├── analyzed_files   1xN 数组，每格一个文件名
    ├── dff              1xN 数组，每格一个 1xN 行向量
    ├── time_axis        1xN 数组，每格一个 Nx1 列向量
    ├── gcamp            同上
    ├── isosbestic       同上
    ├── fitted_isos      同上
    └── params           可选 dict
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.io import loadmat, savemat

from photokit.models import SessionSignals

# 结果变量的名字。读取时优先按这个名字找，找不到再退回到文件中唯一的
# 结构体变量，兼容早期输出。
SIGNALS_VARIABLE = "session_signals"

# 归一化后的字段名 -> 内存字段名。归一化见 `_normalize_key`，字段名中的
# 下划线与大小写差异因此会被忽略。
_FIELD_NAMES = {
    "analyzedfiles": "analyzed_files",
    "dff": "dff",
    "timeaxis": "time_axis",
    "gcamp": "gcamp",
    "isosbestic": "isosbestic",
    "fittedisos": "fitted_isos",
    "params": "params",
}


def _normalize_key(name: str) -> str:
    """去掉下划线并转小写，用于匹配 MAT 中的字段名。"""
    return str(name).replace("_", "").lower()


def _cell_row(items: list) -> np.ndarray:
    """把序列转成 1xN 的对象数组，每格放一个元素。"""
    array = np.empty((1, len(items)), dtype=object)
    for index, item in enumerate(items):
        array[0, index] = item
    return array


def save_session_mat(mat_path: str | Path, signals: SessionSignals) -> Path:
    """把一次批量分析的结果写入 MAT。

    Returns:
        实际写入的 MAT 路径。
    """
    path = Path(mat_path)
    structure = {
        "analyzed_files": _cell_row(
            [str(name) for name in signals["analyzed_files"]]
        ),
    }

    dff_cells = np.empty((1, len(signals["dff"])), dtype=object)
    for index, values in enumerate(signals["dff"]):
        # 每个 dff 单独存成行向量，避免不同长度的录制被压成二维数值数组。
        dff_cells[0, index] = np.asarray(values, dtype=float).reshape(1, -1)
    structure["dff"] = dff_cells

    for field in ("time_axis", "gcamp", "isosbestic", "fitted_isos"):
        cells = np.empty((1, len(signals[field])), dtype=object)
        for index, values in enumerate(signals[field]):
            cells[0, index] = np.asarray(values, dtype=float).reshape(-1, 1)
        structure[field] = cells

    if signals.get("params") is not None:
        structure["params"] = dict(signals["params"])

    savemat(path, {SIGNALS_VARIABLE: structure}, do_compression=True)
    return path


def _to_list(value) -> list:
    """把 MAT 中的数组 / 单个值统一成 Python list。"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, np.ndarray):
        if value.dtype == object:
            return list(value.ravel(order="C"))
        if value.dtype.kind in ("U", "S"):
            if value.ndim <= 1:
                return [str(item) for item in value.ravel()]
            # 字符矩阵：每一行是一个字符串
            return ["".join(row.tolist()).rstrip() for row in value]
        if value.ndim == 1 and value.size == 1:
            return [value.item()]
        return [value]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]


def _as_vector(value) -> np.ndarray:
    array = np.asarray(value, dtype=float)
    return array.ravel(order="C")


def _locate_structure(path: Path, mat: dict) -> dict:
    """取出结果结构体。

    优先按结果变量名查找；找不到时，若文件中只有一个结构体变量，就用
    它，从而兼容早期版本的输出文件。
    """
    structure = mat.get(SIGNALS_VARIABLE)
    if isinstance(structure, dict):
        return structure

    candidates = [
        value
        for key, value in mat.items()
        if not key.startswith("__") and isinstance(value, dict)
    ]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise KeyError(f"{path.name} 中没有 {SIGNALS_VARIABLE} 变量")
    raise TypeError(
        f"{path.name} 中有多个候选结构，无法确定哪一个是分析结果"
    )


def _index_fields(structure: dict) -> dict:
    """按归一化规则把结构体字段映射成内存字段名。"""
    indexed: dict = {}
    for key, value in structure.items():
        canonical = _FIELD_NAMES.get(_normalize_key(key))
        if canonical is not None:
            indexed[canonical] = value
    return indexed


def load_session_mat(mat_path: str | Path) -> dict:
    """读取 MAT 中的批量分析结果，返回 Python 字典。

    字段名归一化后匹配，兼容早期版本保存的文件。

    Raises:
        KeyError: 文件中没有可识别的结果变量或必要字段。
        TypeError: 结果结构无法识别。
        ValueError: 文件数量或时间轴长度不一致。
    """
    path = Path(mat_path)
    mat = loadmat(path, simplify_cells=True)
    fields = _index_fields(_locate_structure(path, mat))

    # 只把文件名、dF/F 和时间轴视为第二段必需字段；其余通道用于预览。
    missing = [
        name for name in ("analyzed_files", "dff", "time_axis") if name not in fields
    ]
    if missing:
        raise KeyError(f"{path.name} 缺少必要字段：{'、'.join(missing)}")

    names = [str(item).strip() for item in _to_list(fields["analyzed_files"])]
    dff_items = _to_list(fields["dff"])
    time_items = _to_list(fields["time_axis"])

    # 三组数组均按文件排列；数量不一致时无法建立可靠的文件对应关系。
    if not (len(names) == len(dff_items) == len(time_items)):
        raise ValueError(
            "MAT 中 analyzed_files、dff、time_axis 的文件数量不一致："
            f"{len(names)} / {len(dff_items)} / {len(time_items)}"
        )

    dff = [_as_vector(item) for item in dff_items]
    time_axis = [_as_vector(item) for item in time_items]
    for name, t, y in zip(names, time_axis, dff):
        if t.size != y.size:
            raise ValueError(
                f"{name} 的 time_axis 与 dff 长度不一致：{t.size} / {y.size}"
            )

    result = {
        "analyzed_files": names,
        "dff": dff,
        "time_axis": time_axis,
        "params": fields.get("params"),
    }
    for field in ("gcamp", "isosbestic", "fitted_isos"):
        if field in fields:
            result[field] = [_as_vector(item) for item in _to_list(fields[field])]
    return result


def load_session_summary(mat_path: str | Path) -> list[tuple[str, float]]:
    """读取 MAT 中每个录制的名称与时长，用于界面清单展示。

    Args:
        mat_path: MAT 文件路径。

    Returns:
        (文件名, 时长秒) 列表；时间轴为空时长度记为 0.0。
    """
    data = load_session_mat(mat_path)
    return [
        (name, float(time_axis[-1]) if time_axis.size else 0.0)
        for name, time_axis in zip(data["analyzed_files"], data["time_axis"])
    ]


def load_session_filenames(mat_path: str | Path) -> list[str]:
    """读取 MAT 中的录制文件名，用于推算输出图片的实际路径。

    Args:
        mat_path: MAT 文件路径。

    Returns:
        与 MAT 中记录顺序一致的显示名列表。
    """
    return list(load_session_mat(mat_path)["analyzed_files"])

