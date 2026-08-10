# FAO/WISE 与 SoilGrids 2.0-Cosby 代表区比较阶段报告

## 状态与范围

- 日期：2026-08-05。
- 本报告只比较六个 1°×1° 代表区，不是全球生产结论。
- SoilGrids predictor 在共同 1/480° 工作网格上进行 texture closure 和连续 Cosby PTF，之后以纬度面积权重聚合到 5 arc-minute。
- FAO/WISE 路线使用归档的 11 行 Cosby texture-class lookup；它不是连续 Cosby PTF。
- 所有比较限定在 VIC active mask、两路线共同有限的 5′ 格点，不进行插值。

## 任务与工程验收

- SoilGrids predictor job `41843485`：120/120 task 成功。
- build/QA/compare job `41843542`：5/5 task 成功。
- 每区输入均有 24 个 GeoTIFF 和 SHA256 manifest。
- 中间 NetCDF 为 NetCDF4，DEFLATE level 4、shuffle、Fletcher32、原子写出。
- soil 单元测试：46 passed。

## 覆盖完整性

| 区域 | SoilGrids 有效值比例 | 状态 | 解释 |
|---|---:|---|---|
| Amazon | 1.000 | complete_for_tile | SoilGrids 完整；FAO/WISE 仍有少量缺测 |
| Sahara | 1.000 | complete_for_tile | 完整 |
| Himalaya | 1.000 | complete_for_tile | 完整 |
| Siberia | 1.000 | complete_for_tile | 完整，但原生子像元平均覆盖率约 0.906 |
| Indonesia | 0.104 | severely_incomplete_needs_gapfill | 海岸和岛屿缺测主导 |
| Dateline east | 0.000 | empty_no_valid_soilgrids_support | 该 1°窗口无有效 SoilGrids 像元，QA 强制失败 |

结论：SoilGrids 2.0 不能单独覆盖当前 VIC active mask。正式产品必须有显式、可追踪的海岸/岛屿 gap-fill 来源；不能通过降低 QA 门槛把空值静默接受。

## Soil layer 语义

前两层可以同深度比较：

- layer 0：两路线均为 0–0.3 m。
- layer 1：两路线均为 0.3–1.0 m。

第三层不能同深度解释：

- FAO/WISE historical 路线复制第二层 hydraulic properties，并由固定 100 mm storage 和 porosity 反算层厚；代表区第三层厚度约 0.214–0.248 m。
- SoilGrids 路线使用独立 1–2 m predictor，第三层厚度为 1.0 m。

因此 layer 2 差值是 VIC 剖面构造差异和原始 soil 数据差异的混合量，不能标记为“同一深度的数据库差异”。

## 同深度 Ksat 比较

下表为 SoilGrids continuous-Cosby 减去 FAO/WISE 11-class lookup，单位 mm/day。

| 区域 | layer 0 bias | layer 0 MAE | layer 1 bias | layer 1 MAE |
|---|---:|---:|---:|---:|
| Amazon | +1.12 | 23.33 | +56.50 | 79.16 |
| Sahara | +326.17 | 326.17 | +310.49 | 310.49 |
| Himalaya | +327.41 | 327.41 | +327.12 | 327.12 |
| Siberia | +57.15 | 57.15 | +93.82 | 93.82 |
| Indonesia | -96.74 | 96.74 | +2.35 | 58.17 |
| Dateline east | NA | NA | NA | NA |

Sahara 和 Himalaya 的偏差在前两层同时存在，不是第三层映射造成。主要候选原因是 SoilGrids texture 与 FAO/WISE texture-class 的差异，以及 continuous PTF 与 11-class lookup 的差异。Indonesia 的样本极少，不能据此形成区域总体结论。

## 其他参数证据

- Amazon：SoilGrids sand 平均低 13.25 percentage points，silt 高 14.32 points；bulk density 低约 106.6 kg/m3。
- Sahara：sand 高 13.09 points，silt 低 12.91 points；Ksat 系统性显著升高。
- Himalaya：sand 高 8.80 points、silt 高 5.40 points、clay 低 14.35 points；bulk density 高约 167.0 kg/m3。
- Siberia：texture 平均差异较小，但 Ksat 偏差随深度增大。
- FAO/WISE lookup 在局部会产生空间常数，因此相关系数为 0 或 null 时不应解释为 SoilGrids 没有空间信息。

