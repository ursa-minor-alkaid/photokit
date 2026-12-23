<h1 align="center">photokit：光纤光度法钙信号预处理与分析</h1>

<p align="center">当前版本：0.2.2</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/analysis-numpy%20%7C%20scipy-013243?logo=numpy&logoColor=white" alt="numpy">
  <img src="https://img.shields.io/badge/output-PNG%20%7C%20MAT%20%7C%20XLSX-brightgreen" alt="output">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red.svg" alt="License: MITNC-1.0"></a>
</p>

<p align="center">
  <a href="docs/README.en.md">English</a> ·
  <b>简体中文</b> ·
  <a href="docs/README.fr.md">Français</a>
</p>

photokit 用于批量分析光纤光度法（fiber photometry）数据。流程分为两个阶段：先将 PPD 原始录制转换为 dF/F 并汇总为 MAT 文件，再按时间窗计算分段 AUC、均值、峰值与峰数量。

- 预处理（stage1）与分段指标分析（stage2）分别提供独立入口，默认参数统一维护。
- 所有影响分析结果的参数均可在图形界面或命令行中显式设置。
- 曲线与 AUC 指标的颜色可在图形界面右侧「颜色配置」中调整：预设色板、可视化色盘与手动输入三种方式，改色立即作用于预览；线宽、字号与标注位置等版式固定定义在绘图层，不通过界面调节。
- 每次运行的参数都会写入输出文件，便于复现分析。

---

## 两段流程

```text
PPD 文件 ──┐
           ├─ stage1 ─→ Figures_Preprocessing/*.png  +  BatchAnalysis_15min_Data.mat
           │                                                        │
           └────────────────────────────────────────────────────────┴─ stage2 ─→ Figures_AUC_Analysis/*.png
                                                                                  AUC_Results.xlsx
```

### 第一段：PPD → dF/F + MAT

对输入的每个 `.ppd` 文件依次执行：降采样、截取指定时长（额外保留 10 s 用于滤波）、中值滤波、10 Hz 低通滤波、GCaMP 与 Isosbestic 信号的直线拟合、dF/F 计算和滑动平均。输入可以是一次选中的多个文件、一个文件夹，或两者的混合；文件夹只取顶层的 `.ppd`，不递归。每个文件生成一张双联图，展示原始信号和 dF/F；所有信号汇总保存到一个 MAT 文件。

### 第二段：MAT → 分段指标 + Excel

读取 MAT 文件，按指定时间窗（左闭右开）计算每只动物各时间段的指标：

- **AUC**：dF/F 对时间的定积分，单位为 `%·min`。
- **均值**：时间窗内 dF/F 的算术平均，单位为 `%`。
- **峰值**：时间窗内 dF/F 的最大值（忽略 NaN；全为 NaN 时为空），单位为 `%`。
- **峰数量**：时间窗内峰值不低于阈值的峰个数，仅在给出阈值时统计。峰指严格高于左右相邻样本的局部极大值，首尾样本不计，平台只计一个峰。

输出包括逐文件 AUC 图与 Excel 表格，每个指标在 Excel 中占一张工作表。

---

## 安装

需要 Python 3.10 或更高版本：

```bash
python -m pip install -r requirements.txt
```

`requirements.txt` 已包含图形界面所需的 `PySide6-Essentials>=6.6,<6.12`（界面仅使用 QtCore、QtGui 和 QtWidgets），无需另行安装。如需单独补装界面依赖：

