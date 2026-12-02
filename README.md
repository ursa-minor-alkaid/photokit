# photokit：光纤光度法钙信号预处理与分析

photokit 用于批量分析光纤光度法（fiber photometry）数据。流程分为两个阶段：先将 PPD 原始录制转换为 dF/F 并汇总为 MAT 文件，再按时间窗计算分段 AUC。

- 预处理（stage1）与分段 AUC（stage2）分别提供独立入口，默认参数统一维护。
- 所有影响分析结果的参数均可在图形界面或命令行中显式设置。
- 绘图样式统一在绘图层定义，包括配色、透明度、线宽、标注方式、描边和标签旋转，不向用户开放。
- 每次运行的参数都会写入输出文件，便于复现分析。

## 一、两段流程

```text
PPD 文件 ──┐
           ├─ stage1 ─→ Figures_Preprocessing/*.png  +  BatchAnalysis_15min_Data.mat
           │                                                        │
           └────────────────────────────────────────────────────────┴─ stage2 ─→ Figures_AUC_Analysis/*.png
                                                                                  AUC_Results.xlsx
```

### 第一段：PPD → dF/F + MAT

对输入目录中的每个 `.ppd` 文件依次执行：降采样、截取指定时长（额外保留 10 s 用于滤波）、中值滤波、10 Hz 低通滤波、GCaMP 与 Isosbestic 信号的直线拟合、dF/F 计算和滑动平均。每个文件生成一张双联图，展示原始信号和 dF/F；所有信号汇总保存到一个 MAT 文件。

### 第二段：MAT → 分段 AUC + Excel

读取 MAT 文件，按指定时间窗（左闭右开）对 dF/F 积分，计算每只动物各时间段的 AUC，单位为 `%·min`。输出包括逐文件 AUC 图、汇总柱状图（平均 AUC ± SEM）和 Excel 表格。

## 二、目录结构

```text
photokit/
├── photokit/               主包
│   ├── config/               常量与用户参数默认值
│   ├── models.py             数据结构定义
│   ├── numerics/             滤波、平滑、积分与稳健回归
│   ├── io/                   PPD / MAT / Excel 读写
│   ├── processing/           纯信号处理计算（预处理、分段 AUC）
│   ├── plotting/             统一样式、Figure 构造与保存
│   ├── pipelines/            两段流程编排（run_stage1 / run_stage2）
│   ├── ui/                   进度汇报协议与文件选择窗口
│   ├── gui/                  PySide6 界面（主题、控件、面板、主窗口）
│   ├── cli/                  命令行参数解析
│   └── utils/                格式化与文件发现
├── tests/e2e.py              端到端自检
├── examples/                 两个真实 pyPhotometry 示例录制文件
├── scripts/
│   ├── _bootstrap.py         入口脚本的 sys.path 引导
│   ├── gui.py                图形界面入口（显示控制台）
│   ├── launch.py             启动失败时显示对话框并记录日志
│   └── make_shortcut.py      生成桌面快捷方式
├── 启动光度分析.bat           双击启动，自动选择解释器
├── logs/launcher.log         启动异常记录（首次出现异常时生成）
├── selftest.py               自检入口
├── requirements.txt / pyproject.toml
└── README.md
```

各层按单向依赖组织：命令行和图形界面调用管线，管线负责组合信号计算、文件读写和绘图功能；计算层不依赖文件、绘图或界面。

## 三、安装

需要 Python 3.10 或更高版本：

```bash
python -m pip install -r requirements.txt
```

图形界面还需要 PySide6。项目仅使用 QtCore、QtGui 和 QtWidgets，安装 Essentials 版本即可：