## Ksat 空间聚合敏感性

当前 intermediate 同时保留 arithmetic、geometric 和 harmonic Ksat。六区有数据区域中，geometric/arithmetic 与 harmonic/arithmetic 通常接近 1，但山区局部最低分别约 0.977 和 0.954。该代表区结果不足以替代全球山区敏感性分析。

后续303个全球10° tile QA已完成。主产品冻结使用面积加权算术平均；
几何和调和聚合保留为敏感性诊断，详见`docs/SoilGrids2_Ksat聚合决策.md`。

## 全球最终缺口与默认值决策

SoilGrids2原值、FAO/WISE同格continuous Cosby、FAO/WISE 0.25°内有限近邻以及
历史Nijssen同0.5°父格点之后，仍有28,126个layer-cell（9,454个唯一5′格点）
无法解决。其中73.1%位于少于10,000个5′格点的孤立陆块；纳97.5%位于岛屿、
海岸、湖岸或mask边缘。不采用Nauta/MPR紧急补值，也不扩大数度到数十度的近邻外推。

冻结的第五层fallback为`climate_band_island_coastal_default`：

- tropical：`abs(latitude) < 23.5`；
- temperate：`23.5 <= abs(latitude) < 60`；
- high latitude：`abs(latitude) >= 60`；
- 每个纬度带、每层、每个主要hydraulic/texture变量，使用同一SoilGrids2+continuous
  Cosby候选中有效海岛/海岸参考格点的稳健中位数；
- 参考格点定义为少于10,000格的孤立陆块，或距inactive mask不超过3个5′格点；
- 目标格点属性必须写为`observation_based_at_target_cell=false`；
- `soil_parameter_source_flag=5`，`flag_meaning=climate_band_island_coastal_default`。

默认值必须保存独立JSON manifest，记录参考格点数、变量、层、分组边界、中位数、
输入路径和代码版本。不得将这些默认值描述为目标格点观测。

### 全球执行结果（2026-08-07）

最终fallback阵列`41933140`完成303/303个tile，303/303个机器可读QA均生成：

- 全球active mask共有2,188,551个格点；三层未解析值为0；
- 同0.5°父格点Nijssen回退共31,855个layer-cell，涉及10,680个唯一格点；
- 气候带海岛/海岸默认共28,126个layer-cell，涉及9,454个唯一格点；
- 默认值的逐层数量为9,218、9,454、9,454，与此前未解析缺口严格闭合；
- 未引入Nauta/MPR值。

机器可读汇总为`figures/soil/final_fallback_candidate_v1/soil_final_fallback_global_summary.json`。
验收图包括全球来源、fallback重点区和纬向分布。该候选已满足进入depth/baseflow组装的
参数完整性前置条件，但仍不是最终发布版VIC soil NetCDF。

### 已知限制：fallback与active水体格点重叠

使用独立的2003年MCD12Q1 `LC_Type2`原始class 0水体比例交叉检查后确认，最终
fallback主要发生在当前VIC domain保留、但SoilGrids2陆地mask排除的水体主导格点：

- `historical_nijssen_same_parent`涉及10,680个唯一格点，其中4,662个水体比例不低于
  0.5，3,755个不低于0.9；水体比例中位数为0.128；
- `climate_band_island_coastal_default`涉及9,454个唯一格点，其中7,906个水体比例
  不低于0.5，5,504个不低于0.9；水体比例中位数为0.945；
- 两类合计20,134个格点，其中12,568个水体比例不低于0.5。

因此，尤其是`climate_band_island_coastal_default`，其数值主要是为了满足当前VIC
image-driver active mask内参数完整性和初始化要求，不能解释为目标格点的观测土壤。
MCD12Q1不能识别所有次像元狭窄河道，也不能区分湖泊与海洋，因此上述统计是水体重叠
诊断而非完整河湖分类。当前阶段不据此修改domain、fallback规则或候选产品；该问题作为
已知mask语义限制保留，在最终schema中继续通过source flag和
`observation_based_at_target_cell=false`显式标记。

对应机器可读证据和地图为：

- `figures/soil/final_fallback_candidate_v1/soil_fallback_modis_water_overlap.json`；
- `figures/soil/final_fallback_candidate_v1/soil_fallback_modis_water_overlap.png`。

