# Human-impact crop parameterization：MODIS–MIRCA 面积、crop calendar 与双版本设计

> 状态：2026-08-06 初步设计与源码审计。
>
> 本文记录已经从本项目数据和 VIC-WUR 源码确认的事实，以及仍需生产验证的候选设计。Marin 的文件和流程不作为来源或验证基准；历史工作只参考 Liu 自己的 `08HumanImpact`、VIC-WUR 源码、MIRCA-OS 原始数据，并在确有需要时追踪 Dropper 的原始方法。

## 1. 目标

Natural parameter bundle 完成后，需要建立两套可相互对照的 crop/human-impact 表达：

1. **Management-only 版本**：不运行 WOFOST，只保留 rainfed、irrigated non-paddy 和 irrigated paddy 三种具有明确灌溉物理意义的 vegetation tiles。
2. **WOFOST crop-calendar 版本**：运行 WOFOST，保留有限、有参数支持且 crop calendar 明显不同的 crop groups；同一 crop 的多熟制季节可以是不同 crop classes，但不必成为不同 vegetation tiles。

两个版本必须由同一个 MODIS–MIRCA cropland master dataset 派生，使它们具有完全相同的 cropland 总面积。这样版本间差异才能归因于 crop calendar/WOFOST 表达，而不是输入面积差异。

## 2. 必须区分的三个层级

### 2.1 Vegetation tile

控制 VIC 的地表能量、水分和蒸散属性，例如：

- `Cv`、`LAI`、`albedo`、`fcanopy`；
- root depth/fraction；
- roughness、displacement、canopy height；
- stomatal/architectural resistance。

没有独立参数支持时，不应仅因为 MIRCA 作物名称不同而增加 vegetation tile。

### 2.2 Irrigation/management class

控制是否灌溉及灌溉行为。首要分类是：

- `rainfed_crop`；
- `irrigated_nonpaddy`；
- `irrigated_paddy`。

其中 rainfed 不进入 irrigation class；两种 irrigated tiles 分别采用 `paddy=0` 和 `paddy=1`。这一层即使共享部分植被参数，也具有明确的物理意义。

### 2.3 Crop class

保存 crop calendar、月覆盖、多熟制和 WOFOST 参数。crop class 可以比 vegetation tile 更细，并通过 `crop_veg_class` 将多个 crop classes 映射到同一个 vegetation tile。

例如 `rice_ir_season1/2/3` 可以共享一个 `irrigated_paddy` vegetation tile，但具有不同的 planting/harvest date 和 `Cc`。

## 3. Liu 旧流程追踪

旧流程位于：

`00pre_analysis/downscaling5min/08HumanImpact/02ForcingLandCover`

其中已经尝试过：

- 4类简化分组：rice/other × irrigated/rainfed；
- 7个作物组：rice、cereals、pulses/oilseeds、roots/tubers/sugar beet、sugar cane/cassava、fodder、cash/horticulture，每组再区分 irrigated/rainfed；
- 将原 parameter file 中一个 cropland tile 扩展成4个 crop tiles；
- 生成2000、2005、2010、2015锚点以及1979–2019插值 forcing。

旧流程中有以下问题，不能直接作为新生产线：

- downstream 实际使用的是4个 crop tiles，而不是7×2方案；
- crop vegetation 参数主要通过复制旧 cropland 参数得到；
- 时间插值路线已被目录明确标记为 `DONOTUSE`；
- 部分脚本硬编码了 Marin 临时文件路径；新工程必须直接由 Liu 自己的原始数据和处理中间产品生成；
- 旧 `Nveg` 脚本使用“非零Cv数量减一”的经验规则，必须由当前 VIC 源码和新类别契约重新验证。

## 4. MODIS 与 MIRCA 总面积的初步比较

### 4.1 第一轮口径

MODIS 使用当前最终动态 Cv：

`vic_parameter/work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc`

