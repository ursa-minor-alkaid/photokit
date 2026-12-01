# -*- coding: utf-8 -*-
"""PPD 文件读写。

PPD 是 pyPhotometry 的二进制记录格式：

    2 字节头长度（小端） + UTF-8 JSON 头 + uint16 采样字

每个采样字的最低位是数字通道，其余位是两个模拟通道的交替编码。

文件格式与读取思路来自 pyPhotometry（Thomas Akam，GPLv3）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import numpy as np

from photokit.models import PpdData


def read_ppd(file_path: str | Path) -> PpdData:
    """读取 pyPhotometry 的 .ppd 文件。

    Args:
        file_path: PPD 文件路径。

    Returns:
        含 PPD 头信息与各通道数组的字典，至少包含 subject_ID、date_time、
        mode、sampling_rate、analog_1、analog_2、digital_1、digital_2、time。
    """
    path = Path(file_path)
    with path.open("rb") as handle:
        header_size_bytes = handle.read(2)
        if len(header_size_bytes) != 2:
            raise ValueError(f"{path.name} 不是有效的 PPD 文件（文件太短）")
        header_size = int.from_bytes(header_size_bytes, "little")
        header_bytes = handle.read(header_size)
        raw = np.frombuffer(handle.read(), dtype="<u2")

    header = json.loads(header_bytes.decode("utf-8"))
    volts_per_division = header["volts_per_division"]
    sampling_rate = float(header["sampling_rate"])

    analog = raw >> 1
    digital = (raw & 1).astype(bool)
    # 相邻两个采样字分属通道 1 和 2；先解复用，再分别换算为电压。
    analog_1 = analog[0::2].astype(float) * float(volts_per_division[0])
    analog_2 = analog[1::2].astype(float) * float(volts_per_division[1])
    digital_1 = digital[0::2]
    digital_2 = digital[1::2]
    time_ms = np.arange(analog_1.size, dtype=float) * 1000.0 / sampling_rate

    result: PpdData = dict(header)  # type: ignore[assignment]
    # 头信息原样保留，采样数组与换算后的采样率覆盖同名头字段。
    result.update(
        {
            "analog_1": analog_1,
            "analog_2": analog_2,
            "digital_1": digital_1,
            "digital_2": digital_2,
            "time": time_ms,
            "sampling_rate": sampling_rate,
        }
    )
    return result


def write_ppd(
    file_path: str | Path,
    analog_1: np.ndarray,
    analog_2: np.ndarray,
    sampling_rate: float,
    volts_per_division: Sequence[float] = (0.0003125, 0.0003125),
    subject_ID: str = "selftest",
    digital_1: np.ndarray | None = None,
    digital_2: np.ndarray | None = None,
) -> Path:
    """生成一个可用于测试的 PPD 文件（按 pyPhotometry 格式）。

    该函数不参与正式分析，只用于自检与示例数据构造。

    Returns:
        写入的文件路径。
    """
    path = Path(file_path)
    a1 = np.asarray(analog_1, dtype=float).ravel()
    a2 = np.asarray(analog_2, dtype=float).ravel()
    if a1.size != a2.size:
        raise ValueError("analog_1 与 analog_2 长度必须一致")
    n = a1.size

    vpd = [float(volts_per_division[0]), float(volts_per_division[1])]
    counts_1 = np.clip(np.rint(a1 / vpd[0]), 0, 32767).astype(np.uint16)
    counts_2 = np.clip(np.rint(a2 / vpd[1]), 0, 32767).astype(np.uint16)

    if digital_1 is None:
        digital_1 = np.zeros(n, dtype=np.uint16)
    if digital_2 is None:
        digital_2 = np.zeros(n, dtype=np.uint16)
    d1 = (np.asarray(digital_1).astype(np.uint16).ravel() & 1)
    d2 = (np.asarray(digital_2).astype(np.uint16).ravel() & 1)

    words = np.empty(n * 2, dtype="<u2")
    words[0::2] = (counts_1 << 1) | d1
    words[1::2] = (counts_2 << 1) | d2

    header = {
        "subject_ID": subject_ID,
        "date_time": "2026-01-01T00:00:00",
        "mode": "two colour time division",
        "sampling_rate": float(sampling_rate),
        "LED_current": [20, 20],
        "volts_per_division": vpd,
        "version": "selftest",
    }
    header_bytes = json.dumps(header, ensure_ascii=False).encode("utf-8")
    if len(header_bytes) > 65535:
        raise ValueError("PPD 头信息过长")

    with path.open("wb") as handle:
        handle.write(len(header_bytes).to_bytes(2, "little"))
        handle.write(header_bytes)
        handle.write(words.tobytes())
    return path
