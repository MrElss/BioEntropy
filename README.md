# BioEntropy V1.0

BioEntropy analyzes multivariate measurements from clinical studies and animal experiments. It reports normal-reference Mahalanobis distance (NMD), Shannon entropy, Rényi entropy of order 2, energy distance and Hedges’ g. The Windows application supports Chinese and English.

[Download for Windows](https://github.com/MrElss/BioEntropy/releases/download/V1.0/BioEntropy_V1.0_Windows.zip) · [User guide / 使用说明](使用说明.md) · [Excel templates](templates)

## Windows

1. Extract the entire `BioEntropy_V1.0_Windows.zip` archive and open `BioEntropy_V1.0.exe`. Keep the accompanying folders beside the executable.
2. Choose the data folder and select a study or an animal dataset. Check the groups, reference, markers, visit order and analysis settings.
3. Run the analysis and open the results folder.

## Analyses

| Analysis | Results |
| --- | --- |
| Clinical studies | Visit estimates, changes from baseline, group comparisons, individual scores and joint trajectories |
| Animal experiments | Group estimates, individual scores, eligibility records and group comparisons |
| Effect sizes | Marker-specific Hedges’ g, within-model pooled estimates, six-domain summaries and cross-model forest plots |
| Cross-model Shannon entropy | Within-model entropy differences, exploratory intervals, a joint permutation test and leave-one-model-out results |

The clinical workflow accepts one set of visit and reference workbooks or separate sets for entropy and distances. With two sets, BioEntropy checks the matching records and marker values before analysis. Each study uses the same eligible participants for NMD, Shannon entropy and energy distance at a given visit.

Clinical results include a GraphPad Prism workbook. The **Plot guide** sheet links to XY ranges for group trajectories and Column ranges for individual points. Each group’s visits are consecutive. The main workbook records sample counts and statistical results.

## 中文说明

解压完整的 Windows 压缩包，打开 `BioEntropy_V1.0.exe`。在“导入数据”中选择数据文件夹，选定实验，核对分组、参照、指标和统计设置后开始计算。临床分析可分别指定熵与距离的输入表及对应的正常参照。计算完成后，打开 `GraphPad绘图数据.xlsx`，在“绘图索引”中选择折线图或散点图的数据区域。详细操作见[使用说明](使用说明.md)。

## Source and tests

Use Python 3.12 on Windows. Run these commands in the source directory.

```text
python -m pip install -r requirements.txt
python BioEntropy.py
```

To run an analysis from saved settings, supply the appropriate project file and a new output folder.

```text
python BioEntropy.py --run --project project.json --output results --language en
```

To run the tests and build the Windows executable, install the development dependencies.

```text
python -m pip install -r requirements-dev.txt
python -m ruff format --check .
python -m unittest discover -s tests -v
python -m PyInstaller BioEntropy.spec
```

The Windows distribution includes separately licensed runtime files. See the [third-party notices](THIRD_PARTY_NOTICES.md) for file names, locations and terms.

## License

BioEntropy source code is distributed under the [MIT License](LICENSE). Third-party components retain their respective licenses in the [licenses](licenses) directory.