## Depth/baseflow v4全球验收（2026-08-07）

`soilgrids_depth_baseflow_candidate_v4_final_fallback`的Slurm阵列`41934689`已完成
303/303个tile；303个NetCDF和303个tile QA齐全，所有tile QA均为`ok=true`。
独立全球重算得到：

- canonical active mask内2,188,551个格点的三层`soil_depth`及`Ds/Dsmax/Ws/c`
  均无缺测；
- 第1层固定为0.3 m；第2层范围0.5--4.0 m，中位数1.7 m；
- 第3层范围0.1818--0.2710 m，中位数0.2304 m；
- 总模型有效深度范围0.9818--4.5662 m，中位数2.2359 m；
- 第3层`depth * porosity * 1000 = 100 mm`的全局最大绝对闭合误差为
  `7.63e-6 mm`（float32独立重算口径）；
- canonical active内没有未赋值格点；`Ds/Dsmax/Ws/c`均为历史NIJSSEN2001兼容字段，
  在`GWM=TRUE`时不参与运行时baseflow计算。

发现一个格式/mask问题：v4候选自带`active_mask`本身与canonical no-Greenland domain
一致，但`soil_depth_source_class`及相关depth/baseflow数据变量在4,492个inactive格点
仍有赋值，主要位于Greenland边缘；canonical active内没有漏格点。这些mask外数值不影响上述
canonical统计，但v4 tile不能未经处理直接作为最终文件发布。最终image-driver schema组装
必须重新应用canonical domain mask，并对所有soil/depth/baseflow变量将mask外值统一写为
约定fill value，同时QA强制要求candidate active mask与canonical mask完全一致。

因此v4验收结论为：**canonical active内科学与结构QA通过；需做确定性的canonical mask
修复后方可进入最终产品**。不修改或覆盖v4候选，修复应写入新的组装产品目录。

机器可读QA及地图位于
`figures/soil/depth_baseflow_candidate_v4_final_fallback/`。

## residual moisture 修正（v8）

VIC 初始化试验证明，从无关模板继承 `resid_moist` 在科学和参数语义上均不成立。
也不能为了通过初始化而把它设为零，因为 residual moisture 是 VIC 土壤水迁移中的
含水量下界。

批准的 v8 路线采用 Dropper `DeriveSoilProperties.R` 中归档的 Saxton 持水曲线，
在 1,000,000 kPa 处求 residual。SoilGrids 和 FAO/WISE 格点均先由纹理计算这一
非线性公式，再进行空间聚合；同一 0.5 度父格点的历史回填直接保留 Nijssen
`residual[1:3]`。纬度带岛屿/沿海默认值另行取中位数，并明确标记为目标格点非
观测值。若体积 wilting moisture 低于 residual，仅把 `Wpwp_FRACT` 提升到
`(resid_moist + 1e-6) / porosity`，修改数量写入 QA 元数据。soil depth 继续采用
已批准的 Nijssen-compatible 第三层 100 mm 储水量构造，并明确记录为可调参数而
非观测土层深度。

### v10 Cosby-consistent residual 决定

v8 Saxton residual 保留为方法敏感性对照，不再作为主产品。主路线改用 Nauta MPR
实际执行的 Cosby/Campbell transfer function：
`resid_moist = theta_s * (1000000 kPa / phi_s) ** (-1 / cosby_b)`。
其中 `theta_s`、`phi_s` 和 `cosby_b` 与 field capacity、wilting point 使用完全相同
的 Cosby 参数化。该公式在 SoilGrids 1/480 度工作网格上先计算，再进行深度映射和
5 分聚合；FAO/WISE fallback 同样使用该公式。历史 Nijssen 固定 residual 不进入
主产品。这个决定避免在同一套 hydraulic parameters 中混用 Cosby 与 Saxton 两套
持水曲线。

## Canonical-masked v5最终验收（2026-08-07）

在不覆盖v4的前提下，阵列`41935248`生成
`vic_soil_soilgrids2_cosby_5m_canonical_masked_candidate_v5`：

- 303/303个NetCDF完成；
- 每个tile分别执行canonical-mask QA和effective-depth QA，共606/606个JSON，
  `ok=false`为0；