```bash
python -m pip install "PySide6-Essentials>=6.6,<6.12" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 本机 `D:\Non_C_Drive_Software\Anaconda\python.exe` 已安装全部依赖，可将以下命令中的 `python` 替换为该解释器的完整路径。

安装为本地包后，还可使用 `photokit` 命令：

```bash
python -m pip install -e .
```

## 四、快速开始

### 0. 双击启动

安装依赖后，双击项目根目录下的 `启动光度分析.bat` 即可打开图形界面，无需输入命令。

如需在桌面创建快捷方式，运行以下命令。脚本会生成带图标的「光纤光度分析」快捷方式；重复运行可更新快捷方式。使用 `--where both` 可在开始菜单中同时创建快捷方式：

```bash
python scripts/make_shortcut.py
```

两个入口都会自动选择解释器：脚本依次检查 `PHOTOKIT_PYTHON` 环境变量、Anaconda / Miniconda 常规安装路径和 `PATH`，选择能够 `import PySide6` 的 `pythonw.exe`。因此，系统中安装多个 Python 环境时，无需手动指定解释器。

如果界面无法启动，可查看 `logs/launcher.log`。缺少依赖或启动异常会记录在该文件中，并显示说明对话框，不会无提示退出。

### 1. 图形界面（推荐）

![界面预览](docs/gui-preview.png)

```bash
python scripts/gui.py    # 显示控制台，便于查看错误信息
python -m photokit gui   # 等效命令
photokit-gui             # 安装本地包后可用
```

界面包含「预处理」和「分段 AUC」两个标签页，每页按「选择数据 → 设置参数 → 运行分析」组织。

- **预处理**：选择包含 `.ppd` 文件的文件夹，也可将文件夹拖入输入框。设置分析时长和滤波参数后，点击「开始预处理」。完成后，点击「下一步：分段 AUC →」切换到第二段，生成的 MAT 文件会自动填入。
- **分段 AUC**：选择 MAT 文件，在表格中编辑时间段（开始秒、结束秒和段名），可添加或删除行。设置完成后点击「开始分析」。预览下拉列表的最后一项为汇总柱状图。
- 参数会自动保存，下次启动时沿用上次设置。分析过程中可随时取消，已完成的文件会保留。
- 快捷键：`F5` / `Ctrl+Enter` 运行当前段，`Ctrl+O` 选择输入，`Ctrl+1` / `Ctrl+2` 切换标签页，`Ctrl+L` 清空日志，`Insert` 在时间段表格中添加一行。

### 2. 命令行

第一段：

```bash
# 通过对话框选择目录
python -m photokit stage1

# 指定输入目录，输出 EPS 格式
python -m photokit stage1 --input-dir "D:\data\mouse01" --figure-format eps

# 自定义 MAT 输出路径和平滑点数
python -m photokit stage1 --input-dir data --smooth-span 30 --output-mat result/Batch.mat
```

第二段：

```bash
# 使用默认三段
python -m photokit stage2 --mat-file "D:\data\BatchAnalysis_15min_Data.mat"

# 自定义两段，段名用作 Excel 列名
python -m photokit stage2 --mat-file data.mat --segment 0,120 --segment 120,300 \
    --name baseline --name stim

