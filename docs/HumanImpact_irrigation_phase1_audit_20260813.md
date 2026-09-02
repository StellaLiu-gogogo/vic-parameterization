# Human-impact irrigation parameter 生产线第一阶段审计

> 日期：2026-08-13
>
> 范围：只做只读审计落点，不冻结最终 irrigation parameter 产品，不生成生产级参数文件。

## 1. 当前已确认的正式执行组合

当前 `vic_parameter` 里的正式 human-impact 执行边界与运行配置一致：

- `IRRIGATION = TRUE`
- `WATERUSE = TRUE`
- `WOFOST = FALSE`

对应的三类 management tile 仍为：

- `rainfed crop`
- `irrigated non-paddy crop`
- `irrigated paddy crop`

当前版本不使用 `Cc`、`crop_veg_class`、`plant_day`、`harvest_day`。

## 2. 已确认的 class / schema 契约

当前正式 16-class 契约已在 `vic_parameter` 内冻结为：

- `12 = rainfed crop`
- `13 = urban`
- `14 = irrigated non-paddy crop`
- `15 = irrigated paddy crop`
- `16 = barren`

同时 irrigation plugin 仅映射 vegetation classes 14 和 15，且：

- `veg_class = [14, 15]`
- `paddy = [0, 1]`

rainfed class 12 不进入 irrigation mapping。

参考文件：

- [/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/version_a_16class_contract.json](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/version_a_16class_contract.json)
- [/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/docs/HumanImpact_VersionA_16class接口契约.md](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/docs/HumanImpact_VersionA_16class接口契约.md)

## 3. 已确认的源码接口锚点

权威源码基线已经在现有 source audit 中锁定到：

