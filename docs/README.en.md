<h1 align="center">photokit: Fiber Photometry Calcium Signal Preprocessing and Analysis</h1>

<p align="center">Current version: 0.2.2</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="python">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/analysis-numpy%20%7C%20scipy-013243?logo=numpy&logoColor=white" alt="numpy">
  <img src="https://img.shields.io/badge/output-PNG%20%7C%20MAT%20%7C%20XLSX-brightgreen" alt="output">
  <a href="https://github.com/the-shop/mitnc/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red.svg" alt="License: MITNC-1.0"></a>
</p>

<p align="center">
  <b>English</b> ·
  <a href="../README.md">简体中文</a> ·
  <a href="README.fr.md">Français</a>
</p>

photokit analyses fiber photometry recordings in batches. The pipeline has two stages: first PPD raw recordings are converted to dF/F and collected into a MAT file, then per-segment AUC, mean, peak and peak count are computed over time windows.

- Preprocessing (stage1) and segment-metric analysis (stage2) are separate entry points with centrally maintained defaults.
- Every parameter that affects the results can be set explicitly, in the GUI or on the command line.
- Curve and AUC-metric colours are edited in the "Colors" panel on the right of the GUI: preset palettes, a colour wheel and manual entry; changes apply to the preview immediately. Line widths, font sizes and annotation positions remain fixed in the plotting layer and are not exposed in the GUI.
- The parameters of every run are written into the output files, so analyses can be reproduced.

---

## Two-stage workflow

```text
PPD files ──┐
            ├─ stage1 ─→ Figures_Preprocessing/*.png  +  BatchAnalysis_15min_Data.mat
            │                                                        │
            └────────────────────────────────────────────────────────┴─ stage2 ─→ Figures_AUC_Analysis/*.png
                                                                                   AUC_Results.xlsx
```

### Stage 1: PPD → dF/F + MAT

Each input `.ppd` file goes through downsampling, cropping to the requested duration (10 s extra kept for filtering), median filtering, 10 Hz low-pass filtering, a linear fit between the GCaMP and isosbestic signals, dF/F computation and moving-average smoothing. The input can be several selected files, one folder, or a mixture of both; a folder contributes only its top-level `.ppd` files, without recursion. Each file yields a two-panel figure with the raw signal and the dF/F trace, and all signals are collected into a single MAT file.

### Stage 2: MAT → segment metrics + Excel

The MAT file is read and the metrics of each animal are computed per time window (left-closed, right-open):

- **AUC**: definite integral of dF/F over time, in `%·min`.
- **Mean**: arithmetic mean of dF/F inside the window, in `%`.
- **Peak**: maximum dF/F inside the window (NaN values are ignored; empty when all values are NaN), in `%`.
- **Peak count**: number of peaks whose value is not below the threshold inside the window, counted only when a threshold is given. A peak is a local maximum strictly above both neighbours; the first and last samples are excluded and a plateau counts as one peak.

The output consists of one AUC figure per file plus an Excel workbook, with one worksheet per metric.

---

## Installation

Python 3.10 or newer is required:

```bash
python -m pip install -r requirements.txt
```

`requirements.txt` already includes `PySide6-Essentials>=6.6,<6.12` for the GUI (only QtCore, QtGui and QtWidgets are used), so nothing extra has to be installed. To install the GUI dependency separately:

```bash
python -m pip install "PySide6-Essentials>=6.6,<6.12" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> Replace `python` with any interpreter that has all dependencies installed (for example the `python.exe` of a Python environment, or `py -3.11`).

Installing the project as a local package also provides the `photokit` command:

```bash
python -m pip install -e .
```

---

## Quick start

### Double-click launch

Once the dependencies are installed, double-click `启动光度分析.bat` in the project root to open the GUI; no command has to be typed.

To create a desktop shortcut, run the command below. The script creates a "光纤光度分析" shortcut with an icon and updates it when run again; `--where both` also adds a Start-menu shortcut:

```bash
python scripts/make_shortcut.py
```

The batch file and the shortcut script share one dependency check (importing `PySide6.QtGui`, `numpy`, `scipy`, `matplotlib`, `openpyxl`) and probe the installations registered with the `py` launcher: `启动光度分析.bat` checks the `PHOTOKIT_PYTHON` environment variable, the usual Anaconda / Miniconda installation paths, the `py` launcher and `PATH` in that order, selects a `pythonw.exe` with all dependencies, and falls back to the `photokit-gui.exe` next to it when none qualifies; `scripts/make_shortcut.py` also accepts `--python` to name an interpreter and reports an error if none is found. Multiple Python environments therefore need no manual configuration; without dependencies the batch file falls back to the bundled executable.

If the interface does not start, check `logs/launcher.log`: missing dependencies and startup errors are recorded there and shown in an explanatory dialog, so the program never exits silently.

### Graphical interface (recommended)

![GUI preview](gui-preview.png)

```bash
python scripts/gui.py    # keeps a console, useful for error messages
python -m photokit gui   # equivalent
photokit-gui             # available after installing the local package
```

The interface has two tabs, "Preprocessing" and "Segment AUC", each organised as "input → parameters → output", with input and output in separate panels.

- **Preprocessing**: add several `.ppd` files with "Add files…", a whole folder with "Add folder…", or drag files and folders in. The list below the path box shows file name, directory and size, and entries can be removed one by one or cleared at once. Set the analysis duration and filtering parameters, then click "Start preprocessing". When it finishes, click "Next: segment AUC →" to switch to the second stage; the generated MAT file is filled in automatically.
- **Segment AUC**: choose a MAT file; the recording names and durations it contains are listed under the input panel. Edit the segments (start second, end second and name) in the table, adding or deleting rows. The "Analysis parameters" panel below the table holds "show mean", "show peak" and "peak count (≥ threshold)"; the "Output" panel sets the Excel path and the figure directory, plus the figure format and whether metrics are annotated on the figures. After "Start analysis", the "Results" table on the right lists AUC, mean, peak and peak count per segment for every file and can be copied or exported to CSV; the Excel workbook stores the same values.
- **Mean / peak display**: both check boxes are checked by default, matching the previous behaviour. Changing either check box redraws the preview immediately with the current settings, without re-running; the next exported figures follow the same setting. Turning peaks off also hides the peak-count annotation; the values in Excel and in the results table are not affected.
- **Files with the same name**: when identically named `.ppd` files appear in different folders, results and figure names get the parent folder as a prefix (e.g. `mouse-A_same.ppd`) so that figures do not overwrite each other and the results remain distinguishable; unique names are kept unchanged.
- **Output locations**: the MAT, Excel and figure directories are set independently and may be left empty. The output base directory is resolved in this priority: an explicitly filled output directory (MAT directory in stage one, Excel directory in stage two) > the data directory (folder of the first input file in stage one, MAT directory in stage two) > the output directory of the previous run. Empty outputs and relative paths are resolved against this base, and missing directories are created.
- **Overwrite confirmation**: if same-named outputs already exist in the data file or the figure directory, the contents about to be overwritten are listed and confirmation is requested before the run.
- **Figure annotations**: by default every segment is annotated with `AUC`, `mean` and `peak`, plus `n` when peak counting is enabled, e.g. `n=48 (≥2%)`; segments narrower than 15 % of the canvas show AUC and peak only. Disabling "annotate metrics" restores AUC-only annotation; "show mean" and "show peak" control their own annotation; changes to "annotate metrics" or either display switch redraw the preview immediately with the current check states. Exported figures match the preview.
- **Preview zoom**: when a single-file AUC figure is previewed, a zoom bar appears below it. The "zoom" slider sets the time span shown on the x axis, from the full axis at the far left to 1/50 of the length at the far right; the "position" slider pans the window; "reset" restores the full axis. A readout on the right shows the start, end and width of the current window. Zoom affects the preview only; saved figures always show the full axis. The per-file dF/F figures of stage one have the same bar, and the two stacked panels (raw signal and dF/F) zoom together.
- Parameters are saved automatically and reused on the next start. Cancellation is cooperative: checkpoints run after reading a file, after preprocessing and before writing, so a cancelled run writes no partial data and leaves no orphan figures, while results of finished files are kept (it is neither limited to between files nor an immediate interrupt at any moment).
- Shortcuts: `F5` / `Ctrl+Enter` run the current stage, `Ctrl+O` adds inputs for the current stage, `Ctrl+1` / `Ctrl+2` switch tabs, `Ctrl+L` clears the log, `Insert` adds a row to the segment table, `Delete` removes the selected file from the input list.

### Command line

Stage one:

```bash
# choose a directory in a dialog
python -m photokit stage1

