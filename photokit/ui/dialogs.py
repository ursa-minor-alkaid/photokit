# -*- coding: utf-8 -*-
"""桌面文件选择对话框。

这是当前唯一的图形交互代码，集中在 UI 层。后续开发完整 GUI 时可直接
替换本模块或绕过它传入显式路径。
"""

from __future__ import annotations

from pathlib import Path


def ask_directory(initial_dir: str | Path) -> Path | None:
    """弹出文件夹选择窗口。

    Args:
        initial_dir: 打开时的初始目录。

    Returns:
        选中的目录；用户取消时返回 None。

    Raises:
        RuntimeError: 当前环境无法创建窗口。
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:  # pragma: no cover - 取决于运行环境
        raise RuntimeError(f"无法打开文件夹选择窗口：{exc}") from exc

    root = tk.Tk()
    root.withdraw()
    root.update()
    selected = filedialog.askdirectory(
        title="选择包含 PPD 文件的文件夹",
        initialdir=str(initial_dir),
    )
    root.destroy()
    if not selected:
        return None
    return Path(selected)


def ask_mat_file(initial_dir: str | Path) -> Path | None:
    """弹出文件选择窗口，用于选择第一段生成的 .mat 文件。

    Args:
        initial_dir: 打开时的初始目录。

    Returns:
        选中的文件；用户取消时返回 None。

    Raises:
        RuntimeError: 当前环境无法创建窗口。
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:  # pragma: no cover - 取决于运行环境
        raise RuntimeError(f"无法打开文件选择窗口：{exc}") from exc

    root = tk.Tk()
    root.withdraw()
    root.update()
    selected = filedialog.askopenfilename(
        title="选择 Script 1 生成的 .mat 文件",
        initialdir=str(initial_dir),
        filetypes=[("MAT 文件", "*.mat"), ("所有文件", "*.*")],
    )
    root.destroy()
    if not selected:
        return None
    return Path(selected)