```bash
python -m pip install "PySide6-Essentials>=6.6,<6.12" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 把 `python` 换成任何已装齐依赖的解释器即可（如某个 Python 环境的 `python.exe` 或 `py -3.11`）。

安装为本地包后，还可使用 `photokit` 命令：

```bash
python -m pip install -e .
```

---

## 快速开始

### 双击启动

安装依赖后，双击项目根目录下的 `启动光度分析.bat` 即可打开图形界面，无需输入命令。

如需在桌面创建快捷方式，运行以下命令。脚本会生成带图标的「光纤光度分析」快捷方式；重复运行可更新快捷方式。使用 `--where both` 可在开始菜单中同时创建快捷方式：

```bash
python scripts/make_shortcut.py
```

`启动光度分析.bat` 与 `scripts/make_shortcut.py` 使用同一套依赖检查（导入 `PySide6.QtGui`、`numpy`、`scipy`、`matplotlib`、`openpyxl`）并探测 `py` 启动器登记的安装：bat 依次检查 `PHOTOKIT_PYTHON` 环境变量、Anaconda / Miniconda 等常规安装路径、`py` 启动器和 `PATH`，选择依赖齐全的 `pythonw.exe`，均不满足时回退到同目录的 `photokit-gui.exe`；快捷方式脚本额外支持 `--python` 指定解释器，找不到时直接报错提示安装依赖。因此，系统中安装多个 Python 环境时无需手动指定解释器；未装依赖时 bat 会回退到打包版 exe。

如果界面无法启动，可查看 `logs/launcher.log`。缺少依赖或启动异常会记录在该文件中，并显示说明对话框，不会无提示退出。

### 图形界面（推荐）

![界面预览](docs/gui-preview.png)

```bash
python scripts/gui.py    # 显示控制台，便于查看错误信息
python -m photokit gui   # 等效命令
photokit-gui             # 安装本地包后可用
```

界面包含「预处理」和「分段 AUC」两个标签页，每页按「输入 → 参数 → 输出」组织，输入与输出分属不同面板。

- **预处理**：通过「添加文件…」一次选择多个 `.ppd`，或通过「添加文件夹…」加入整个文件夹，也可直接把文件或文件夹拖入；路径框下方列出当前清单（文件名、所在目录、大小），可逐项移除或整体清空。设置分析时长和滤波参数后，点击「开始预处理」。完成后，点击「下一步：分段 AUC →」切换到第二段，生成的 MAT 文件会自动填入。
- **分段 AUC**：选择 MAT 文件，输入面板下方列出 MAT 内的录制名与时长；在表格中编辑时间段（开始秒、结束秒和段名），可添加或删除行。表格下方的「分析参数」面板集中放「是否显示平均值」「是否显示峰值」与「峰数量（≥ 阈值）」；「输出」面板指定 Excel 路径与图片目录，并调图片格式与是否在图中标注指标。点击「开始分析」后，右栏「结果表」按文件列出各时间段的 AUC、均值、峰值与峰数量，可复制或导出 CSV；Excel 同步保存同一批数值。
- **平均值 / 峰值显示**：两个复选框默认都勾选，与原有行为一致。勾选变化后预览图立即按当前勾选值重绘（无需重新运行），下次运行时导出的图片同样生效。关闭峰值时峰数量标注一并隐藏，Excel 与结果表中的数值不受影响。
- **同名文件**：不同文件夹中出现同名 `.ppd` 时，结果与图片名会自动加父目录前缀（如 `mouse-A_same.ppd`），避免图片互相覆盖、结果表无法区分；文件名不重复时保持原名。
- **输出位置**：MAT、Excel 与图片目录都可单独指定，也可留空。输出基准目录按优先级确定：显式填写的输出目录（阶段一的 MAT 目录、阶段二的 Excel 目录）> 数据所在目录（阶段一为首个输入文件所在目录，阶段二为 MAT 所在目录）> 上次运行的输出目录；留空输出与相对路径都按该基准解析，目录不存在时自动创建。
- **覆盖确认**：数据文件或图片目录中已有同名输出时，运行前会列出将被覆盖的内容并请求确认。
- **图中标注**：默认在每段上方标注 `AUC`、`mean`、`peak`，勾选峰数量时再加 `n`，形如 `n=48 (≥2%)`；段宽不足画布 15% 时只显示 AUC 与峰值。取消「图中标注指标」后恢复只标 AUC；「是否显示平均值」「是否显示峰值」可单独控制对应标注；「图中标注指标」与两项显示开关的勾选变化都按当前勾选值立即重绘预览。导出图片与预览一致。
- **预览缩放**：预览单文件 AUC 图时，图下方出现缩放工具条。「缩放」滑块调节横轴显示的时间宽度，最左为完整横轴，最右缩至全长的 1/50；「位置」滑块在完整横轴内平移视窗；「重置」恢复完整横轴。右侧读数实时显示当前视窗的起止时间与宽度。缩放只影响预览，保存的图片始终是完整横轴。第一段的逐文件 dF/F 图同样带该工具条，上下两个子图（原始信号与 dF/F）同步缩放。
- 参数会自动保存，下次启动时沿用上次设置。分析过程支持取消：取消检查位于读文件后、预处理后与写盘前，取消后不写半条数据、不产生孤儿图，已完成文件的结果保留（并非只在文件之间响应，也不是任意时刻立即中断）。
- 快捷键：`F5` / `Ctrl+Enter` 运行当前段，`Ctrl+O` 添加当前段的输入，`Ctrl+1` / `Ctrl+2` 切换标签页，`Ctrl+L` 清空日志，`Insert` 在时间段表格中添加一行，`Delete` 在输入清单中移除选中文件。

### 命令行

第一段：

```bash
# 通过对话框选择目录
python -m photokit stage1

