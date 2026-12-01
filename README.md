# photokit：光纤光度法钙信号预处理与分析

光纤光度法（fiber photometry）录制的批量分析工具。流程分两段：PPD 原始录制转成 dF/F 并汇总成 MAT，再按时间窗计算分段 AUC。

- 预处理（stage1）与分段 AUC（stage2）各一个入口，默认值只有一份。
- 所有影响结果的参数都在界面上、命令行里显式可调。
- 绘图样式（配色、透明度、线宽、标注方式、描边、标签旋转）统一固定，写在绘图层，不出现在任何界面上。
- 每次运行用到的参数写进输出文件，承担复现记录的职能。

## 一、两段流程

```text
PPD 文件 ──┐
           ├─ stage1 ─→ Figures_Preprocessing/*.png  +  BatchAnalysis_15min_Data.mat
           │                                                        │
           └────────────────────────────────────────────────────────┴─ stage2 ─→ Figures_AUC_Analysis/*.png
                                                                                  AUC_Results.xlsx
```

### 第一段：PPD → dF/F + MAT

对目录内每个 `.ppd` 文件：降采样 → 截取时长（+10 s 滤波缓冲）→ 中值滤波 → 10 Hz 低通 → GCaMP 对 Isosbestic 直线拟合 → dF/F → 滑动平均。每个文件输出一张双联图（原始信号 + dF/F），并把所有信号汇总进一个 MAT。

### 第二段：MAT → 分段 AUC + Excel

读取 MAT，按用户定义的时间窗（左闭右开）对 dF/F 积分，得到每只动物各段的 AUC（单位 `%·min`），输出逐文件 AUC 图、汇总柱状图（平均 AUC ± SEM）与一张 Excel。

## 二、目录结构

```text
photokit/
├── photokit/               主包
│   ├── config/               常量（constants）与用户参数默认值（defaults）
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
│   ├── gui.py                图形界面入口（带控制台）
│   ├── launch.py             双击启动入口（失败弹框 + 写日志）
│   └── make_shortcut.py      生成桌面快捷方式
├── 启动光度分析.bat           双击启动，自动挑解释器
├── logs/launcher.log         启动异常记录（首次出错时才生成）
├── selftest.py               自检入口
├── requirements.txt / pyproject.toml
└── README.md
```

分层依赖单向：命令行与界面调用管线，管线组合计算、读写与绘图，计算层不依赖文件、绘图和界面。

## 三、安装

需要 Python 3.10 以上：

```bash
python -m pip install -r requirements.txt
```

图形界面额外需要 PySide6（只用到 QtCore / QtGui / QtWidgets，装 Essentials 即可）：

```bash
python -m pip install "PySide6-Essentials>=6.6,<6.12" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 本机 `D:\Non_C_Drive_Software\Anaconda\python.exe` 已装齐全部依赖，可直接用这个解释器替换下面命令里的 `python`。

装成本地包后还能用 `photokit` 命令：

```bash
python -m pip install -e .
```

## 四、快速开始

### 0. 双击启动（最省事）

装好依赖后，**双击项目根目录的 `启动光度分析.bat`** 就能开界面，不用敲命令。

想放到桌面：运行一次下面的命令，会在桌面生成带图标的「光纤光度分析」快捷方式（重复运行等于刷新，`--where both` 可同时在开始菜单放一个）：

```bash
python scripts/make_shortcut.py
```

两个入口都不用管解释器：脚本会依次在 `PHOTOKIT_PYTHON` 环境变量、Anaconda / Miniconda 常规位置、最后是 `PATH` 里找一个**能 `import PySide6`** 的 `pythonw.exe`。所以机器上装了好几个 Python 也不会挑错。

万一界面打不开，先看 `logs/launcher.log`——缺依赖、启动异常都会记在里面，同时会弹一个说明对话框（不会静默失败）。

### 1. 图形界面（推荐）

![界面预览](docs/gui-preview.png)

```bash
python scripts/gui.py    # 带控制台，方便看报错
python -m photokit gui   # 等价
photokit-gui             # pip install -e . 之后可用
```

界面分「预处理」「分段 AUC」两个标签页，每页都是「选数据 → 设参数 → 运行」三段：

- **预处理**：选择含 `.ppd` 的文件夹（可直接把文件夹拖进输入框），确认时长与滤波参数，点击「开始预处理」。完成后「下一步：分段 AUC →」直接跳到第二段，生成的 MAT 会自动填入。
- **分段 AUC**：选择 MAT，在表格里编辑时间段（开始秒 / 结束秒 / 段名，可增删行），点击「开始分析」。预览下拉框的最后一项是汇总柱状图。
- 参数会自动记住，下次打开沿用上次的设置；运行中可以随时取消，已完成的文件会保留。
- 快捷键：`F5` / `Ctrl+Enter` 运行当前段，`Ctrl+O` 选输入，`Ctrl+1` / `Ctrl+2` 切标签页，`Ctrl+L` 清空日志，`Insert` 在时间段表格里加一行。

### 2. 命令行

第一段：

```bash
# 弹窗选目录
python -m photokit stage1

# 指定目录，输出 EPS
python -m photokit stage1 --input-dir "D:\data\mouse01" --figure-format eps

# 自定义输出 MAT 与平滑点数
python -m photokit stage1 --input-dir data --smooth-span 30 --output-mat result/Batch.mat
```

第二段：

```bash
# 使用默认三段
python -m photokit stage2 --mat-file "D:\data\BatchAnalysis_15min_Data.mat"

# 自定义两段，段名即 Excel 列头
python -m photokit stage2 --mat-file data.mat --segment 0,120 --segment 120,300 \
    --name baseline --name stim

