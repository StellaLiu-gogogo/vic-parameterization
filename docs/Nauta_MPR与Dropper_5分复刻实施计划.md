# Nauta MPR 与 Dropper 5′ soil 双路线复刻实施计划

> 日期：2026-08-04
> 状态：Nauta MPR 路线已于 2026-09-06 完成全球候选、全局审计及 VIC smoke；Dropper 路线仍为实施设计。
> 写入边界：所有代码、配置、诊断和候选产品仅写入
> `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter`。Nauta、Dropper、
> Marin 及现有 VIC 工程全部只读。

## 1. 目标和产品身份

本阶段规划四个彼此不可混淆的候选产品：

| 产品 ID | 目的 | 输入/数值策略 | 可作为正式候选的条件 |
|---|---|---|---|
| `nauta_mpr_extracted_v1` | 保留 Nauta 已生成 MPR 数值 | 从已存在的 5′ final/stage 文件提取，经受控 schema 修复，不改变有效格点数值 | 完整审计、active-mask 对齐、语义检查和 image-driver smoke test 通过 |
| `nauta_mpr_reproduced_v1` | 复刻 Nauta 实际执行的 MPR 流程 | 锁定原输入、MPR executable、运行配置和常数后重新计算 | 与 stage1、stage2 和提取产品达到预先定义的数值回归阈值 |
| `vic_soil_fao_wise_cosby_5m_v1` | 最大限度保持历史 FAO/WISE/Cosby 路线的可比性 | 使用当年原始 predictor/公式，在高分辨率计算并聚合到 5′ | 找回并校验原始输入版本；聚合回 0.5°后与历史产品回归通过 |
| `vic_soil_soilgrids2_cosby_5m_v1` | 评估输入数据库更新的影响 | 冻结 Cosby 参数传递方法，只替换为 SoilGrids 2.0 等明确版本的现代输入 | 与 historical-input 版逐变量归因比较完成，不把输入变化和算法变化混合 |

所有产品固定使用目标网格 `lon=4320`、`lat=1680`、中心点经度
`-179.958333333333 ... 179.958333333333`、纬度
`-55.9583333333333 ... 83.9583333333333`，并使用当前工程的 no-Greenland
active mask。MPR tile 中间产品不附加 vegetation 变量；供 VIC image driver 验收的
完整候选则从已冻结模板复制非 soil 字段，并只替换明确属于 MPR 路线的字段。

## 2. 共同工程结构

计划创建以下新目录；任何候选文件均不得写回来源目录：

```text
vic_parameter/
  configs/soil/
    common_grid.yaml
    nauta_mpr_extracted.yaml
    nauta_mpr_reproduced.yaml
    fao_wise_cosby.yaml
    soilgrids2_cosby.yaml
  src/soil/
    inventory_inputs.py
    extract_nauta_soil.py
    reproduce_mpr.py
    build_texture_cosby_5m.py
    validate_soil.py
    compare_soil_routes.py
    check_baseflow_semantics.py
  slurm/soil/
  tests/soil/
  manifests/soil/
  diagnostics/soil/<product_id>/
  candidates/soil/<product_id>/
  intermediate/soil/<product_id>/
```

正式运行采用配置驱动，配置记录输入绝对路径、文件 checksum、数据版本、公式
版本、网格、mask、软件环境、VIC commit 和 baseflow option。代码不得从文件名猜测
参数语义。

## 3. 共同科学契约

### 3.1 Soil layers

Nauta 流程的 predictor 深度边界为 `0, 0.05, 0.15, 0.30, 0.60, 1.00,
2.00 m`，目标 MPR 边界为 `0, 0.30, 1.00, 2.00 m`。但 VIC 最终 `depth`
是三层各自厚度，不应把累计边界直接写成 `0.3, 1.0, 2.0 m`。每条路线必须在
manifest 中同时记录：