# 指定输入目录，输出 EPS 格式
python -m photokit stage1 --input-dir "D:\data\mouse01" --figure-format eps

# 混合多个文件与文件夹（--input-file 可重复）
python -m photokit stage1 --input-file "D:\data\a.ppd" --input-file "D:\data\mouse02"

# 自定义 MAT 输出路径、图片目录和平滑点数
python -m photokit stage1 --input-dir data --smooth-span 30 \
    --output-mat result/BatchAnalysis.mat --figure-dir result/figures
```

第二段：

```bash
# 使用默认三段
python -m photokit stage2 --mat-file "D:\data\BatchAnalysis_15min_Data.mat"

# 自定义两段，段名用作 Excel 列名
python -m photokit stage2 --mat-file data.mat --segment 0,120 --segment 120,300 \
    --name baseline --name stim

# 统计各时间段中不低于 2% 的峰数量
python -m photokit stage2 --mat-file data.mat --peak-threshold 2

# 自定义图片输出目录
python -m photokit stage2 --mat-file data.mat --figure-dir results/figures

# 不在图中标注均值、峰值与峰数量，只标 AUC
python -m photokit stage2 --mat-file data.mat --no-annotate
```

`scripts/gui.py` 和 `python -m photokit <子命令>` 均可作为程序入口；各子命令的 `--help` 可查看参数说明和示例。

### 示例数据

```bash
mkdir examples\work
copy examples\data\*.ppd examples\work\
python -m photokit stage1 --input-dir examples/work
python -m photokit stage2 --mat-file examples/work/BatchAnalysis_15min_Data.mat
```

示例文件清单与数据来源见 [`examples/README.md`](examples/README.md)。

---

## 参数说明

### 第一段（stage1）

| 参数 | 默认值 | GUI | 命令行 |
|---|---|---|---|
| 输入 | 必填 | 文件/文件夹多选 + 拖放 + 清单 | `--input-dir` / `--input-file`（可重复） |
| 分析时长 | 15 min | 数值框 | `--total-minutes` |
| 降采样因子 | 5 | 数值框 | `--combine-every-n` |
| 平滑点数 | 10 | 数值框 | `--smooth-span` |
| 对照拟合 | `ols` | 下拉框 | `--fit-method {ols,irls}` |
| 图片格式 | `png` | 下拉框 | `--figure-format {png,eps,both}` |
| 保存参数 | 开启 | 复选框 | `--save-params` / `--no-save-params` |
| MAT 输出目录 | 自动命名 | 目录框 | `--output-mat`（完整文件路径） |
| 图片输出目录 | 自动 | 路径框 | `--figure-dir` |

说明：

- **输入**：可一次选多个文件、一个文件夹，或两者的混合。文件夹只取顶层的 `.ppd`，不递归子目录；重复路径自动去重。不同文件夹中的同名文件会自动加父目录前缀（如 `mouse-A_same.ppd`），图片名、MAT 与 Excel 中的文件名同步使用该显示名。
- **平滑点数**：设置为偶数时自动减 1，例如 10 点实际使用 9 点，以保证窗口以当前样本为中心；`0` 表示不进行平滑。
- **降采样因子**：用于确定滤波前的采样率。`原始采样率 / N` 必须大于 20 Hz，否则 10 Hz 低通滤波会因超过奈奎斯特频率而报错。
- **对照拟合**：`ols` 表示普通最小二乘；`irls` 使用 Tukey bisquare 稳健回归，减少神经事件对应离群点对拟合斜率的影响。
- **固定滤波参数**：中值滤波阶数为 20（偶数窗口，边缘截断），低通滤波为 10 Hz 二阶滤波，截取时长时额外保留 10 s 缓冲。这些参数定义在 `photokit/config/constants.py` 中，不提供界面或命令行选项。
- **MAT 输出目录**：界面只选目录，文件名固定按分析时长生成，例如 `BatchAnalysis_15min_Data.mat`。留空时使用输出基准目录；填写相对目录时同样按输出基准目录解析。输出基准目录优先级：显式填写的 MAT 目录 > 首个输入文件所在目录 > 上次运行的输出目录（显式填写的 MAT 目录即成为图片的基准）。命令行 `--output-mat` 仍接受完整文件路径。
- **图片输出目录**：留空时使用输出基准目录下的 `Figures_Preprocessing`；相对路径同样按输出基准目录解析。目录不存在时自动创建。

### 第二段（stage2）

| 参数 | 默认值 | GUI | 命令行 |
|---|---|---|---|
| 输入 MAT | 必填 | 路径框 / 拖放 | `--mat-file` |
| 时间段 | `0-300 / 300-600 / 600-900` | 分段编辑器 | `--segment START,END`（可重复） |
| 段名 | `0-5min / 5-10min / 10-15min` | 分段编辑器 | `--name`（可重复） |
| Excel 输出目录 | 与 MAT 同目录 | 目录框 | `--excel-path`（完整文件路径） |
| 图片输出目录 | 自动 | 路径框 | `--figure-dir` |
| 图片格式 | `png` | 下拉框 | `--figure-format` |
| 图中标注指标 | 开启 | 复选框 | `--no-annotate` |
| 显示平均值 | 开启 | 复选框 | `--show-mean` / `--no-show-mean` |
| 显示峰值 | 开启 | 复选框 | `--show-peak` / `--no-show-peak` |
| 峰数量阈值 | 不统计 | 复选框 + 数值框 | `--peak-threshold Y` |

说明：

- 区间采用左闭右开规则：`0,300` 统计 `[0, 300)` 秒。
- **输出路径**：界面中 Excel 只选目录，文件名固定为 `AUC_Results.xlsx`；留空时使用输出基准目录。图片目录留空时使用输出基准目录下的 `Figures_AUC_Analysis`。输出基准目录优先级：显式填写的 Excel 目录 > MAT 所在目录 > 上次运行的输出目录（显式填写的 Excel 目录即成为图片的基准）；相对路径按该基准解析，目录不存在时自动创建。命令行 `--excel-path` 仍接受完整文件路径。
- 段名直接用作 Excel 列名，不提供单独的表头覆盖参数。
- 省略 `--name` 时，按时间窗自动生成段名，例如 `0-5min`、`0-90s`。
- 分段图的横轴范围统一自适应，末段结束时间后增加 10 s。
- 峰数量阈值单位为 dF/F (%)，比较规则为大于等于：峰值恰好等于阈值时计入。峰指严格高于左右相邻样本的局部极大值，首尾样本不计，平台只计一个峰。省略 `--peak-threshold` 或取消勾选时不统计该指标。
- 时间窗内没有样本时，该段的 AUC、均值、峰值与峰数量都为空单元格，而不是 0。
- 分段图默认标注 AUC、均值与峰值，给出阈值时再加峰数量；段宽不足画布 15% 时省略均值与峰数量，只保留 AUC 与峰值。`--no-annotate` 取消全部新增标注；`--no-show-mean` / `--no-show-peak` 只关闭对应的单个指标，关闭峰值时峰数量标注一并隐藏。

---

## 输出与复现记录

第一段默认在输出基准目录中生成（基准目录按显式填写 > 首个输入文件所在目录 > 上次输出目录确定；未显式填写时即首个输入文件所在目录）：

```text
Figures_Preprocessing\<文件名>_Preprocess.png
BatchAnalysis_15min_Data.mat
```

第二段默认在 MAT 文件所在目录生成（基准目录按显式填写 > MAT 所在目录 > 上次输出目录确定）：

```text
Figures_AUC_Analysis\<文件名>_AUC.png
AUC_Results.xlsx
```

- 两段的图片目录都可单独指定；指定后图片全部落在该目录，数据文件（MAT / Excel）仍由各自的路径框决定。
- MAT 文件的 `params` 字段记录分析时长（`total_minutes`）、降采样（`combine_every_n`）、平滑（`smooth_span`）、拟合方法（`fit_method`）、图片格式（`figure_formats`）、输入文件清单（`input_files`）、输入目录（`input_dir`）、输出 MAT（`output_mat`）、图片目录（`figure_dir`）、保存开关（`save_params`）与曲线颜色（`curve_colors`）；使用 `--no-save-params` 可关闭。
- Excel 按指标分表：`Sheet1` 为 AUC（与历史版本列结构一致），其后为 `Mean`、`Peak`，给出阈值时再追加 `PeakCount`，最后是 `Params`。各数据表布局相同，第一列文件名，其余列为段名。
- `Params` 表记录 MAT 路径（`mat_file`）、分段（`segments`）、段名（`segment_names`）、Excel 路径（`excel_path`）、图片格式（`figure_formats`）、图片目录（`figure_dir`）、峰数量阈值（`peak_threshold`，未统计时记为「未统计」）、图中标注开关（`annotate_metrics`）、均值/峰值显示开关（`show_mean` / `show_peak`）以及曲线、标注与填充颜色（`curve_colors` / `metric_colors` / `fill_colors`）。
- 单文件 AUC 图与预览共用同一构造函数，标注内容一致；界面的结果表与 Excel 使用同一批内存矩阵，数值相同。
- 这些字段仅用于复现记录，读取文件时不依赖这些信息；早期版本生成的 MAT 文件也可直接用于第二段。

---

## 自检

```bash
python selftest.py            # 在临时目录中运行两段流程，结束后清理
python selftest.py --keep     # 保留输出文件，便于查看图片
```

自检会生成两个模拟 PPD 文件，覆盖滤波与平滑函数的边界情况、PPD 读写、默认参数和自定义参数、输出路径规则、文件与文件夹混合输入、同名去歧义、自定义图片目录、MAT `params`、Excel 表头与数值、AUC / 均值 / 峰值 / 峰数量与独立计算的一致性、参数表。

---

## 二次开发

```python
from photokit import run_stage1, run_stage2

