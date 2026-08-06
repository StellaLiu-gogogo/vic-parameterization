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

## Wcr 语义控制

- FAO/WISE historical：`Wcr_FRACT = 0.8 * theta_fc / porosity`。
- 当前 SoilGrids/MPR-style intermediate：`Wcr_FRACT = 0.7 * theta_fc / porosity`。

原始 `Wcr_FRACT` 不可直接比较。机器可读报告同时按共同 0.7 和共同 0.8 重算，以分离经验 multiplier 与 soil/PTF 差异。

## 当前判断

1. SoilGrids 250 m raw data 可以用于构建 VIC soil 参数候选，但不能仅依赖它完成当前全球 active mask。
2. FAO/WISE 与 SoilGrids 路线的差异不是简单分辨率效应；texture 来源和 PTF 类型均改变结果。
3. SoilGrids 垂向 remap 索引和方向通过六个原始深度序列验证，没有发现纬度翻转或 depth reversal。
4. 当前 SoilGrids intermediate 不是完整 VIC soil 文件，缺少最终 soil depth、baseflow、Dsmax/Ds/Ds/Ws 语义绑定及 gap-fill。
5. 现在不具备启动全球正式生产的科学条件，但已具备扩大代表区诊断和开发 gap-fill policy 的工程条件。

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