# explicit input directory, EPS output
python -m photokit stage1 --input-dir "D:\data\mouse01" --figure-format eps

# mix files and folders (--input-file is repeatable)
python -m photokit stage1 --input-file "D:\data\a.ppd" --input-file "D:\data\mouse02"

# custom MAT path, figure directory and smoothing span
python -m photokit stage1 --input-dir data --smooth-span 30 \
    --output-mat result/BatchAnalysis.mat --figure-dir result/figures
```

Stage two:

```bash
# the three default segments
python -m photokit stage2 --mat-file "D:\data\BatchAnalysis_15min_Data.mat"

# two custom segments, names used as Excel column names
python -m photokit stage2 --mat-file data.mat --segment 0,120 --segment 120,300 \
    --name baseline --name stim

# count peaks at or above 2% in every segment
python -m photokit stage2 --mat-file data.mat --peak-threshold 2

# custom figure directory
python -m photokit stage2 --mat-file data.mat --figure-dir results/figures

# annotate AUC only, without mean, peak and peak count
python -m photokit stage2 --mat-file data.mat --no-annotate
```

Both `scripts/gui.py` and `python -m photokit <subcommand>` are valid entry points; `--help` on any subcommand lists its parameters and examples.

### Sample data

```bash
mkdir examples\work
copy examples\data\*.ppd examples\work\
python -m photokit stage1 --input-dir examples/work
python -m photokit stage2 --mat-file examples/work/BatchAnalysis_15min_Data.mat
```

See [`examples/README.md`](../examples/README.md) for the file list and the data source.

---

## Parameters

### Stage 1 (stage1)

| Parameter | Default | GUI | Command line |
|---|---|---|---|
| Input | required | multi-select files/folders + drag and drop + list | `--input-dir` / `--input-file` (repeatable) |
| Duration | 15 min | spin box | `--total-minutes` |
| Downsampling factor | 5 | spin box | `--combine-every-n` |
| Smoothing span | 10 | spin box | `--smooth-span` |
| Reference fit | `ols` | combo box | `--fit-method {ols,irls}` |
| Figure format | `png` | combo box | `--figure-format {png,eps,both}` |
| Save parameters | on | check box | `--save-params` / `--no-save-params` |
| MAT output directory | automatic name | directory box | `--output-mat` (full file path) |
| Figure output directory | automatic | path box | `--figure-dir` |

Notes:

- **Input**: several files, one folder or a mixture of both can be selected at once. A folder contributes only its top-level `.ppd` files, no subdirectories; duplicate paths are removed. Identically named files from different folders get their parent folder as a prefix (e.g. `mouse-A_same.ppd`), and figure names, the MAT file and the file names in Excel use that display name.
- **Smoothing span**: an even value is reduced by one, so 10 means 9 samples are actually used, keeping the window centred on the current sample; `0` disables smoothing.
- **Downsampling factor**: it determines the sampling rate before filtering. `original rate / N` must exceed 20 Hz, otherwise the 10 Hz low-pass filter would exceed the Nyquist frequency and raise an error.
- **Reference fit**: `ols` is ordinary least squares; `irls` uses Tukey bisquare robust regression, which reduces the influence of outliers caused by neural events on the fitted slope.
- **Fixed filter parameters**: median filter order 20 (even window, edge-truncated), 10 Hz second-order low-pass filter, and a 10 s buffer kept when cropping. These are defined in `photokit/config/constants.py` and exposed neither in the GUI nor on the command line.
- **MAT output directory**: the GUI selects a directory only, and the file name is derived from the duration, e.g. `BatchAnalysis_15min_Data.mat`. When empty, the output base directory is used; relative directories are resolved against it as well. Base priority: an explicitly filled MAT directory > the folder of the first input file > the output directory of the previous run (an explicitly filled MAT directory becomes the base for figures). The command-line `--output-mat` still accepts a full file path.
- **Figure output directory**: when empty, `Figures_Preprocessing` under the output base directory is used; relative paths are resolved against that base as well. Missing directories are created.

### Stage 2 (stage2)

| Parameter | Default | GUI | Command line |
|---|---|---|---|
| Input MAT | required | path box / drag and drop | `--mat-file` |
| Segments | `0-300 / 300-600 / 600-900` | segment editor | `--segment START,END` (repeatable) |
| Segment names | `0-5min / 5-10min / 10-15min` | segment editor | `--name` (repeatable) |
| Excel output directory | next to the MAT file | directory box | `--excel-path` (full file path) |
| Figure output directory | automatic | path box | `--figure-dir` |
| Figure format | `png` | combo box | `--figure-format` |
| Annotate metrics | on | check box | `--no-annotate` |
| Show mean | on | check box | `--show-mean` / `--no-show-mean` |
| Show peak | on | check box | `--show-peak` / `--no-show-peak` |
| Peak threshold | not counted | check box + spin box | `--peak-threshold Y` |

Notes:

- Intervals are left-closed and right-open: `0,300` covers `[0, 300)` seconds.
- **Output paths**: in the GUI the Excel file is a directory choice with the fixed name `AUC_Results.xlsx`, written in the output base directory when empty. An empty figure directory means `Figures_AUC_Analysis` under the output base directory. Base priority: an explicitly filled Excel directory > the MAT directory > the output directory of the previous run (an explicitly filled Excel directory becomes the base for figures). Relative directories are resolved against that base, and missing directories are created. The command-line `--excel-path` still accepts a full file path.
- Segment names are used directly as Excel column names; there is no separate header override.
- Without `--name`, names are generated from the windows, e.g. `0-5min`, `0-90s`.
- The x range of the segment figures adapts to the data, with 10 s added after the end of the last segment.
- The peak threshold is in dF/F (%), compared with "greater than or equal": a peak exactly at the threshold counts. A peak is a local maximum strictly above both neighbours; the first and last samples are excluded and a plateau counts as one peak. Omitting `--peak-threshold` or clearing the check box skips this metric.
- When a window contains no samples, AUC, mean, peak and peak count of that segment are empty cells rather than 0.
- Segment figures are annotated with AUC, mean and peak by default, plus peak count when a threshold is given; segments narrower than 15 % of the canvas drop mean and peak count and keep AUC and peak. `--no-annotate` removes all added annotations; `--no-show-mean` / `--no-show-peak` disable one metric each, and disabling peaks also hides the peak-count annotation.

---

## Outputs and reproducibility record

Stage one writes into the output base directory by default (explicit > folder of the first input file > previous output directory; without an explicit entry it is the folder of the first input file):

```text
Figures_Preprocessing\<file name>_Preprocess.png
BatchAnalysis_15min_Data.mat
```

Stage two writes next to the MAT file by default (output base directory: explicit > MAT directory > previous output directory):

```text
Figures_AUC_Analysis\<file name>_AUC.png
AUC_Results.xlsx
```

- The figure directory of either stage can be set separately; all figures then go there while the data files (MAT / Excel) still follow their own path settings.
- The `params` field of the MAT file records duration (`total_minutes`), downsampling (`combine_every_n`), smoothing (`smooth_span`), fit method (`fit_method`), figure format (`figure_formats`), input file list (`input_files`), input directory (`input_dir`), output MAT (`output_mat`), figure directory (`figure_dir`), save switch (`save_params`) and curve colours (`curve_colors`); `--no-save-params` disables it.
- The Excel workbook has one sheet per metric: `Sheet1` holds AUC (same column layout as earlier versions), followed by `Mean`, `Peak`, `PeakCount` when a threshold is given, and `Params`. The data sheets share one layout: file name in the first column, segment names in the others.
- The `Params` sheet records the MAT path (`mat_file`), segments (`segments`), segment names (`segment_names`), Excel path (`excel_path`), figure format (`figure_formats`), figure directory (`figure_dir`), peak threshold (`peak_threshold`, recorded as "not counted" when disabled), annotation switch (`annotate_metrics`), mean/peak display switches (`show_mean` / `show_peak`) and curve, metric and fill colours (`curve_colors` / `metric_colors` / `fill_colors`).
- Single-file AUC figures and the preview share one constructor and the same annotations; the results table in the GUI and the Excel workbook use the same in-memory matrices, so the values are identical.
- These fields serve reproducibility only; reading a file never depends on them, and MAT files written by earlier versions can be used directly in stage two.

---

## Self-test

```bash
python selftest.py            # run both stages in a temporary directory, cleaned up afterwards
python selftest.py --keep     # keep the output files for inspection
```

The self-test generates two synthetic PPD files and covers boundary cases of the filtering and smoothing functions, PPD reading and writing, default and custom parameters, output path rules, mixed file and folder input, same-name disambiguation, custom figure directories, MAT `params`, Excel headers and values, the consistency of AUC / mean / peak / peak count with independent computations, and the parameter sheet.

---

## Extending and library use

```python
from photokit import run_stage1, run_stage2