其中 VIC class 12 是 MODIS LC_Type2 raw class 12（cropland）与 raw class 14（cropland/natural mosaic）的合并结果。

MIRCA 使用 5′ maximum-monthly cropped area 的 irrigated 与 rainfed 栅格相加，并将 hectare 转为面积。比较限制在 no-Greenland active domain。可直接对应的年份为2005、2010和2015。

### 4.2 初步结果

| 年份 | MODIS crop面积 | MIRCA面积 | MIRCA/MODIS | MODIS面积位于双方重叠格点 | MIRCA面积位于双方重叠格点 |
|---:|---:|---:|---:|---:|---:|
| 2005 | 1191.6 Mha | 1133.1 Mha | 0.951 | 98.6% | 77.0% |
| 2010 | 1194.7 Mha | 1250.8 Mha | 1.047 | 98.4% | 77.0% |
| 2015 | 1191.9 Mha | 1298.5 Mha | 1.090 | 97.9% | 76.5% |

双方至少一方存在 cropland 的格点上：

- fraction绝对差中位数约为0.058–0.066；
- 90分位约为0.401–0.416；
- 双方重叠格点的空间相关系数约为0.63–0.65。

以2005年为例：

- 双方都有 cropland：405,270个 active cells；
- 只有 MODIS：12,308个；
- 只有 MIRCA：571,407个。

“只有MIRCA”的格点数会受许多极小面积影响，正式报告必须按 MIRCA fraction `>0`、`>0.001`、`>0.01`、`>0.05`、`>0.1` 分层，不能只比较非零数量。

### 4.3 第一轮结果的限制

这不是最终公平比较，原因有二：

1. 当前 MODIS class 12 把 crop/natural mosaic 的全部面积计为 crop，可能高估真实 cropland。
2. MIRCA 当前采用 `max_month(ir) + max_month(rf)`；两个峰值可能不在同一个月。严格土地占用量应计算：

   `max_month(sum(all crops, irrigated + rainfed))`。

第一轮还发现 MIRCA 面积超过有效 land area 的格点：2005年2,513个、2010年5,744个、2015年7,075个。需要区分分别取峰值造成的数学上界、沿海 land fraction、统计空间分配和真实数据异常。

### 4.4 正式逐格点比较要求

最终比较至少输出：

- MODIS raw class 12；
- MODIS raw class 14；
- raw 12 + raw 14；
- 对 mosaic 采用25%、50%、75% crop share的敏感性；
- MIRCA rainfed；
- MIRCA irrigated non-paddy；
- MIRCA irrigated paddy；
- MIRCA逐月同时种植面积的年度最大值；
- difference、ratio、双方存在性分类、超过land area标记；
- 全球、各大陆和重点农业区地图与面积统计。

## 5. MODIS–MIRCA 融合的守恒原则

最初的“MODIS严格约束总cropland面积”已由后续逐格诊断修订。MIRCA-positive但
MODIS raw 12为零的格点在2005、2010、2015分别约为57.0、55.7、55.0万格，且
大面积值并非主要由`Cv > 0.001`阈值造成。因此不再把MODIS raw 12视为不可调整
的唯一cropland面积。

### 5.1 MIRCA物理占地上下界

official MMCAG的`max_ir`和`max_rf`可能在不同月份达到峰值。每格定义：

`MIRCA_lower = max(max_ir, max_rf)`

`MIRCA_upper = min(cell_area, max_ir + max_rf)`

lower是保守存在证据，upper是非同步峰值允许的上界，不把`max_ir + max_rf`直接
解释为同步物理占地。

### 5.2 三个cropland面积候选

所有计算先在full-cell fraction空间进行：

- Candidate L：`max(MODIS crop, MIRCA lower)`；
- Candidate M：`max(MODIS crop, lower + 0.5 * (upper - lower))`；
- Candidate U：`max(MODIS crop, MIRCA upper)`。