- predictor depth bounds；
- aggregation target bounds；
- 最终 VIC layer thickness；
- soil/bedrock depth 对层厚的截断与重分配规则；
- `sum(depth)` 与可用土层深度的闭合误差。

层间重映射使用垂向重叠厚度加权。对于非线性 hydraulic 参数，默认先在原生
predictor 层计算 transfer function，再按变量物理意义聚合；改变计算顺序必须作为
独立敏感性试验。

### 3.2 空间聚合

- 通用新路线默认采用球面格点面积权重。Nauta 精确复刻是明确例外：锁定的 MPR
  executable 使用经纬坐标区间重叠权重、没有额外 `cos(latitude)` 因子，复刻产品
  必须保持该实际执行行为。
- texture、bulk density、water-content fraction 使用有效土壤覆盖面积加权算术平均。
- `Ksat` 同时保存算术、几何和调和聚合诊断；生产值由原路线证据决定。
- 离散来源、gap-fill 和土层截断生成独立 source flag，不与科学值混在一起。
- 海岸格只使用目标 active land footprint 内有效 predictor；不从海洋像元补值。
- 小岛缺测按“同岛优先、同土壤/气候背景、受限距离”填补，并记录 donor 和距离。
- Greenland 永久 inactive；湖泊按当前 domain 契约处理，不由 soil 脚本自行改 mask。

### 3.3 Baseflow

四个文件变量仍为 `Ds`, `Dsmax`, `Ws`, `c`，但本工程两条路线计划均以
`BASEFLOW=NIJSSEN2001` 为历史兼容基线，其文件真实语义必须显式声明为
`D1`, `D2`, `D3`, `D4`。全局属性至少包含：

```text
vic_baseflow_option = "NIJSSEN2001"
baseflow_parameter_semantics = "Ds:D1; Dsmax:D2; Ws:D3; c:D4"
vic_source_commit = "c0350feb08831cc68c0a4c3a38ae806ebd95f4bf"
vic_driver = "image"
```

语义检查不通过时禁止 smoke test。详细源码证据见
`docs/VIC_baseflow语义证据表_image_driver.md`。

## 4. 路线 A：Nauta MPR

### 4.1 A0：冻结实际运行证据

在任何重算前生成只读 inventory：

- Nauta repo 状态、commit/dirty state（若可获得）；
- MPR executable 路径、版本、编译器和依赖；
- stage1/stage2/infilt namelist、parameter namelist、Slurm 脚本和成功 job log；
- 所有原始 input 的尺寸、变量、单位、时间戳和 SHA-256；
- `vic_mpr_stage1.nc`、`vic_mpr_stage2.nc`、各 soil component 与 final 文件 checksum；
- final 文件的 `history` 链和 append 顺序。

当前必须阻断复刻的配置歧义：

| 问题 | 已见配置差异 | 判定方法 |
|---|---|---|
| `theta_fc` 指数 | `stage1.nml` 出现正指数，合并配置出现负指数 | 对比实际 stage1 输出与两公式逐点重算；查成功日志的命令行配置 |
| `depth_sl2` 单位 | 一处为 `gamma*BDTICM`，另一处额外 `/100` | 对比输出数量级和生成脚本中的后续单位转换 |
| `D2` 公式 | stage2 使用 `1 ** D4`，旧注释/配置出现 `10 ** D4` 或 storage 项 | 用 stage2 输出反演公式；不能自动“修正” |
| upscale op | `1.0` 与 `-1.0` 含义依赖 MPR 实现 | 锁定 MPR 版本并用合成格点单元测试确定算术/调和等操作 |

只有这四项被证据消歧后，`nauta_mpr_reproduced_v1` 才能进入全球作业。

### 4.2 A1：先构建提取候选

这是成本最低、优先级最高的路线：