- git root: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- source root: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic`
- branch: `modflow_coupled`
- commit: `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`

已确认的关键路径包括：

- `plugins/general/src/plugin_setup.c`
- `plugins/general/src/plugin_simulation.c`
- `plugins/irrigation/src/irr_init.c`
- `plugins/irrigation/src/irr_use.c`
- `plugins/irrigation/src/irr_run.c`
- `plugins/crops/src/crop_init.c`
- `plugins/crops/src/wofost_init.c`
- `plugins/crops/src/crop_update_step_vars.c`
- `plugins/crops/src/crop_run.c`
- `plugins/crops/src/crop_adjust_requirement.c`

参考文件：

- [/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/source_audit/vic_wur_crop_irrigation_source_audit_20260806.json](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/source_audit/vic_wur_crop_irrigation_source_audit_20260806.json)
- [/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/docs/VIC-WUR_crop_irrigation源码契约审计.md](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/docs/VIC-WUR_crop_irrigation源码契约审计.md)

## 4. 当前运行配置引用

旧 human-impact 测试配置明确引用了独立 irrigation parameter 文件：

- `IRRIGATION_PARAMETERS = /lustre/backup/WUR/ESG/marin052/irrigationParameters/output/irrigationParameters.nc`
- `PARAMETERS = /lustre/backup/WUR/ESG/marin052/parameters/vic_global_5min_params_nogl_MIRCA_NNfilled_nvegUpdated_rootreset2_dpfixed_Jan2015Cv_v2.nc`

这说明 irrigation parameter 是与主 `PARAMETERS` 文件分离的独立静态产品，不应和 water-use forcing 混为一类。

参考文件：

- [/lustre/nobackup/WUR/ESG/liu297/vic_global/02oc_humanimpact/00Test/03config/vic_config.txt](/lustre/nobackup/WUR/ESG/liu297/vic_global/02oc_humanimpact/00Test/03config/vic_config.txt)

## 5. 当前已知的 legacy 风险

已明确需要重新审计而不是直接沿用的 legacy 线索包括：

- Marin 旧参数文件及其生成链
- Liu 旧 global 5' / Indus human-impact 参数
- Droppers 原始 VIC_support 生成链
- 旧 30' / 5' irrigation parameter 中的 class 假设、paddy/non-paddy 语义和 metadata 不一致风险

当前阶段不把 Marin 文件视为科学依据，只把它们当作接口和引用追踪对象。

## 6. 第一阶段 inventory 现状

已具备的 inventory / manifest 线索：

- 参数 schema manifest
- source audit manifest
- 16-class contract
- 现行 human-impact configuration
- irrigation / wateruse 设计文档
- legacy irrigation parameter 生成脚本与 30' / 5' 两级 NetCDF
- 文件级路径、大小、有限大小文件 checksum 和 NetCDF schema 清单
- 当前配置开关与实际文件引用追踪

机器可读结果：

- `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_inventory_phase1.json`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_legacy_numeric_audit_phase2.json`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_efficiency_gap_audit_phase3.json`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_efficiency_fill_strategy_audit_phase4.json`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/human_impact/irrigation_parameter_candidate_v1_qa.json`

### 6.1 legacy 文件实测结论

扫描 Liu、Droppers 和 Marin 相关目录后，确认独立静态 irrigation parameter NetCDF 候选仅有 Marin 两份：

- 30' 输入：`irr_class=2, lat=360, lon=720`，`veg_class=[12,13]`，`paddy=[0,1]`
- 5' 输出：`irr_class=2, lat=1680, lon=4320`，`veg_class=[12,14]`，`paddy=[0,1]`

因此两份文件都不满足当前 16-class 契约要求的 `veg_class=[14,15]`，不得直接作为正式生产源。

5' legacy 输出还存在以下接口风险：

- `veg_class`、`paddy` 和 `groundwater_fraction` 的 `_FillValue` 被写成反向字符串属性 `eulaVlliF_`
- 不包含 `irrigation_offset`
- 生成脚本写明的 groundwater fraction 上游路径已不存在；Marin 目录存在同名 2015 文件，但只能标记为 surviving candidate，不能在无 checksum 或生成记录证明时断言为同一源

当前配置明确为 `OFFSET_IRRIGATION=FALSE`，所以缺少 `irrigation_offset` 不阻塞该配置运行；若未来启用 offset，必须补充该变量并重新校验。

大量逐年 `irrigationGroundwaterFraction_*.nc` 属于 water-use forcing 或其来源链，不属于独立 irrigation static parameter 产品，inventory 中保持角色隔离。

### 6.2 第二阶段网格与数值审计

> **后续勘误（2026-08-18）**：本节记录的是 legacy/v1 的原始数值口径，
> 不是现行 VIC 输入建议。后续源码契约核查确认 VIC 需要 (0,1] 的常规效率；
> 现行候选 v2 已对 v1 逐格取倒数。下面关于 legacy 定义和缺口的事实仍有效，
> 但“不应按 0 到 1 fraction 处理”的生产结论已废止。

自动审计确认：

- legacy irrigation 5' 输出、现存 2015 groundwater candidate 和正式 `vic_global_5min_nogl` 参考参数的 `lat/lon` 坐标逐值完全一致；最大绝对坐标差为 0
- legacy `landmask.nc:mask` 与正式参数 `run_cell` 没有 CDO 报告的数值差异，活动格点数均为 2,188,551
- legacy irrigation 输出中的 `groundwater_fraction` 与现存 2015 groundwater candidate 没有 CDO 报告的数值差异
- 两份 groundwater 变量的 NaN 数均为 0
- legacy `irrigation_efficiency` 的有效值范围为 1.3889 到 4.3478，符合 Droppers 源码中 `1 / (Efficiency / 100)` 的定义；该口径用于追溯上游，但不能直接作为 VIC 的现行效率输入
- legacy `irrigation_efficiency` 含 8,651 个 NaN，且 8,651 个全部位于活动陆地格点

efficiency 的权威 legacy 生成逻辑位于：

- `/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Transform/Irrigation/CreateIrrigationEfficiency.R`

该脚本以 FAO Frenken 2012 subregion efficiency 为源，先计算 withdrawal / requirement ratio，再聚合到 30'。Marin 5' 更新脚本执行 conservative remap，但未对活动格点 NaN 制定填补规则。因此正式重建不能只修复 class 与 `_FillValue`；还必须冻结可解释、可复现的 efficiency 缺口处理规则。

### 6.3 efficiency 缺口根因

8,651 个活动 5' 缺口占活动域的 0.3953%，映射到 2,429 个唯一 30' 父格点。审计确认：

- 8,651 个缺口对应的 30' source 值全部为 NA，有限值为 0 个
- 2,429 个父格点对应的 5x5 个 6' subregion block 全部没有有效 subregion；不存在 partial block 或 complete block
- 6' subregion 栅格共有 23 个 ID，FAO efficiency 表完整覆盖全部 23 个 ID，没有 table lookup 漏项
- nearest-neighbour 30'→5' 重映射仍产生相同的 8,651 个活动缺口
- bilinear 重映射将活动缺口扩大到 80,841 个，不适合作为缺口修复方法

因此根因是正式 landmask 与 Droppers country/subregion 覆盖在海岸、岛屿和高纬区域不一致，而不是 Marin conservative remap 本身。缺口遍布全球，较集中的 20°x10° tile 包括东南亚/西太平洋、东亚、加勒比及高纬北美；不能用单一区域常数解释。

### 6.4 填补策略敏感性

已完成两个仅诊断候选，manifest 明确标记为 `diagnostic_only_not_approved_for_production`：

- nearest valid 30' efficiency：缺口区未加权均值 1.98784，面积加权均值 2.07661
- 4-neighbor distance weighted：缺口区未加权均值 1.99126，面积加权均值 2.08091

两者均保持合法范围 1.38889 到 4.34783，但逐格 `nearest - distance` 差值范围为 -1.16443 到 0.777174。全局均值接近不能替代局地判断；该阶段未自动选择策略，后续在用户授权继续后才按 nearest-valid 生成 candidate v1。

### 6.5 candidate v1 构建与 QA

在用户授权继续后，采用 nearest-valid 方案生成了未晋升候选：

- config：`configs/human_impact/irrigation_parameter_candidate_v1.yaml`
- output：`outputs/human_impact/irrigation_parameter_candidate_v1/irrigationParameters_5min_candidate_v1.nc`
- status：`candidate_not_promoted`
- SHA-256：`a95918d3f089eff86330505195801b2d053283ef74f60b626e57b297143ac5fd`

构建仅替换 legacy efficiency 的 8,651 个 NaN；其余 legacy 有限格点保持不变。候选 QA 全部通过：

- dimensions 为 `irr_class=2, lat=1680, lon=4320`
- `veg_class=[14,15]`，`paddy=[0,1]`
- `groundwater_fraction` 和 `irrigation_efficiency` 均为二维 `(lat,lon)`
- 坐标与正式 `vic_global_5min_nogl` 参数逐值一致
- 两个空间变量 NaN 数均为 0，缺测数均为非活动域的 5,069,049
- groundwater 范围 0 到 1，且与 2015 source 无报告数值差异
- efficiency 范围 1.3889 到 4.3478，legacy 原有限格点无报告数值差异
- 不再包含 `eulaVlliF_` 错误属性

候选不含 `irrigation_offset`；当前 `OFFSET_IRRIGATION=FALSE`，符合现行执行组合。该候选尚未替换任何运行配置，也没有晋升为 production。

尚未完成的生产前比较：

- surviving 2015 groundwater candidate 与脚本声明但已丢失路径之间的 checksum 溯源证明
- candidate v1 的 VIC-WUR image-driver smoke run（按用户决策延后到大部分 human-impact 参数完成后）
- production promotion 决策及运行配置切换
- 正式重建产品与 legacy 文件的 numerical / mask difference

## 7. 下一步建议

1. 保持 candidate v1 和其 QA manifest 不变，仅作来源与差异审计；运行配置不得引用 v1。
2. 后续测试使用 `irrigation_parameter_candidate_v2_efficiency_corrected`；完成正式
   `IRRIGATION=TRUE + WATERUSE=TRUE` integration smoke 后再决定 promotion。
3. 大部分 human-impact 参数完成后，统一准备最小初始化、短时段和耦合 smoke matrix。
4. smoke run 通过后再决定是否将 candidate v2 晋升为 production，并更新正式运行配置。
