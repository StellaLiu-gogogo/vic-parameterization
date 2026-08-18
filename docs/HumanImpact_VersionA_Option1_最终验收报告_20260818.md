# HumanImpact Version A Option 1 最终验收报告

## 1. 验收结论

**验收通过。**

Option 1 被验收为 `vic_parameter` 工程中全球 5 arcmin HumanImpact
Version A 16-class vegetation/land-use 的推荐正式产品线。

正式产品定义为：

> 2003--2022 annual dynamic land-use area (`Cv`) + monthly dynamic vegetation
> properties (`LAI`, `fcanopy`, `albedo`).

三类 crop 的 `Cv` 在每个日历年内部各自保持恒定：

- class 12：rainfed crop；
- class 14：irrigated non-paddy crop；
- class 15：irrigated paddy crop。

三类 crop 的面积可在相邻年份间变化。年内生长季变化由 monthly dynamic
`LAI`、`fcanopy` 和 `albedo` 表达，休耕月份不把 crop 面积转入 class 16。

## 2. 正式产品

### 2.1 16-class parameter bundle

`outputs/human_impact/version_a/v1/vic_global_5min_HumanImpact_VersionA_16class_soil-v10_root-b_v3.nc`

- 75 个 VIC 参数变量；
- `veg_class = 1..16`；
- class 16 为最后一类 barren/bare soil；
- soil 使用 v10；
- root 使用 Root-B Zeng2001；
- vegetation component 使用 B4 static vegetation v4；
- bundle 数值 lineage 和变量属性均通过逐变量精确比较。

### 2.2 Annual dynamic land-use forcing

`work/human_impact/landuse_forcing_v5/coverage_VersionA_v5_YYYY.nc`

- 年份：2003--2022，共 20 个文件；
- 每年包含一套 16-class annual `Cv`；
- O1 运行接口把该年度 `Cv` 重复为 12 个月；
- 同一年内 class 12、14、15 的 `Cv` 分别不变；
- 年度之间允许 land-use fraction 变化；
- 每个 active cell 的 16 类面积闭合为 1。

### 2.3 Monthly vegetation-history forcing

`outputs/human_impact/version_a/monthly_veghist/v1/HumanImpact_VersionA_16class_monthly_veghist_YYYY.nc`

- 年份：2003--2022，共 20 个文件；
- 每年 12 个 monthly records；
- dynamic variables：`lai`、`fcanopy`、`albedo`；
- active allocated tile 缺值数为 0；
- inactive tile 保持 fill；
- 三个变量均通过物理范围 QA。

## 3. 16-class 语义

| Class | 语义 |
|---:|---|
| 1--11 | natural VIC classes；class 11 保留为空 |
| 12 | rainfed crop |
| 13 | urban |
| 14 | irrigated non-paddy crop |
| 15 | irrigated paddy crop |
| 16 | barren/bare soil，VIC 最后一类 bare tile |

Crop classes 12、14、15 共享 parent-crop 静态植被参数；三者的区别来自
land-use fraction 和后续 management/irrigation 接口，而不是未经审计的独立
vegetation-library 参数。

## 4. 验收证据

### 4.1 Parameter completeness

权威报告：

`manifests/human_impact/version_a_16class/B5_static_vegetation_16class_v4_QA.json`

通过项包括：

- `Cv` closure；
- positive allocation mask 与 union 一致；
- `Nveg` 与非 bare union 一致；
- root、canopy、aerodynamic 和 vegetation-library 字段完整；
- 非 bare root fraction 闭合；
- bare root 为零；
- crop classes 12、14、15 静态参数 identity。

### 4.2 Complete-bundle lineage

权威报告：

`manifests/human_impact/version_a_16class/B6_complete_bundle_v3_QA.json`

结果：

- variable count：75，pass；
- dimensions：pass；
- class axis：pass；
- exact numerical lineage：pass；
- exact variable attributes：pass；
- mismatched variables：0；
- attribute mismatches：0。

### 4.3 Monthly vegetation history

权威报告：

`manifests/human_impact/version_a_16class/B7_monthly_veghist_YYYY_v1_QA.json`

2003--2022 共 20 份年度 QA 全部 pass。每年均检查 dimensions、class axis、
time axis、active finite、inactive fill 和 physical ranges。

### 4.4 VIC runtime smoke

2020 Ganges 4x4 bounded smoke 使用 full-energy、close-energy 和 monthly
land-use forcing 接口完成全年 366 天运行。

O1 数值结果：

- 最大绝对水量残差：`1.9804e-6 mm`；
- 最大绝对能量残差：`3.0562e-6 W m-2`；
- 无 class lookup、root、dimension 或 allocation 初始化错误；
- 无 active vegetation-history 缺值导致的运行失败。

权威报告：

`manifests/human_impact/monthly_landuse_option2_v1/bounded_vic_o1_o2_2020_QA.json`

2018--2022 连续对照进一步证明 O1 最大绝对水量残差为
`1.0076e-5 mm`、最大绝对能量残差为 `3.0455e-6 W m-2`。该连续试验使用
expanded-union 参数以保持 O1/O2 控制条件一致，结果用于支持 O1 状态稳定性，
不替代 v3 bundle 的 exact-lineage QA。

## 5. Option 2 边界

Option 2 不属于本次正式基线验收。其完整文件继续保留为 sensitivity/
experimental product。

Option 2 的 monthly crop-to-barren 转换通过文件级 QA和能量守恒检查，但在
2018--2022 连续试验中产生与月界 tile 转换同步的水量状态迁移残差：最大
`7.952e-3 mm`，超过 Gate R-04 的 `1e-3 mm` 容差。因此不得用 Option 2
替代 Option 1 baseline。

## 6. 验收范围外

本报告只验收 Version A vegetation/land-use 产品及其 VIC forcing 接口，不验收：

- WATERUSE 取水量、供水网络或 pumping capacity；
- irrigation demand/withdrawal 全链路；
- WOFOST crop groups、calendar、plant/harvest day；
- routing、groundwater 或 MODFLOW 产品；
- 2022 年之后的 land-use extrapolation。

这些能力必须使用各自独立的产品、配置和 QA 门禁，不得由本报告推定通过。

## 7. 发布判定

- **Option 1：accepted / recommended production baseline**；
- **Option 2：sensitivity / experimental only**；
- **Version B/WOFOST：未启动正式产品验收**。

验收日期：2026-08-18。