1. 从 `vic_params_priori_5m_global.nc` 和 stage/component 文件建立逐变量来源表。
2. 对同名变量比较 final 与 component checksum/逐块数值，识别 append 或类型转换。
3. 仅提取当前 image driver 必需的 soil、coordinate、mask 变量。
4. 数值默认原样复制；只修复已证明错误的 attribute、fill value、维度顺序和压缩。
5. 禁止通过 nearest-neighbor 隐式消除 active-cell NaN；缺测先进入 gap report。
6. 输出 `nauta_mpr_extracted_v1` 候选和机器可读 audit JSON。

若只修元数据仍可通过全部门禁，则无需先进行昂贵的 MPR 全球复算。

### 4.3 A2：方法复刻

已追踪的 predictor 与 transfer chain 如下：

| 输出族 | 高分辨率输入 | Nauta transfer/aggregation 证据 |
|---|---|---|
| texture | SoilGrids 2017 `CLYPPT`, `SNDPPT`, `SLTPPT`，1 km，6层 | 输入 MPR 后映射到三目标层 |
| depth | SoilGrids `BDTICM` | `depth_sl2 = gamma_depth_sl2 * BDTICM`，单位处理待 A0 锁定；第三层另有固定储量构造 |
| density | `BLDFIE` | bulk density 直接聚合；particle density=`BLDFIE/(1-theta_s)` |
| retention | clay/sand/silt | Cosby `b`, `theta_s`, `phi_s`；由 matric pressure 计算 FC/WP |
| conductivity | sand/clay | Cosby log-linear PTF 后转换为 `mm day-1`；配置 `ks_unit=612` |
| `expt` | Cosby `b` | `2*b+3` |
| `bubble` | `expt` | `4.3 + 0.32*expt` |
| `quartz` | sand | `SNDPPT/100` |
| `infilt` | HydroSHEDS 30″ DEM 的格内标准差 | Nijssen/Mizukami 形式，clip 到 `[0.01,0.5]` |
| baseflow D3 | FC 与人工构造的底层 storage | `0.9*theta_fc*depth_sl3_hi*1000` |
| baseflow D1/D2 | bottom-layer Ksat 与 30″ slope percent | stage2 非线性公式，精确 D2 版本待 A0 锁定，clip 到 `[0.0001,1]` |
| D4 | 常数 | `2.0` |

复刻实现先做 4 个代表性 tile（湿润平原、干旱区、山地、冻土/高纬）和日期线、
小岛各一个边界 tile。tile 与 Nauta stage 输出通过后，才提交纬带/经度块 Slurm array。

### 4.4 A3：Nauta 路线门禁

- 原生 predictor -> stage1 的 tile 数值回归；
- stage1 -> stage2 的 D1/D2 数值回归；
- component -> final 的无损提取回归；
- active mask 内无未解释缺测；
- texture sum、density/porosity、FC/WP、layer depth 和 baseflow 约束全部通过；
- image driver 读取并初始化；
- 有 forcing 后才做 water/energy balance，不从参数统计推断水文优劣。

### 4.5 2026-09-06 实施记录

本次按用户指示恢复并执行 `nauta_mpr_reproduced_v1`。A0 中四个阻断歧义均已由
成功日志、MPR 源码和逐格数值反演锁定：

- `theta_fc` 使用负指数；
- 第二层厚度在原生格点按 `clip(0.5 * BDTICM_cm / 100, 0.3, 5.0)` 计算，之后聚合；
- 成功 stage2 的 D2 使用历史表达式 `1**D4`，冻结参数下 D2 与 D1 数值相同；
- MPR `1.0` 为算术 generalized mean，`-1.0` 为调和 generalized mean；Ksat、D1、D2
  使用后者。

另外，精确复刻保留两项容易被“合理化修正”但与历史输出不一致的行为：临界含水量
来自 Cosby retention 在 100 kPa 的取值，不是 `0.7 * field capacity`；历史 namelist
对 `phi_s` 的单位因子执行了 `gravity/100`，而最终 VIC 组装又把 `phi_s` 写为零兼容场。