- 输出`active_mask`与canonical no-Greenland domain完全一致；
- canonical active格点数和候选赋值格点数均为2,188,551；
- canonical active内关键hydraulic、depth和baseflow变量缺测为0；
- mask外`soil_depth_source_class`和其他整型来源标志均为0；所有空间浮点变量均为fill；
- v4中的4,492个inactive赋值已全部清除，mask外来源计数为0；
- 第三层100 mm储水闭合、depth来源统计和baseflow范围与v4 canonical口径结果一致。

v5 tile及QA的SHA-256清单位于
`manifests/soil/soilgrids_canonical_masked_candidate_v5/sha256sums.txt`；最终独立全球QA和
地图位于`figures/soil/canonical_masked_candidate_v5_final_acceptance/`。

当前结论：**v5通过本阶段soil hydraulic + effective depth + baseflow compatibility +
canonical mask验收**。它仍是soil候选分块产品；“最终”仅指本阶段科学和mask验收，不表示
已经完成完整image-driver参数文件schema组装或VIC初始化smoke test。

## Wcr 语义控制

- FAO/WISE historical：`Wcr_FRACT = 0.8 * theta_fc / porosity`。
- 当前 SoilGrids/MPR-style intermediate：`Wcr_FRACT = 0.7 * theta_fc / porosity`。

原始 `Wcr_FRACT` 不可直接比较。机器可读报告同时按共同 0.7 和共同 0.8 重算，以分离经验 multiplier 与 soil/PTF 差异。

## 当前判断

1. SoilGrids 250 m raw data 可以用于构建 VIC soil 参数候选，但不能仅依赖它完成当前全球 active mask。
2. FAO/WISE 与 SoilGrids 路线的差异不是简单分辨率效应；texture 来源和 PTF 类型均改变结果。
3. SoilGrids 垂向 remap 索引和方向通过六个原始深度序列验证，没有发现纬度翻转或 depth reversal。
4. 当前 hydraulic候选已完成gap-fill，但仍不是完整VIC soil文件；depth/baseflow和最终image-driver schema尚需组装QA。
5. 当前已具备执行全球depth/baseflow候选组装的条件；正式发布仍需最终schema、初始化smoke test和地图验收。

## 全球生产前必须决定

1. Ksat 正式采用 arithmetic、geometric、harmonic，还是保留 ensemble。
2. SoilGrids 路线第三层采用独立 1–2 m soil，还是另建 historical-profile-compatible 敏感性版本。
3. `Wcr_FRACT` 正式采用 0.7 还是 0.8；两者必须使用不同产品语义或明确 metadata。
4. SoilGrids 无覆盖的 active cells 使用 FAO/WISE、其他数据库或分级 nearest/background fill；必须输出 gap-fill source flag。

## Factorial PTF 诊断

为分离 raw-data effect 和 PTF effect，使用完全相同的 SoilGrids predictor、texture closure、工作网格、垂向 remap 和空间聚合，分别运行 continuous Cosby 与归档 11-class lookup。下表为 lookup 减 continuous 的 Ksat bias，单位 mm/day。

| 区域 | layer 0 | layer 1 | layer 2 | pure-silt 5′格点 | 无 hydraulic class 格点 |
|---|---:|---:|---:|---:|---:|
| Amazon | -2.46 | -15.57 | -35.92 | 0 | 0 |
| Sahara | -172.70 | -159.86 | -179.80 | 0 | 0 |
| Himalaya | -221.84 | -235.19 | -253.96 | 0 | 0 |
| Siberia | -57.24 | -70.95 | -79.19 | 0 | 0 |
| Indonesia | -48.47 | -65.75 | -64.11 | 0 | 357 |

解释：

- Amazon layer 0 的两种 PTF 基本一致；layer 1 的路线差异主要来自 raw texture/depth information。
- Sahara 的 continuous PTF 相对 lookup 增加约 160–173 mm/day，但仍不能解释 continuous SoilGrids 与 FAO/WISE 之间约 310–326 mm/day 的全部差异；raw-data effect 同样重要。
- Himalaya 的 PTF effect 约 222–235 mm/day，是总差异的主要部分，但仍有约 90–105 mm/day 不能由 PTF 类型解释。
- Siberia 的 PTF effect 可以解释大部分 Ksat 差异。
- Indonesia 的分类缺失来自 SoilGrids coverage，不是 pure-silt policy；不能据此评价 PTF 优劣。