L为正式主候选；M和U为面积敏感性。候选不得超过可用donor面积，未满足增量必须
显式输出，不得从受保护类别静默扣减。

### 5.3 donor hierarchy

cropland增量首先从以下低矮植被池按原有面积比例扣减：grassland、savanna、
woody savanna、open shrubland、closed shrubland。若仍不足，再从barren扣减。
forest、wetland和urban默认禁止作为donor。每一步严格保持full-cell class fraction
总量不变，映射到VIC后必须满足14类`Cv`闭合。

### 5.4 management守恒

在reconciled cropland内部，MIRCA用于划分management/crop composition：

`sum(Cv_crop_management) = Cv_reconciled_cropland`。

MIRCA management比例不独立增加面积。对于无management support和donor capacity
不足格点，需要单独、可追踪的fallback和QA规则。

### 5.5 energy-balance分阶段验证

依次运行natural baseline、reconciled Cv-only、使用相同生物物理参数的management
split、paddy physics、最后IRRIGATION+WATERUSE。每步检查`Nveg`、`Cv`闭合、极小
tile、LAI/albedo/fcanopy/root完整性和energy-balance错误，避免把面积重分配与灌溉
物理错误混在一起。

### 5.6 Candidate L共同年份结果与unmet保留

2005、2010、2015 Candidate L请求新增cropland分别为405.53、461.89、495.32 Mha，
实际由允许donor满足397.79、452.45、483.96 Mha，满足率为98.09%、97.95%、
97.71%。约99%的实际增量来自low-vegetation pool，barren仅贡献3.69、4.50、
3.64 Mha。

未满足面积分别为7.74、9.45、11.36 Mha。主要集中在东南亚热带森林带、
撒哈拉以南非洲、North China Plain东部及部分Ganges/Indus格点。2015重点区域
未满足面积包括Southeast Asia 3.71 Mha、Sub-Saharan Africa 2.29 Mha、North
China Plain 1.60 Mha、Ganges 0.63 Mha、Indus 0.24 Mha。Murray-Darling接近零。

这些格点保留为`unmet_increment`，不得从forest、wetland或urban继续扣减。
逐格记录、区域统计和地图为：

- `work/human_impact/cropland_reconciliation/common_years/`：L/M/U候选NetCDF；
- `manifests/human_impact/cropland_reconciliation_candidate_L_unmet_spatial.json`；
- `figures/human_impact/cropland_reconciliation/cropland_reconciliation_candidate_L_*_global_regions.png`。

### 5.7 Candidate L年度时间映射

主候选采用已批准的Option A：2003–2015在2000、2005、2010、2015 MIRCA lower
fraction snapshots之间逐年线性插值；2015–2022保持2015。每年仍使用当年的MODIS
raw LC_Type2 class fractions和同一donor规则。时间插值不改变protected-class规则，
每年unmet均单独记录。M/U暂保留为共同年份面积敏感性，不先扩展为20年正式输入。

## 6. VIC-WUR 中 crop calendar 的源码行为

### 6.1 `Cc`：月度crop coverage

`Cc(month, crop_class, lat, lon)`在crop初始化时读取。VIC对每个crop class将12个月的`Cc`求和；只要全年和大于零，该crop就是active crop。active crop数量必须严格等于`Ncrop`，否则初始化报错。

同时，`crop_veg_class`必须指向一个存在且`Cv>0`的vegetation tile，否则初始化报错。

源码：

- `vic/plugins/crops/src/crop_init.c:53-129`

### 6.2 `Cc` 对水热变量的作用

每个运行时步按当前月份读取`Cc`，并计算：

`area_fract = Cc * snow_band AreaFract * WOFOST Fcanopy`。

该权重用于聚合作物的 LAI、albedo、fcanopy、height、roughness、displacement、resistance、root fraction和critical soil moisture。

源码：

- `vic/plugins/crops/src/crop_update_step_vars.c:84-145`