实现及证据位置：

- 冻结配置：`configs/soil/nauta_mpr_reproduced_v1.yaml`；
- 输入、binary、日志 SHA-256：
  `manifests/soil/nauta_mpr_reproduced_v1/source_inventory_v1.json`；
- 复刻核心：`src/vic_parameter/soil/mpr_reproduction.py`；
- 七个代表区回归：`manifests/soil/nauta_mpr_reproduced_v1/tile_qa/`，全部通过；
- 10°生产块基准：约 40.2 秒、峰值 RSS 约 2.29 GB；
- 全球 303 个 active tile：Slurm job `42637664`，全部 `COMPLETED/0:0`，303 份生产
  QA 全部 `ok=true`；
- 完整 VIC 候选拼装：job `42637967`；独立全局审计 v2：job `42638034`，
  `ok=true`。v1 audit job `42637968` 的失败源于把独立聚合后的 bulk density 和
  particle density 比值误当作 MPR porosity，失败报告保留为审计口径修正记录。
- VIC 首次读取复刻值时发现 2,038 个第二层厚度因浮点舍入比第一层薄最多
  `1.665e-16 m`。独立 v2 job `42638440` 只在 `1e-12 m` 容差内 snap 这些值，任何
  更大偏差均 fail closed；全局 audit v3 job `42638441` 随后 `ok=true`，新增
  `top_layer_thicker_than_second=0` 门禁。
- VIC image-driver 一日 cold-start smoke job `42638442` 使用 checksum 固定、ABI
  匹配的历史 MPICH binary 完整成功，生成非空 NetCDF、checksum 清单和
  `SMOKE_SUCCESS`；仓库完整测试为 414 passed。

完整候选仅继承模板中的 vegetation、snow-band、`avg_T`、`annual_prec`、`dp`、
`rough`、`snow_rough` 和 `fs_active`；MPR 产生的三层 soil、`infilt`、Nijssen
D1--D4 及 `elev` 全部替换。候选仍带
`not_authorized_for_global_production=true`。全局审计和 VIC image-driver smoke 已
通过，因此该候选已进入人工接受/发布决策阶段；本流程不会自动去除该发布保护属性。

## 5. 路线 B：Dropper-compatible 5′

### 5.1 B0：恢复 provenance

Dropper 脚本当前引用的两个文件已经在 Dropper 账户级 `Data` 目录找到：

- `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/0.5deg/global_soil_param_new`
- `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/2deg/world.soil.parameter.hdr`

此前只检查 `VIC_support/Data` 导致“缺失”判断，现已纠正。`global_soil_param_new`
是 61,345 行、53 列的全球 0.5° VIC soil 发布参数；header 另有一份 checksum
完全相同的副本位于 `vic_global_2001/config/vicsoil`。同目录还保存原始发布归档
`vic_global_2001.tar.gz` 和 soil 生成资料包 `vicsoil_global.tar.gz`。

第一步不是插值，而是：

1. 记录发布文件、两个 tar 包和 header 的 checksum；
2. 恢复 header 的完整列语义、单位、缺测码和三层厚度；
3. 从 `vicsoil_global.tar.gz` 追踪 5′ FAO soil map、WISE pedon、SoilData、
   `Scalesrf.c`、USDA texture triangle 和 Cosby lookup 的完整生成链；
4. 确认把中间 surfaces 最终组装成 53 列 `global_soil_param_new` 的程序、常数和
   其他非 soil 输入；当前 Dropper R 脚本仅消费该文件，不是其生成器；
5. 用找到的 0.5°源文件重新运行只读 Python port，与 R 脚本输出逐格比较；
6. 若最终组装程序或关键原始 predictor 永久缺失，将 legacy 线标记为“方法近似复刻”，不得标为
   `legacy_compatible`。

### 5.2 B1：Python 等价移植

R 代码只作为行为规范，不继续用于生产。先移植并测试：

