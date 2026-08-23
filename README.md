# VIC-WUR global 5 arc-minute parameterization

> 状态更新：2026-08-12
> 当前阶段：natural bundle 的主要空间参数已接近齐备，但最终参数文件尚未组装发布；human-impact crop 路线已有候选产品，其余人类影响模块仍待建设。

本仓库用于以可复现、可审计的 Python 工作流生成 VIC-WUR 全球 5 arc-minute
natural 与 human-impact 参数。原有 `vic_global` 文件和外部参考目录只作为只读输入；
本工程不覆盖任何既有参数文件。

## 固定空间与时间约定

- 网格：全球 5 arc-minute 经纬网格，`lat=1680`、`lon=4320`。
- 纬度范围：约 −56° 至 84°。
- Domain：no-Greenland，当前 active cells 为 2,188,551。
- MODIS vegetation 时段：2003–2022。
- MODIS land cover：MCD12Q1 `LC_Type2`，映射为 VIC-14。
- 动态 vegetation：240 个逐月时间步；静态版本：12 个月多年气候态。
- NetCDF：NetCDF4 无损压缩、chunking、shuffle；正式产品须通过 schema、范围、
  coverage、mask、日期线和空间地图检查。

## 不可违反的规则

1. 不修改或覆盖任何原始数据、参考参数文件和已有 `vic_global` 产品。
2. 新结果只写入本工程的 `work/`、`cache/`、`candidates/`、`outputs/`、
   `logs/`、`diagnostics/` 等目录。
3. 生成器默认拒绝覆盖已有产品；新方案应使用新的版本化路径。
4. 大内存或全球生产任务通过 Slurm 执行。
5. 产品通过 staged QA 后才允许原子发布。
6. MODIS HDF 只有在年度聚合、拼接、物理 QA 和清理资格审计全部通过后才可删除。
7. 原始数据、中间产品、逐 tile inventory 和自动生成图件不进入 Git；仓库只保存
   代码、配置、文档、schema 和 compact acceptance evidence。

## 当前产品状态

| 模块 | 当前状态 | 主要结论或遗留事项 |
|---|---|---|
| Domain / mask | 固定输入 | no-Greenland，−56° 至 84°；最终 bundle 继续沿用该 canonical mask。 |
| Cv / land cover | 已验收 | MCD12Q1 `LC_Type2` → VIC-14；去除水体，`Cv > 0.001` 后逐格归一化。 |
| LAI / NDVI / fcanopy | 已验收 | static 与 dynamic 两套均完成；采用 strict-first / usable-fallback 和显式 provenance，active 范围 unresolved=0。 |
| Albedo | 已正式验收 | 2003–2022 static/dynamic VIC-14产品已冻结；主方案采用MODIS-observed barren，固定`0.2`保留为Dropper兼容敏感性候选。 |
| Soil | v10 已验收 | SoilGrids 2.0 + continuous Cosby + audited fallback；全球 VIC image-driver smoke test 通过。尚未证明水文性能优于 MPR。 |
| Snow bands | 已验收 | HydroSHEDS 30 arcsec DEM；1000 m 间隔、最多 8 bands，全球实际最大 5；保留负高程。 |
| Routing | v1.0.0 已发布 | 最终 5′ routing 参数、manifest、checksum 和科学评估均已生成。 |
| FILE decomposition | v1.0.0 已发布 | 与 routing 一致的 256-group decomposition 已生成。 |
| Root parameters | 暂用基础路线 | 计划先采用植被类型特异的原始 root 参数；后续再细化，尚需纳入最终 assembler。 |
| Natural bundle | 尚未组装 | 等待 Albedo 最终验收、root 接口锁定和 assembler 变量级契约检查；之后执行 water/energy-balance smoke tests。 |
| Human-impact crop | 候选产品完成 | MIRCA-OS v2 与 MODIS cropland reconciliation、rainfed/irrigated、paddy/non-paddy 管理分类已有代码和 2003–2022 candidate-L 产品。 |
| Human-impact dam / reservoir | 候选产品完成 | 基于 GDW v1.0 的四档 dam 参数（T1_core / T2_standard / T3_extended / T4_dense）已生成，16 项 VIC 插件契约检查全部通过；推荐 `T3_extended` 用于大规模跑。集成 smoke 待做。 |
| 其他 human impacts | 部分实施 | Irrigation parameter candidate v1 已完成组件级 QA，集成 smoke 按计划延后；water use、land-use forcing、pumping capacity 和最终 human bundle 尚未完成。Climate forcing 暂不在本工程范围内。 |