### 6.3 `Cc` 对灌溉需水的作用

WOFOST management state中的作物灌溉量按当前月`Cc`加权：

`demand_crop = WOFOST irrigation * Cc(month)`。

多个crop classes映射到同一irrigated vegetation tile时，其需求会累加到该tile。这支持“详细crop classes + 少量management vegetation tiles”的架构，但必须防止多个classes的`Cc`重复占用同一土地。

源码：

- `vic/plugins/irrigation/src/irr_use.c:558-599`

### 6.4 `plant_day`和`harvest_day`

只有`WOFOST_DIST_SEASON=TRUE`时，VIC才从crop parameter file读取空间化的`plant_day`和`harvest_day`。关闭该选项时使用WOFOST library默认season。

源码：

- `vic/plugins/crops/src/wofost_init.c:147-195`

WOFOST还检查：作物生长或播种时当前月`Cc`必须大于零，并且对应vegetation `Cv`必须大于零，否则运行报错。

源码：

- `vic/plugins/crops/src/crop_run.c:298-323`

### 6.5 仍需确认的边界

不能假定“完全关闭WOFOST后，增加详细crop classes和calendar仍会影响灌溉”。当前已经确认的crop-specific irrigation路径依赖WOFOST management state。下一步必须完整追踪：

- WOFOST关闭、IRRIGATION开启时走哪个需求计算分支；
- 非WOFOST路径是否读取`Cc`；
- `paddy=1/0`在该路径中的具体行为；
- management-only版本是否需要月度`Cv`/land-use forcing来表达季节变化。

## 7. 双版本候选设计

### 7.1 Version A：management-only，WOFOST关闭

三个crop vegetation tiles：

- rainfed crop；
- irrigated non-paddy crop；
- irrigated paddy crop。

该版本用于隔离灌溉管理、paddy、water-use、dam和routing耦合的影响。正式生产前必须先通过上一节的非WOFOST源码审计。

### 7.2 Version B：有限WOFOST crop groups

分类优先级：

1. rainfed / irrigated non-paddy / irrigated paddy；
2. annual / perennial / fodder-continuous / paddy rice；
3. calendar特征：planting month、harvest month、season length、跨年、季数；
4. 是否具有可信且不同的WOFOST参数。

只有calendar明显不同且有参数支持时才建立独立crop group。多熟制首先作为不同crop classes/seasons表达，而不是复制vegetation tiles。

## 8. 推荐执行顺序

1. 完成正式MODIS–MIRCA逐格点面积对比及地图。
2. 完整审计WOFOST关闭时的irrigation需求路径。
3. 建立MIRCA 23 crops × irrigated/rainfed × subcrop/season inventory。
4. 分析和聚类crop calendar，但暂不据此直接生产类别。
5. 盘点可用WOFOST crop参数及其版本、许可和空间适用性。
6. 冻结Version A三类management contract。
7. 仅在calendar和参数证据充分后冻结Version B crop grouping。
8. 建立统一cropland master dataset，再派生两个版本。
9. 分模块运行land-use、irrigation、water-use、dam和全耦合smoke tests。

## 9. 尚未锁定、需要后续证据或用户决定的事项

- MODIS crop/natural mosaic中crop share的处理；
- MODIS与MIRCA空间冲突的fallback；
- 非WOFOST版本是否使用月度management fraction；
- Version B最终crop groups和多熟制表示；
- 2000年前、2015年后以及SSP时期的crop composition/calendar外推；
- irrigation efficiency、groundwater fraction、pumping capacity和sectoral water demand来源；
- rainfed rice是否需要独立水文tile。

## 10. Paddy数据阻断审计（2026-08-07）