- header/soil table parser；
- 经纬度定位、纬向方向和日期线规则；
- D1-D4 和每层 soil 变量提取；
- Dropper `fillMap/getNearestMean` 的精确行为；
- NetCDF 组装，但 vegetation/root 与 soil 分离。

Python port 必须在 0.5°旧输入上与原 R 输出达到 bitwise 或明确浮点容差回归，
否则不能用于 5′迁移。

### 5.3 B2：`vic_soil_fao_wise_cosby_5m_v1`

目标是保持旧方法，不保持旧的 0.5°空间平滑。实施顺序：

1. 获取旧版原生/高分辨率 texture、density、soil depth、DEM 等输入。
2. 按 Nijssen/Dropper 当年的 PTF 在高分辨率层先计算非线性 hydraulic 参数。
3. 使用与旧方法物理一致的聚合算子生成 5′三层 predictor/参数。
4. 复现旧常数、手工限幅和 baseflow D1-D4 规则。
5. 对无法避免的 5′新缺测，使用显式 source flag 的受限填补，禁止沿用无界
   nearest-mean 而不记录 donor。
6. 将 5′结果面积加权聚合回 0.5°，与 Dropper 原产品逐变量比较。

回聚合比较不是要求二者完全相等，而是区分：分辨率效应、非线性次序效应、mask
效应和缺测填补效应。每一类都要单独报告。

历史发布包的校准前后全表审计进一步确认，`bi`、前两层`expt/Ksat`、第二层
`depth`及其`init_moist`是校准量，不是由FAO/WISE唯一决定的静态soil属性。因此
本路线的首个tile候选只构建**未校准先验参数**；校准字段写出前必须选择以下互斥
策略之一：

1. `prior_only`：采用可追溯的未校准公式，作为参数化路线科学比较基线；
2. `new_5m_calibration`：在独立阶段使用5′forcing和流量目标重新校准；
3. `historical_calibration_mapping`：仅作为历史兼容敏感性试验，显式标记粗网格校准
   映射来源，不得称为raw-data 5′复刻。

默认实现采用fail-closed：在未明确选择上述策略时拒绝生成完整VIC候选文件。

### 5.4 B3：`vic_soil_soilgrids2_cosby_5m_v1`

这一版本冻结 B2 的公式、层映射、聚合、常数和 gap-fill policy，仅替换 raw inputs。
当前优先评估 SoilGrids 2.0/250 m作为texture和hydraulic predictor。soil depth主产品
已决定采用Nijssen有效储水层逻辑：第二层是可调的model-effective depth，第三层由
100 mm饱和储水量与porosity反算。它们都不是observation-based depth to bedrock。
Pelletier 2016和Shangguan 2017保留为QA/敏感性产品，不能在主产品中悄然混源。
每次替换只改变一个 source family，并产生 delta manifest：

- old/new dataset、版本、许可和下载日期；
- predictor 的单位/深度 harmonization；
- raw predictor 差异；
- transfer 后参数差异；
- 不确定性/分位数传播（若输入提供）。

新版输入不自动视为科学更优；其正式地位取决于物理一致性、空间缺测和后续水文
验证。

## 6. NetCDF 和 provenance 契约

候选文件使用 NetCDF4、lossless zlib、shuffle、显式 `_FillValue`。建议 soil 三维变量
chunk 为 `(1, 120, 240)`，二维变量为 `(120, 240)`；在 representative tile 上测试后
冻结，不直接把建议值当最终值。写出流程：

1. 写到同一文件系统的 `.partial.<jobid>`；
2. 关闭并重新打开执行 schema/数值检查；
3. 生成 SHA-256、变量统计 JSON 和 source manifest；
4. 原子 rename 到候选文件名；
5. checksum 和 QA 失败时保留失败报告，但不得发布正式文件名。