result = run_stage1(input_dir=r"D:\data\mouse01", total_minutes=15)
# 或混合文件与文件夹，并指定图片目录
result = run_stage1(
    input_files=[r"D:\data\a.ppd", r"D:\data\mouse02"],
    figure_dir=r"D:\results\figures",
)
result = run_stage2(
    mat_file=result["mat_file"],
    segments=[(0, 300), (300, 600)],
    figure_dir=r"D:\results\auc_figures",
    peak_threshold=2.0,   # 省略或 None 表示不统计峰数量
)
result["auc"], result["mean"], result["peak"], result["peak_count"]
```

- 所有参数均通过显式关键字传入，默认值见 `photokit/config/defaults.py`。
- `run_stage1` 的 `input_dir` 与 `input_files` 可同时使用：前者添加一个目录来源，后者可重复添加文件或目录；两者都会被展开、去重，并按顶层文件名排序。
- `figure_dir` 留空时回落到基准目录下的 `Figures_Preprocessing` / `Figures_AUC_Analysis`；相对路径按基准目录解析，目录会自动创建。
- `run_stage2` 返回的 `auc` / `mean` / `peak` 都是 `(文件数, 时间段数)` 矩阵；`peak_count` 始终存在，未给出 `peak_threshold`（为 `None`）时为 `None`。
- 传入 `reporter`（实现 `ProgressReporter` 协议）可将进度接入自定义界面；传入 `cancel_event`（`threading.Event`）可协作取消：检查点位于读文件后、预处理后与写盘前，取消后不写半条数据、不产生孤儿图，已完成文件的结果会保存。
- 绘图层提供 `build_preprocessing_figure(filename, trace, total_minutes, curve_colors=None)`（仅 `curve_colors` 可选，返回未保存的 `Figure`）与 `build_auc_figure(filename, time_seconds, dff, segments, ..., curve_colors=None, metric_colors=None, fill_colors=None)`（返回 `(各段 AUC 数组, Figure)`）；另有 `plot_preprocessing_figure` / `plot_auc_figure` 负责保存并返回图片路径（AUC 版同时返回各段 AUC 数组），颜色缺省时使用 `photokit/config/defaults.py` 中的默认配色。
- 线宽、字号与标注位置固定在 `photokit/plotting/` 的模块级常量中；颜色属于用户可见参数，默认值集中在 `photokit/config/defaults.py`。
- 界面结构：`gui/theme.py`（配色、尺寸常量与 QSS）、`gui/widgets.py`（面板、路径框、输入清单、录制清单、分段表格和日志）、`gui/colors.py`（颜色配置区与单行颜色字段）、`gui/preview.py`（图像预览与缩放工具条）、`gui/reporting.py`（后台进度转 Qt 信号）、`gui/panels.py`（两段的输入 / 参数 / 颜色 / 输出表单与底部工具栏）、`gui/workers.py`（后台线程）、`gui/main_window.py`（主窗口、标签页切换与「文件 / 设置 / 帮助」菜单）。

---

## 文件说明

| 文件 / 目录 | 说明 |
|---|---|
| `scripts/gui.py` | 图形界面入口 |
| `scripts/_bootstrap.py` | 入口脚本的 sys.path 引导 |
| `photokit/config/` | 常量与用户参数默认值 |
| `photokit/models.py` | 数据结构定义 |
| `photokit/numerics/` | 中值滤波、滑动平均、低通、零相位滤波、梯形积分、局部极大值计数与 IRLS 稳健回归 |
| `photokit/io/` | PPD 读取、MAT 保存与读取、Excel 导出 |
| `photokit/processing/` | dF/F 预处理与分段指标算法 |
| `photokit/plotting/` | 固定版式、Figure 构造与保存 |
| `photokit/pipelines/` | 两段流程编排 |
| `photokit/gui/` | PySide6 界面 |
| `photokit/cli/` | 命令行参数解析 |
| `tests/e2e.py` | 合成数据端到端自检 |
| `examples/data/` | 两个真实 pyPhotometry 示例录制文件 |
| `docs/README.en.md` / `docs/README.fr.md` | 英文 / 法文说明 |

---

## 项目结构

```text
photokit/
├── photokit/                 主包
│   ├── config/                 常量与用户参数默认值
│   ├── models.py               数据结构定义
│   ├── numerics/               滤波、平滑、积分与稳健回归
│   ├── io/                     PPD / MAT / Excel 读写
│   ├── processing/             纯信号处理计算（预处理、分段 AUC）
│   ├── plotting/               固定版式、Figure 构造与保存
│   ├── pipelines/              两段流程编排（run_stage1 / run_stage2）
│   ├── ui/                     进度汇报协议与文件选择窗口
│   ├── gui/                    PySide6 界面（主题、控件、面板、预览、进度信号、主窗口与菜单、资源）
│   ├── cli/                    命令行参数解析
│   └── utils/                  格式化、文件发现与颜色规范化
├── scripts/
│   ├── _bootstrap.py           入口脚本的 sys.path 引导
│   ├── gui.py                  图形界面入口（显示控制台）
│   ├── launch.py               启动失败时显示对话框并记录日志
│   └── make_shortcut.py        生成桌面快捷方式
├── docs/
│   ├── README.en.md            English documentation
│   ├── README.fr.md            Documentation française
│   └── gui-preview.png         界面预览图
├── examples/
│   ├── README.md               示例数据说明
│   └── data/                   两个真实 pyPhotometry 录制文件与演示输出
├── build/                      本地打包脚本与 PyInstaller 配置
├── tests/e2e.py                端到端自检
├── selftest.py                 自检入口
├── 启动光度分析.bat             双击启动，自动选择解释器
├── requirements.txt            依赖清单
├── pyproject.toml              打包与入口点配置
└── README.md                   本文档（简体中文）
```

各层按单向依赖组织：命令行和图形界面调用管线，管线负责组合信号计算、文件读写和绘图功能；计算层不依赖文件、绘图或界面。

`logs/launcher.log` 在首次出现启动异常时生成。`build/.venv/`、`build/dist*/`、`logs/`、`examples/work/` 以及运行产生的图片与数据文件均按 `.gitignore` 排除。
