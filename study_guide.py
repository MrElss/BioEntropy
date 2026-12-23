data_zh = """导入数据
1. 在“导入数据”点“选择数据文件夹”，选择存放本次数据的最外层文件夹。软件会查找子文件夹里的 Excel。需要单独计算一个临床库时，也可以直接选该库的上层目录，例如 105。
2. 点击一套动物数据，或点击临床库名。多个库一起运行请点“全部分别计算”。合库使用已经准备好的合库表。动物表有多个版本时，一次只用所选版本。
3. 核对组别、方法、检验次数和结果位置。点“下一步选指标”，逐页确认所选指标和模型组或临床分期，再点“确认并计算”。临床可先点“仅核对输入”。完成后可点“再选一套数据”。
临床双套表放在同一库的 02_ 和 03_ 两个子目录。02_ 用于熵，03_ 用于距离。每个子目录含各访视表和对应的 Normal.xlsx。单套表可把分周表和一份 Normal.xlsx 放在同一目录。文件有更新时，请重新选择文件夹。
单个 Excel、自定义访视、指定对数底数或舍入位数、其他校准方式、效应量及跨模型熵差请使用“更多功能”。
手动设置临床联合分析
选取一个或多个数据库。每库分别指定熵侧与距离侧分周表、对应的 Normal 和对照组。只有一套数据时选择共用。各周用数据库名-0W.xlsx、数据库名-6W.xlsx 等命名，或指定访视顺序。分周表含真实受试者编号、组别和指标。合库保留试验来源。每份 Normal 保留编号。
每库指标默认全选。核对每页实际指标和双盲期末次访视。选全周期时全程按初始组别做组间检验。使用输入值，按前缀核对 ln、log10、log2。舍入核对须提供实际小数位数。查看输入核查表定位单侧缺失或不对应的值。
临床结果导入 GraphPad Prism
每次完成临床计算，结果目录会自动生成 GraphPad绘图数据.xlsx。打开“绘图索引”，点击数据库及指标对应的范围，按 Ctrl+C 复制，在 Prism 的首个数据格按 Ctrl+V 粘贴。XY 表的第一列是访视，每组一列 Y。Column 表是患者散点，每组各次访视连续排列。组内同一行对应同一位患者，空白为该次未纳入。跨组行号各自独立。图中对齐值在 A 模式为显示指数，在 B 模式为相对基线变化。组结果、逐周轨迹、患者散点均按数据库、初始组别、访视顺序排列。
动物实验
每个模型一份 Excel。前两列 Group、Sample ID，此后每列一个指标，每只动物一行。确认治疗组、比较组、正常组后开始分析，在弹窗中选择综合指标及模型组。若需三模型一并校正，请同时载入三个模型。橙色为覆盖率提醒。勾选时各组完整记录数同步更新。
Hedges’ g 和跨模型 Shannon
G 值选择含 1 至 4 部分的输入目录，核对方向、合并名单和第 4 部分的动物面板。六领域分析使用已核实动物编号对应关系的数据。跨模型熵差选择带编号的动物总表。相同文件在本次会话中共享最近确认的指标。"""

data_en = """Data import
1. In Import data, click Choose data folder and select the outer folder. For one clinical study, you can also select its folder, such as 105.
2. Select one animal set or click a study name. Run all separately keeps studies separate. A pooled study uses its supplied workbooks. Only one animal version is loaded at a time.
3. Check the groups, method, test and output location. Click Choose markers. Review every tab, including the disease controls or phase settings, and click Confirm and run. For clinical inputs you can also choose Verify only. Use Another set to return to the same folder after analysis.
For paired clinical inputs, put the entropy files in 02_ and the distance files in 03_ under each study. Both folders need the visit workbooks and their own Normal.xlsx. For shared inputs, put all visits and one Normal.xlsx in one folder. Choose the folder again after edits.
Use More tools for individual workbooks, custom visits, log bases, rounding precision, other calibration settings, effect sizes and cross-model entropy.
Manual clinical setup
Select one or more studies. Specify both sets of visits and Normal files, or use the shared input option. Choose the control for each study. Use Study-0W.xlsx, Study-6W.xlsx, etc., or specify visit order. Include subject ID, arm and measurements. Keep source trial in combined data and IDs in each Normal table.
Check each study tab, the selected panel and transition visit. All markers are selected initially. All visits means no transition. Values are used as supplied. Use ln, log10 or log2 prefixes and specify known rounding precision. Review mismatches in the input audit.
Clinical plots in GraphPad Prism
Each completed clinical run includes GraphPad plot data.xlsx. In Plot guide click the relevant range, copy and paste into the first data cell in Prism. XY uses a visit column and one Y per group. Column uses consecutive visits within each arm, one row per participant within that arm, with blanks for missing or ineligible visits. Rows in different arms are independent. Aligned plots show the display index in A and change from baseline in B. Group results, Trajectories and Patient points are sorted by study, initial group and visit.
Animals
Use one workbook per model with Group and Sample ID first. Keep each animal on one row. Confirm treatment, comparator and Normal, then select markers and disease control. Load all three models for joint adjustment. Amber flags coverage. Complete counts update with your choices.
Hedges’ g and cross-model Shannon
Select the folder with sections 1 to 4 for g. Review directions, pooling and section 4 panels. Six domains require verified animal links. Cross-model Shannon uses the animal workbooks with IDs. Panels for identical files are shared within this session."""

