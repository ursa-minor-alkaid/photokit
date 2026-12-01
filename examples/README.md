# 示例 PPD 数据

本目录包含两个真实的 pyPhotometry 录制文件，用于试用命令行与图形界面。

| 文件 | 受试者 | 采样率 | 时长 | 大小 |
|---|---|---|---|---|
| `data/m17-R-2018-12-12-090409.ppd` | m17-R | 130 Hz | 60.79 min | 1.9 MB |
| `data/m53_NAc_L-2019-11-24-093939.ppd` | m53_NAc_L | 130 Hz | 90.42 min | 2.8 MB |

两个文件都是双色时间分割模式，包含两路模拟信号与两路数字信号。

## 数据来源

两个文件都是 pyPhotometry 格式的公开录制数据，发布者为 pyPhotometry 的作者 Thomas Akam：

- 文件格式：pyPhotometry 双色时间分割模式
- 上游以 GPL-3.0 许可发布，数据版权归原作者

## 用法

建议先把 `.ppd` 复制到单独的工作目录，避免生成的图片和 MAT 与原始数据混在一起：

```bash
mkdir examples/work
copy examples\data\*.ppd examples\work\
python -m photokit stage1 --input-dir examples/work
python -m photokit stage2 --mat-file examples/work/BatchAnalysis_15min_Data.mat
```

也可以直接用图形界面：`python scripts/gui.py`，第一段选择 `examples/data` 或复制后的工作目录即可。

第一段默认只分析前 15 分钟，原始文件时长更长，脚本会截取 0 到 15 分钟并附加 10 秒 buffer。第二段默认按 0-5、5-10、10-15 分钟计算 AUC。