## 已验收 vegetation 契约

最终 vegetation 使用 VIC-14 映射：

- raw class 0（水体）排除；
- raw 1–11 → VIC 1–11；
- raw 12 与 14 合并为 VIC cropland class 12；
- raw 13 → VIC urban class 13；
- raw 15 → VIC barren class 14。

LAI、NDVI 和 fcanopy 的缺测处理优先级为：

```text
strict direct
  -> usable direct fallback
  -> same-cell / same-class / same-calendar-month climatology
  -> neighbouring-cell same-class climatology
  -> global same-class same-month median
  -> approved barren physical rule
  -> unresolved
```

NDVI 是生成和审计 fcanopy 的上游变量，VIC 不直接读取 NDVI。fcanopy 当前按线性
关系生成：`clip((NDVI - 0.1) / 0.7, 0.01, 1.0)`，裸地使用显式物理值 0。

详细验收见：

- [LAI / NDVI / fcanopy VIC-14 正式验收](docs/LAI_NDVI_VIC14正式验收.md)
- [LAI / NDVI 缺测填补契约](docs/LAI_NDVI_fcanopy缺测填补契约.md)
- [裸地 Albedo 与 Nveg 源码追踪](docs/裸地Albedo与Nveg源码追踪.md)
- [MODIS albedo VIC-14 gap-fill与裸地方案契约](docs/MODIS_albedo_VIC14_gapfill与裸地方案契约.md)
- [MODIS albedo VIC-14 2003–2022正式验收](docs/MODIS_albedo_VIC14_2003_2022正式验收.md)

Albedo正式产品为：

- `outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`；
- `outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc`。

Albedo使用独立于LAI/NDVI的MCD43A3 QA与gap-fill证据。互斥顺序为strict、usable
新增、同格同类同月气候态、最大500 km球面最近同类月气候态、5度有符号纬度带、
全球同类同月支持度加权统计。500 km是最近邻接受上限，不是500 km窗口平均。
正式checksum和验收证据见
`manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_formal_acceptance_2003_2022.json`。

## Soil v10 契约

当前正式 soil 候选采用 SoilGrids 2.0 的 sand、silt、clay 和 bulk density，应用
continuous Cosby/Campbell transfer functions，并依次使用 FAO/WISE、历史 Nijssen
同父格点和显式标记的 island/coastal defaults 补足覆盖。soil depth 是 VIC
model-effective depth，不应解释为观测基岩深度。

`Ds/Dsmax/Ws/c` 的实际语义由 VIC `BASEFLOW` 配置决定；当前文件按
`NIJSSEN2001` 语义记录。若改变 `BASEFLOW`、`GWM`、soil depth 或 transfer
function，必须产生新版本并重新 QA。

详细说明见：

- [SoilGrids2-Cosby-residual v10 正式验收](docs/SoilGrids2_Cosby_residual_v10正式验收.md)
- [SoilGrids2 生产线总览](docs/SoilGrids2_生产线总览.md)
- [VIC baseflow 语义证据](docs/VIC_baseflow语义证据表_image_driver.md)

## Human-impact crop 路线

当前 crop 工作流首先保证对灌溉需求有物理意义的 management tiles：

- rainfed；
- irrigated non-paddy；
- irrigated paddy。

更多 crop-type 分组只有在具备不同 crop calendar、root、phenology、irrigation 或
WOFOST 参数时才有意义。当前仓库已包含 MIRCA-OS v2 时间映射、MODIS cropland
约束、reconciliation、candidate-L 和敏感性产品；这些仍不是完整 human-impact
bundle。