method_zh = """临床
A 模式按各库基线共同个体校准。B 模式可按共同 Normal 或指定库基线统一校准。各指标的标准化均值、标准差及熵估计的核带宽在各访视间保持固定。距离以距离侧 Normal 为参照。同组同周三个指标使用共同患者。主要比较为相对各自基线的组值变化之差，各来源试验内整名患者置换。延长期在各组内按分期周与随访逐一配对，患者内交换两次记录。例如，两组、三个指标且双盲期和延长期各有四次随访时，双盲期的 12 项组间检验和延长期的 24 项组内检验分别进行 Holm 校正。全周期 24 项组间比较、分别配对、全程固定及合库固定试验占比另列核查。原值另列。
动物
正常组完整动物建立距离参照，另用中位数补齐正常参照复核。各组共同动物用于马氏距离、Shannon 熵及能量距离。Shannon 散点为动物信息分数，组内均值为组熵。三模型同时纳入时，治疗对比较组共 9 项，两组各对模型共 18 项，另列 27 项统一校正。模型与正常组仅对熵另作检验。跨模型熵差为比较组减治疗组，等权、保留方向的总体置换检验，逐一删除模型核查。
G 值
各单项用实测动物。Part 2 对预选关键指标等权平均，另逐项删除。六领域先在领域内等权，再各占 1/6。每次重抽整只动物，20,000 次中至少 19,800 次有效且失败原因明确才展示探索性区间。六领域按缺失模式分层全枚举，三个合并 G 与十八个领域 g 分别做 Holm 校正。Part 3 和 4 的随机效应采用修正 HK 区间和双侧 P，七项统一 BH 校正。
Shannon 数值复核
临床每核 1,024 和 2,048 点，动物每核 16,384 和 65,536 点。标准检验 9,999 次，跨模型熵差 19,999 次，快速预览 999 次。两档使用同一置换序列。跨越 0.05 时按临界结果解读。"""

method_en = """Clinical
A uses complete baseline records per study. B uses a common Normal or a designated complete baseline. Entropy scaling and bandwidth are fixed. Distances use the distance-side Normal. All measures share eligible participants per visit. Compare changes in group estimates by permuting patient trajectories within trial. After transition, swap matched visits within participant and arm. For two arms, three measures and four follow-ups in each phase, Holm adjustment covers 12 between-arm tests in the blinded phase and 24 within-arm tests in the extension separately. Check all 24 between-arm changes, visit pairs, complete follow-up and fixed baseline trial weights separately. Observed levels are separate.
Animals
Use complete Normal records as reference. Check median filling in Normal separately. NMD, Shannon and energy distance use the same animals. Shannon scores average to group entropy. The three-model design has 9 treatment vs comparator tests and 18 comparisons vs disease controls. Also check all 27 together. Test model vs Normal separately for entropy. Cross-model differences use comparator minus treatment, equal-weight signed ranks, joint permutations and leave-one-out checks.
G
Use observed animals per endpoint. Part 2 averages key endpoints and checks omissions. Average endpoints within each domain, then give each domain 1/6. Intervals require 19,800 valid draws of 20,000 and identified failures. Exact permutations within missingness strata for six domains. Adjust 3 pooled and 18 domain effects separately by Holm. Parts 3 and 4 use random effects with modified HK intervals and two-sided P, followed by BH across seven outcomes.
Shannon checks
Use 1,024 and 2,048 points per clinical kernel and 16,384 and 65,536 per animal kernel. Standard runs use 9,999 permutations or 19,999 across animal models. Preview uses 999. Both resolutions share allocations. Treat crossings at 0.05 as borderline."""