## 全球生产准入门

### 工程生产可启动

满足以下条件后可以提交全球 predictor/intermediate 生产：

1. 冻结 Ksat 聚合、第三层构造、Wcr multiplier 和 gap-fill hierarchy。
2. Indonesia 与 dateline gap-fill pilot 通过，且所有填补值有 source flag、distance/level 和 QA。
3. 用至少一个 10°×10° benchmark 确认 ISRIC VRT 吞吐、失败重试、磁盘量和 Slurm walltime。
4. 将 `latest` URL 对应的 VRT metadata、Code_version、Outputs_version、WoSIS_version 和抓取日期写入 immutable snapshot manifest。

补充工程证据：首次 10° benchmark 的一个 task 在读取约 5.9 MB master VRT 时发生 range-read 中断。全球生产不能让大量 task 无重试地重复读取 `latest` master VRT。必须先验证本地 immutable VRT snapshot、远程 tile 引用和 GDAL HTTP retry 策略。

### 科学产品可发布

全球计算完成后仍需通过：全变量地图、极值/缺测来源、物理约束、气候区统计、与 FAO/WISE 对照、VIC image-driver 初始化 smoke test、water/energy balance 小样本测试。完成计算不等于可以发布。

### 当前时间判断

- 当前尚不能直接启动全球正式产品，因为 gap-fill 和四项科学语义尚未冻结。
- 在四项决策确认后，预计还需一个 gap-fill pilot 和一个 10° benchmark；若两者一次通过，可在约 1 个工作日内提交全球 Slurm 生产。
- 全球运行时长不能从 1°缓存后的代表区任务可靠外推。必须由 10° benchmark 给出，预计量级为数天而不是数小时，且受 ISRIC 远程吞吐限制。

资源约束更新：用户确认单任务内存只要不超过约500 GB即可接受。首次10° build 在32 GB申请下因峰值约26.8 GB RSS加运行时开销触发cgroup OOM，这不构成否决10°分块的理由。后续以64 GB重测，并与5°比较吞吐、任务数、远程稳定性和失败重跑代价；不再以最小RAM作为首要优化目标。

10°重测结果：64 GB申请下 build/QA 成功，耗时8分34秒，MaxRSS约30.3 GB。输出为120×120×3，43200个值全部有效，无 hydraulic ordering 违规，NetCDF4压缩、shuffle、Fletcher32和checksum通过。因此当前实现推荐10°生产分块。用户允许总RAM申请不超过约500 GB；正式build调整为每任务96 GB、最多5并发，总申请480 GB，为OOM和区域差异留出buffer。

当前domain dry-run清单包含303个有active格点的10° tile，active总数精确闭合到2,188,551。对应7272个 predictor layer-tasks。按代表性实测，下载阶段在12并发下约30小时量级，build阶段在不超过约500 GB总内存的条件下最多7个64 GB并发，约6小时量级。含失败重试和QA，完整tile生产预计约2天；该估计不包含最终拼接、全球制图和VIC smoke test。

## Gap-fill pilot 更新

- 同格点 FAO/WISE texture fallback 不能闭合 Indonesia 和 dateline。
- 二级 bounded-nearest pilot 使用 FAO/WISE texture，并仍统一运行 continuous Cosby，不复制归档 hydraulic lookup 值。
- 将最大允许距离从 1°收紧至 0.25°后，两个 pilot 仍完全闭合。
- Indonesia 最大实际距离约 0.118°；75 个 active-layer values 中 45 来自 SoilGrids、6 来自 direct FAO texture、24 来自 nearest FAO texture。
- Dateline 最大实际距离约 0.0833°；9 个 active-layer values 全部来自 nearest FAO texture。
- 第三层 fallback 仍是 copied-subsoil profile，必须保留独立 profile source flag。

0.25°仅是当前代表区通过的候选阈值；需做全球 distance distribution 后才能冻结为正式 policy。

## 下一步建议

- 优先开发分级 gap-fill 原型，在 Indonesia 和 dateline 做失败优先测试。
- 将 Ksat 三种聚合和第三层两种构造作为小规模 sensitivity，不立即扩大为全球多版本生产。
- 增加 texture/PTF factorial comparison：同一 SoilGrids texture 分别运行 continuous PTF 与 11-class lookup，以分离 raw-data effect 和 PTF effect。