Version A三类面积正式拆分前发现：MIRCA-OS 2015的`Rice_1/2/3_ir`月度5′
NetCDF与2005对应文件的科学数据数组完全相同（`cdo diffn`均无差异）。
`Rice_1/2`的NetCDF容器也逐字节相同，SHA-256分别为`f5b643...`和
`26ef1d...`；`Rice_3`容器哈希不同，但其数据数组仍完全相同。对保存的原始
RAR直接解压复核也再现了该重复；RAR的SHA-256为
`e326c941545c57efaa407f239c6e6b69e1eb20d3b72d917fe67c92bec354d888`。因此这是已保存
发布包中已存在的source anomaly，不是本生产线解压或处理引入，不能作为
独立2015观测。若直接除以2015
official MMCAG `max_ir`，会有15,385格paddy面积超过irrigated总面积，最大比例
极端异常，因此禁止简单clip后投入生产。

HydroShare后续MIRCA-OS v2（2026-03）的发布说明明确提到已修正旧版monthly
growing grids中发现的问题，作为上游旧版存在问题的外部旁证；该说明未单独
列出Rice 2005/2015重复。对官方v2月度包的实证审计已确认该具体问题已修复：
`Rice1/2/3_ir`在2005与2015之间均为12/12个月记录不同。v2还将月份坐标
修正为`1,2,...,12`数值顺序，并提供完整`2160 x 4320` 5′网格。

v2官方资源为HydroShare `e4582ca0042148338bb5e0148b749ed6`，月度RAR大小为
1,537,240,142 bytes，本地SHA-256为
`9f353cecc6c4dc4d77b9d7a07c64d4f37a493a6a6986c8d6ed3f3ea767de6add`，RAR完整性测试
通过。正式生产不得仅用v2 paddy替换v1 paddy而保留v1的irrigated/rainfed总量；
应对v2全套management面积重做同口径审计，再决定整条MIRCA派生链是否升级。

v2整链升级已开始：五个MMCAG management快照与2003--2022 Candidate-L v2
序列已通过生成QA。paddy定义审计采用`max_month(sum(Rice1,Rice2,Rice3))`。
该量超出官方`max_ir`的面积在2000/2005/2010/2015/2020分别为
0.056/0/0.677/0.037/0.055 Mha；2010还有549格Rice为正而`max_ir=0`。在决定
是将paddy约束到MMCAG irrigated总量，还是用Rice反向修正irrigated总量之前，
三类正式面积不锁定。

用户已批准以MMCAG `max_ir`为irrigated总量约束：`paddy=min(raw_paddy,max_ir)`，
`irrigated_non_paddy=max_ir-paddy`。五个三类快照均通过比例闭合QA。2003--2022
审计版已将Candidate-L拆分为rainfed、irrigated non-paddy、irrigated paddy和
显式`unallocated_crop`诊断。后者约8.33--20.00 Mha，在fallback锁定前不冒充第四个
vegetation tile，也不并入任一management类。

用户后续批准主产品使用rainfed fallback。正式三类面积文件保留
`rainfed_fallback_fraction`与原`management_support`以便追踪。来源审计表明：
2003--2022所有fallback格的Candidate-L新增量都严格为零，即全部为MODIS原始
crop，不是从grassland/barren转换而来。因此“恢复原始MODIS natural class”无法
实现：原始MODIS类本身就是crop，不包含可恢复的自然类counterfactual。

同包2015 official 30′ Rice maximum-growing-area GeoTIFF与2005不同，全球总量约
62.02 Mha（2005约61.20 Mha、2010约62.51 Mha），可作为2015总量约束，但不能
直接插值成5′正式产品。候选路线为：

1. 保守路线：使用2000/2005/2010的5′paddy fraction，2010后保持；
2. 守恒下推路线：以2015 official 30′ Rice总量为约束，在每个30′格内按审计通过
   的历史5′ rice权重分配；无历史权重格点需要额外fallback，并保留synthetic flag。

路线2不是原始2015 5′观测，必须单独命名、验证30′聚合守恒并经用户批准。原始
重复文件保留为source anomaly证据，不删除、不覆盖。