除标准属性外，每个变量记录 `source_dataset`, `source_version`,
`transfer_function_id`, `aggregation_method`, `gap_fill_policy`。文件全局记录
`product_id`, `route_family`, `input_generation`, `baseflow semantics`, code commit 和
配置 checksum。

## 7. QA 与比较设计

每个主要变量必须输出全球图、缺测/来源图、极值图、直方图、纬向统计、Köppen
统计和重点区域图。两路线增加：

- absolute/relative difference；
- 层间和变量间相关矩阵；
- texture closure；
- `0 <= resid <= Wpwp <= Wcr <= Wfc <= porosity`；
- `bulk_density < soil_density` 与 `porosity = 1 - bulk/soil`；
- `init_moist <= max_moist`；
- layer thickness/soil depth closure；
- Ksat 与 texture/porosity 的异常组合；
- D1-D4 语义、单位、范围及 image-driver 转换后的 ARNO 内部参数范围；
- 海岸、小岛、山区、冻土、干旱和热带分区统计；
- 聚合回旧 0.5°产品的一致性。

重点区域至少包括 Rhine/西欧、Amazon、Sahel/Sahara、Tibetan Plateau、Siberia、
Maritime Southeast Asia/小岛、Andes 和日期线两侧。

## 8. Slurm 分阶段策略

完整全球运行仍需再次确认。获确认后的建议阶段：

| 阶段 | 作业 | 资源形态 | 成功条件 |
|---|---|---|---|
| P0 | inventory/checksum/header | 单节点短作业 | manifest 完整且输入只读 |
| P1 | 代表性 tile preprocessing + PTF | Slurm array，低并发 | 所有公式和单位测试通过 |
| P2 | tile QA 与 Nauta/Dropper 回归 | 单节点中等内存 | 无阻断歧义 |
| P3 | 全球纬带/经度块计算 | Slurm array；单块独立原子输出 | 每块机器 QA 通过 |
| P4 | 全球拼接与压缩 | 大内存 Slurm；不在登录节点 | 坐标、chunk、fill、checksum 通过 |
| P5 | 地图与统计 | Slurm array | 所有主变量图和 JSON 齐全 |
| P6 | VIC image-driver smoke | 小域 -> 多气候区 -> 全球初始化 | baseflow 语义门禁和初始化通过 |

中间文件按层级保留：raw checksum manifest 永久；harmonized predictor 和最终 tile
保留到路线冻结；可重建 cache 在 checksum 验证后才进入清理候选清单，且不自动删除。

## 9. 实施顺序和决策门

1. 完成 A0 和 B0 provenance lock。
2. 实现共同 schema、baseflow semantic checker 和 synthetic unit tests。
3. 生成 `nauta_mpr_extracted_v1` 的小域/逐块只读提取验证。
4. 完成 Nauta 四项配置歧义的数值反演。
5. 完成 Dropper R-to-Python 0.5°回归；若原始文件未恢复，冻结 legacy 命名。
6. 同一批 representative tiles 上运行 Nauta reproduction 与两套 Dropper 设计。
7. 提交 tile 科学审计报告，由用户确认公式/输入/层定义。
8. 只有再次明确确认后，提交完整全球 Slurm 生产。

## 10. 需要在 tile 阶段前解决的科学问题

- Nauta 实际执行的 `theta_fc` 符号、`depth_sl2` 单位和 `D2` 公式究竟是哪一版；
- MPR `upscale_ops=1.0/-1.0` 的精确定义和是否保持非线性参数的适当平均；
- Dropper/Nijssen 原始 predictor 和完整生成算法能否恢复；
- 两条路线最终是否统一三层厚度，还是保留各自 depth 逻辑后仅做诊断比较；
- updated-input 路线的 soil depth 主来源；
- Ksat 的生产聚合算子；
- gap-fill 最大距离和岛屿 donor 约束。

前四项优先通过本地证据和数值反演解决；只有证据无法唯一决定且会改变科学结果时，
再提交互斥选项供用户确认。