# 不保存汇总图
python -m photokit stage2 --mat-file data.mat --no-summary
```

`scripts/gui.py` 和 `python -m photokit <子命令>` 均可作为程序入口；各子命令的 `--help` 可查看参数说明和示例。

### 3. 使用示例数据

```bash
mkdir examples\work
copy examples\data\*.ppd examples\work\
python -m photokit stage1 --input-dir examples/work
python -m photokit stage2 --mat-file examples/work/BatchAnalysis_15min_Data.mat
```

## 五、参数说明

### 第一段（stage1）

| 参数 | 默认值 | GUI | 命令行 |
|---|---|---|---|
| 输入目录 | 必填 | 目录框 / 拖放 | `--input-dir` |
| 分析时长 | 15 min | 数值框 | `--total-minutes` |
| 降采样因子 | 5 | 数值框 | `--combine-every-n` |
| 平滑点数 | 10 | 数值框 | `--smooth-span` |
| 对照拟合 | `ols` | 下拉框 | `--fit-method {ols,irls}` |
| 图片格式 | `png` | 下拉框 | `--figure-format {png,eps,both}` |
| 保存参数 | 开启 | 复选框 | `--save-params` / `--no-save-params` |
| MAT 输出路径 | 自动命名 | 路径框 | `--output-mat` |

说明：

- **平滑点数**：设置为偶数时自动减 1，例如 10 点实际使用 9 点，以保证窗口以当前样本为中心；`0` 表示不进行平滑。
- **降采样因子**：用于确定滤波前的采样率。`原始采样率 / N` 必须大于 20 Hz，否则 10 Hz 低通滤波会因超过奈奎斯特频率而报错。
- **对照拟合**：`ols` 表示普通最小二乘；`irls` 使用 Tukey bisquare 稳健回归，减少神经事件对应离群点对拟合斜率的影响。
- **固定滤波参数**：中值滤波阶数为 20（偶数窗口，边缘截断），低通滤波为 10 Hz 二阶滤波，截取时长时额外保留 10 s 缓冲。这些参数定义在 `photokit/config/constants.py` 中，不提供界面或命令行选项。
- **MAT 输出路径**：留空时按分析时长自动命名，例如 `BatchAnalysis_15min_Data.mat`；填写相对路径时，以输入目录为基准。

### 第二段（stage2）

| 参数 | 默认值 | GUI | 命令行 |
|---|---|---|---|
| 输入 MAT | 必填 | 路径框 / 拖放 | `--mat-file` |
| 时间段 | `0-300 / 300-600 / 600-900` | 分段编辑器 | `--segment START,END`（可重复） |
| 段名 | `0-5min / 5-10min / 10-15min` | 分段编辑器 | `--name`（可重复） |
| Excel 路径 | `AUC_Results.xlsx` | 路径框 | `--excel-path` |
| 图片格式 | `png` | 下拉框 | `--figure-format` |
| 汇总柱状图 | 保存 | 复选框 | `--no-summary` |

说明：

- 区间采用左闭右开规则：`0,300` 统计 `[0, 300)` 秒。
- 段名直接用作 Excel 列名，不提供单独的表头覆盖参数。
- 省略 `--name` 时，按时间窗自动生成段名，例如 `0-5min`、`0-90s`。
- 汇总图和单文件图的横轴范围统一自适应，末段结束时间后增加 10 s。

## 六、输出与复现记录

第一段在输入目录中生成：

```text
Figures_Preprocessing\<文件名>_Preprocess.png
BatchAnalysis_15min_Data.mat
```

第二段在 MAT 文件所在目录生成：

```text
Figures_AUC_Analysis\<文件名>_AUC.png
Figures_AUC_Analysis\AUC_Summary.png
AUC_Results.xlsx
```

- MAT 文件的 `params` 字段记录分析时长、降采样、平滑、拟合方法、图片格式和输出路径；使用 `--no-save-params` 可关闭。
- Excel 文件的第二张工作表 `Params` 记录 MAT 路径、分段、段名、Excel 路径、图片格式和汇总图开关。
- 这些字段仅用于复现记录，读取文件时不依赖这些信息；早期版本生成的 MAT 文件也可直接用于第二段。

## 七、自检

```bash
python selftest.py            # 在临时目录中运行两段流程，结束后清理
python selftest.py --keep     # 保留输出文件，便于查看图片
```

自检会生成两个模拟 PPD 文件，覆盖滤波与平滑函数的边界情况、PPD 读写、默认参数和自定义参数、输出路径规则、MAT `params`、Excel 表头与数值、AUC 与重新积分的一致性、汇总图和参数表。

## 八、二次开发

```python
from photokit import run_stage1, run_stage2

result = run_stage1(input_dir=r"D:\data\mouse01", total_minutes=15)
result = run_stage2(mat_file=result["mat_file"], segments=[(0, 300), (300, 600)])
```

- 所有参数均通过显式关键字传入，默认值见 `photokit/config/defaults.py`。
- 传入 `reporter`（实现 `ProgressReporter` 协议）可将进度接入自定义界面；传入 `cancel_event`（`threading.Event`）可中止运行，已完成部分会保存。
- 绘图层提供 `build_preprocessing_figure`、`build_auc_figure` 和 `build_summary_figure`，返回未保存的 `Figure` 对象，可嵌入其他界面框架。
- 调整绘图样式时，只需修改 `photokit/plotting/` 中的模块级常量，无需在函数签名中添加样式参数。
- 界面结构：`gui/theme.py`（配色、尺寸常量与 QSS）、`gui/widgets.py`（面板、路径框、分段表格和日志）、`gui/panels.py`（两段表单与底部工具栏）、`gui/workers.py`（后台线程）。

## 九、文件说明

| 文件 / 目录 | 说明 |
|---|---|
| `scripts/gui.py` | 图形界面入口 |
| `scripts/_bootstrap.py` | 入口脚本的 sys.path 引导 |
| `photokit/config/` | 常量与用户参数默认值 |
| `photokit/models.py` | 数据结构定义 |
| `photokit/numerics/` | 中值滤波、滑动平均、低通、零相位滤波、梯形积分与 IRLS 稳健回归 |
| `photokit/io/` | PPD 读取、MAT 保存与读取、Excel 导出 |
| `photokit/processing/` | dF/F 预处理与分段 AUC 算法 |
| `photokit/plotting/` | 统一样式、Figure 构造与保存 |
| `photokit/pipelines/` | 两段流程编排 |
| `photokit/gui/` | PySide6 界面 |
| `photokit/cli/` | 命令行参数解析 |
| `tests/e2e.py` | 合成数据端到端自检 |
| `examples/data/` | 两个真实 pyPhotometry 示例录制文件 |