# 不保存汇总图
python -m photokit stage2 --mat-file data.mat --no-summary
```

`scripts/gui.py`、`python -m photokit <子命令>` 都是入口；`--help` 可以看每个参数的说明与示例。

### 3. 试用示例数据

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
| 保存参数 | 开 | 复选框 | `--save-params` / `--no-save-params` |
| MAT 输出路径 | 自动命名 | 路径框 | `--output-mat` |

要点：

- **平滑点数**偶数会自动减 1（10 实际是 9 点），保持窗口以当前样本为中心；`0` 表示不平滑。
- **降采样因子**决定滤波前的采样率：`原始采样率 / N` 必须大于 20 Hz，否则 10 Hz 低通会因超过奈奎斯特频率报错。
- **对照拟合**：`ols` 为普通最小二乘；`irls` 用 Tukey bisquare 稳健回归，压低神经事件对应的离群点对斜率的拉扯。
- **固定滤波参数**：中值滤波 20 阶（偶数窗，边缘截断）、10 Hz 二阶低通、截取时长时额外多取 10 s 缓冲。这些值写在 `photokit/config/constants.py`，不开放调节。
- **MAT 输出路径**留空时按分析时长自动命名（`BatchAnalysis_15min_Data.mat`）；填相对路径时以输入目录为基准。

### 第二段（stage2）

| 参数 | 默认值 | GUI | 命令行 |
|---|---|---|---|
| 输入 MAT | 必填 | 路径框 / 拖放 | `--mat-file` |
| 时间段 | `0-300 / 300-600 / 600-900` | 分段编辑器 | `--segment START,END`（可重复） |
| 段名 | `0-5min / 5-10min / 10-15min` | 分段编辑器 | `--name`（可重复） |
| Excel 路径 | `AUC_Results.xlsx` | 路径框 | `--excel-path` |
| 图片格式 | `png` | 下拉框 | `--figure-format` |
| 汇总柱状图 | 保存 | 复选框 | `--no-summary` |

要点：

- 区间左闭右开：`0,300` 统计 `[0, 300)` 秒。
- 段名直接作为 Excel 列头，没有额外的表头覆盖参数。
- 省略 `--name` 时按时间窗自动命名（`0-5min`、`0-90s` 之类）。
- 汇总图与单图横轴统一自适应：末段结束 + 10 s。

## 六、输出与复现记录

第一段在输入目录生成：

```text
Figures_Preprocessing\<文件名>_Preprocess.png
BatchAnalysis_15min_Data.mat
```

第二段在 MAT 同目录生成：

```text
Figures_AUC_Analysis\<文件名>_AUC.png
Figures_AUC_Analysis\AUC_Summary.png
AUC_Results.xlsx
```

- MAT 的 `params` 字段记录时长、降采样、平滑、拟合方法、图片格式与输出路径；`--no-save-params` 可关闭。
- Excel 的第二张表 `Params` 记录 MAT 路径、分段、段名、Excel 路径、图片格式与汇总图开关。
- 这些字段只用于复现记录，读取方不依赖它们；早期版本输出的 MAT 也能直接用于第二段。

## 七、自检

```bash
python selftest.py            # 临时目录中跑完两段，结束后清理
python selftest.py --keep     # 保留输出，便于看图片
```

自检会合成两个 PPD，覆盖：滤波与平滑函数边界、PPD 读写、默认/自定义参数、输出路径规则、MAT `params`、Excel 表头与数值、AUC 与重新积分的一致性、汇总图与参数表。

## 八、二次开发

```python
from photokit import run_stage1, run_stage2

result = run_stage1(input_dir=r"D:\data\mouse01", total_minutes=15)
result = run_stage2(mat_file=result["mat_file"], segments=[(0, 300), (300, 600)])
```

- 所有参数都是显式关键字参数，默认值见 `photokit/config/defaults.py`。
- 传入 `reporter`（实现 `ProgressReporter` 协议）可把进度接到自己的界面；传入 `cancel_event`（`threading.Event`）可中止，已完成的部分会保存。
- 绘图层提供 `build_preprocessing_figure`、`build_auc_figure`、`build_summary_figure`，返回未保存的 `Figure`，可直接嵌入任何界面框架。
- 换绘图风格只改 `photokit/plotting/` 里的模块级常量，不要往函数签名里加样式参数。
- 界面结构：`gui/theme.py`（配色、尺寸常量与 QSS）、`gui/widgets.py`（面板 / 路径框 / 分段表格 / 日志）、`gui/panels.py`（两段表单与底部工具条）、`gui/workers.py`（后台线程）。

## 九、文件说明

| 文件 / 目录 | 作用 |
|---|---|
| `scripts/gui.py` | 图形界面入口 |
| `scripts/_bootstrap.py` | 入口脚本的 sys.path 引导 |
| `photokit/config/` | 常量与用户参数默认值 |
| `photokit/models.py` | 数据结构定义 |
| `photokit/numerics/` | 中值滤波、滑动平均、低通、零相位滤波、梯形积分与 IRLS 稳健回归 |
| `photokit/io/` | PPD 读取、MAT 保存/读取、Excel 导出 |
| `photokit/processing/` | dF/F 预处理与分段 AUC 算法 |
| `photokit/plotting/` | 统一样式、Figure 构造与保存 |
| `photokit/pipelines/` | 两段流程编排 |
| `photokit/gui/` | PySide6 界面 |
| `photokit/cli/` | 命令行参数解析 |
| `tests/e2e.py` | 合成数据端到端自检 |
| `examples/data/` | 两个真实 pyPhotometry 示例录制文件 |