设计文档：

- [MODIS、MIRCA 与 crop calendar 设计](docs/HumanImpact_crop_MODIS_MIRCA与crop_calendar设计.md)
- [Version A 16-class 接口契约](docs/HumanImpact_VersionA_16class接口契约.md)
- [Crop 后续实施计划](docs/HumanImpact_crop后续实施计划_等待albedo.md)
- [VIC-WUR crop/irrigation 源码契约审计](docs/VIC-WUR_crop_irrigation源码契约审计.md)

## Human-impact dam / reservoir 路线

VIC-WUR `DAMS TRUE` 按 `dam_class` 索引大坝：保留 N 个大坝就需要长度为 N 的
`dam_class` 维。本工程提供四档精细程度，共用 `INSTREAM` 与 `DOR_PC >= 10`，
仅在 GDW 质量与库容阈值上分级：

| tier | QUALITY <= | CAP_MCM >= | dam_class | 占 GDW 河道内库容 |
|---|---|---|---|---|
| `T1_core` | 3 | 500 | 1 203 | 78.6% |
| `T2_standard` | 3 | 100 | 3 420 | 85.1% |
| `T3_extended` | 4 | 20 | 7 982 | 90.5% |
| `T4_dense` | 4 | 5 | 14 291 | 91.5% |

`T1_core` 复现历史 `q3cap500`，`T3_extended` 复现历史 `q4cap20`。

```bash
sbatch slurm/build_dam_parameter_candidate.slurm            # 全流程
sbatch slurm/build_dam_parameter_candidate.slurm T3_extended
```

文档：

- [Dam 参数分级重建](docs/HumanImpact_Dam参数分级重建_20260819.md)
- [Dam 参数分级对比表](docs/HumanImpact_Dam参数分级对比表.md)
- 配置：[`configs/human_impact/dam_parameter_tiers_v1.yaml`](configs/human_impact/dam_parameter_tiers_v1.yaml)

## 仓库结构

```text
src/vic_parameter/   可复用的 Python 参数化模块
tools/               生产、审计、组装和绘图入口
slurm/               全球生产与 QA 作业脚本
tests/               单元测试和契约测试
docs/                科学决策、源码追踪、验收和实施计划
manifests/           compact schema、source audit 和 acceptance evidence
configs/             冻结配置与变量映射
cache/               可重建下载缓存（Git ignored）
work/                中间产品（Git ignored）
candidates/          候选参数产品（Git ignored）
outputs/             发布或阶段性产品（Git ignored，少量版本说明除外）
diagnostics/         自动生成诊断结果（Git ignored）
figures/             自动生成 Cartopy QA 图（Git ignored）
logs/                Slurm 和生产日志（Git ignored）
```

## 环境与验证

主要 Python 环境为 `vic_global`；NCO/CDO 操作可使用 `nco_env`。示例：

```bash
conda run --no-capture-output -n vic_global pytest -q
```

全球生产任务应通过对应的 `slurm/*.slurm` 提交。所有正式运行都应保留 compact
manifest、checksum、源数据版本、配置和代码 commit；不要把本地绝对路径或某次
Slurm job ID 当作唯一 provenance。

## 距离可运行 natural bundle 的剩余步骤

1. 锁定 root 参数接口，以及 static/dynamic vegetation 对 `Nveg` 和 vegetation
   history 的装配规则。
2. 编写并运行 natural bundle assembler，按变量契约合并 domain、soil、terrain/
   snowband、vegetation、routing-compatible metadata 和必要模板字段。
3. 对最终 NetCDF 执行 schema、mask、维度、fill value、压缩、物理范围和 checksum QA。
4. 使用 VIC image driver 分别执行 static/dynamic vegetation 的 cold-start、短期
   water-balance 和 energy-balance smoke tests。
5. 只有上述检查全部通过后才发布版本化 natural parameter bundle；不得覆盖旧产品。

项目的详细历史和科学理由保存在 `docs/`。README 只描述当前稳定状态，不再作为
Slurm 实时监控日志。