result = run_stage1(input_dir=r"D:\data\mouse01", total_minutes=15)
# or mix files and folders and set the figure directory
result = run_stage1(
    input_files=[r"D:\data\a.ppd", r"D:\data\mouse02"],
    figure_dir=r"D:\results\figures",
)
result = run_stage2(
    mat_file=result["mat_file"],
    segments=[(0, 300), (300, 600)],
    figure_dir=r"D:\results\auc_figures",
    peak_threshold=2.0,   # omit or None to skip peak counting
)
result["auc"], result["mean"], result["peak"], result["peak_count"]
```

- All parameters are explicit keyword arguments; the defaults live in `photokit/config/defaults.py`.
- `input_dir` and `input_files` of `run_stage1` can be combined: the first adds one directory source, the second adds files or directories repeatedly. Both are expanded, deduplicated and sorted by top-level file name.
- An empty `figure_dir` falls back to `Figures_Preprocessing` / `Figures_AUC_Analysis` under the base directory; relative paths are resolved against it and directories are created automatically.
- `auc`, `mean` and `peak` returned by `run_stage2` are `(files, segments)` matrices; `peak_count` is always present and is `None` when `peak_threshold` is omitted (or `None`).
- Pass `reporter` (implementing the `ProgressReporter` protocol) to route progress into a custom interface, or `cancel_event` (a `threading.Event`) for cooperative cancellation: checkpoints run after reading a file, after preprocessing and before writing, so no partial data or orphan figures are written while results of finished files are kept.
- The plotting layer exposes `build_preprocessing_figure(filename, trace, total_minutes, curve_colors=None)` (only `curve_colors` is optional; returns an unsaved `Figure`) and `build_auc_figure(filename, time_seconds, dff, segments, ..., curve_colors=None, metric_colors=None, fill_colors=None)` (returns `(per-segment AUC array, Figure)`); `plot_preprocessing_figure` / `plot_auc_figure` save them and return figure paths (the AUC variant also returns the AUC array), using the palette in `photokit/config/defaults.py` when colours are omitted.
- Line width, font size and annotation positions are module-level constants in `photokit/plotting/`; colours are user-visible parameters with defaults in `photokit/config/defaults.py`.
- GUI layout: `gui/theme.py` (palette, size constants and QSS), `gui/widgets.py` (panels, path boxes, input list, recording list, segment table and log), `gui/colors.py` (colour panel and single-line colour fields), `gui/preview.py` (figure preview and zoom bar), `gui/reporting.py` (background progress as Qt signals), `gui/panels.py` (input / parameter / colour / output forms and bottom toolbar of both stages), `gui/workers.py` (background threads), `gui/main_window.py` (main window, tab switching and the File / Settings / Help menus).

---

## Files

| File / directory | Purpose |
|---|---|
| `scripts/gui.py` | GUI entry point |
| `scripts/_bootstrap.py` | `sys.path` bootstrap for the entry scripts |
| `photokit/config/` | Constants and user-parameter defaults |
| `photokit/models.py` | Data structures |
| `photokit/numerics/` | Median filter, moving average, low-pass, zero-phase filtering, trapezoidal integration, local-maximum counting and IRLS robust regression |
| `photokit/io/` | PPD reading, MAT writing and reading, Excel export |
| `photokit/processing/` | dF/F preprocessing and segment-metric algorithms |
| `photokit/plotting/` | Fixed layouts, figure construction and saving |
| `photokit/pipelines/` | Two-stage orchestration |
| `photokit/gui/` | PySide6 interface |
| `photokit/cli/` | Command-line argument parsing |
| `tests/e2e.py` | End-to-end self-test on synthetic data |
| `examples/data/` | Two real pyPhotometry sample recordings |
| `docs/README.en.md` / `docs/README.fr.md` | English / French documentation |

---

## Project structure

```text
photokit/
├── photokit/                 main package
│   ├── config/                 constants and user-parameter defaults
│   ├── models.py               data structures
│   ├── numerics/               filtering, smoothing, integration, robust regression
│   ├── io/                     PPD / MAT / Excel reading and writing
│   ├── processing/             pure signal computation (preprocessing, segment AUC)
│   ├── plotting/               fixed layouts, figure construction and saving
│   ├── pipelines/              two-stage orchestration (run_stage1 / run_stage2)
│   ├── ui/                     progress protocol and file dialogs
│   ├── gui/                    PySide6 interface (theme, widgets, panels, preview, progress signals, main window and menus, assets)
│   ├── cli/                    command-line argument parsing
│   └── utils/                  formatting, file discovery, colour normalisation
├── scripts/
│   ├── _bootstrap.py           sys.path bootstrap for the entry scripts
│   ├── gui.py                  GUI entry point (keeps a console)
│   ├── launch.py               dialog and log on startup failure
│   └── make_shortcut.py        creates the desktop shortcut
├── docs/
│   ├── README.en.md            English documentation
│   ├── README.fr.md            documentation française
│   └── gui-preview.png         interface preview
├── examples/
│   ├── README.md               sample data description
│   └── data/                   two real pyPhotometry recordings and demo outputs
├── build/                      local packaging script and PyInstaller configuration
├── tests/e2e.py                end-to-end self-test
├── selftest.py                 self-test entry point
├── 启动光度分析.bat              double-click launcher, picks the interpreter
├── requirements.txt            dependencies
├── pyproject.toml              packaging and entry points
└── README.md                   this document (简体中文)
```

The layers depend on each other in one direction only: the CLI and the GUI call the pipelines, which combine signal computation, file I/O and plotting; the computation layer depends on no file, figure or interface code.

`logs/launcher.log` is created the first time a startup error occurs. `build/.venv/`, `build/dist*/`, `logs/`, `examples/work/` and the generated figures and data files are excluded by `.gitignore`.
