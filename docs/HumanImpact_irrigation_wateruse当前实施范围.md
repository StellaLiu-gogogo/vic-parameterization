# Human-impact `IRRIGATION + WATERUSE` 当前实施范围

> 日期：2026-08-06
>
> 本文定义正式生产前的当前分析范围。它不冻结 MODIS-MIRCA 融合规则或最终
> management `Cv` 时间表达。

## 1. 当前执行线

唯一当前执行配置：

```text
IRRIGATION = TRUE
WATERUSE = TRUE
WOFOST = FALSE
```

候选 vegetation management tiles 仍为：

1. rainfed crop；
2. irrigated non-paddy crop；
3. irrigated paddy crop。

三者必须从同一 cropland master 派生，并逐格满足 cropland 面积守恒。当前阶段
不读取或使用 `Cc`、`crop_veg_class`、`plant_day`、`harvest_day`。

## 2. 正式生产前必须完成的分析

### A. `IRRIGATION + WATERUSE` 合成模型验证

- 单格点、小区域初始化、单步、连续运行与 restart；
- paddy/non-paddy requirement、Ksat、soil moisture、withdrawal、applied、
  leftover、shortage；
- irrigation efficiency 对 withdrawal 与 consumption 的影响；
- groundwater/surface-water 分配；
- rainfed tile 不进入 irrigation mapping；
- vegetation `Cv` 变化时需求按面积响应；
- water balance、energy balance、MPI decomposition 和 restart 一致性。

### B. MODIS cropland 面积分析

- raw class 12；
- raw class 14；
- raw 12 + raw 14；
- mosaic 25%、50%、75% crop share；
- 年度变化、阈值影响、全球/洲际/重点农业区地图和统计。

### C. MIRCA management 面积分析

- 2000、2005、2010、2015；
- irrigated/rainfed；
- irrigated rice/paddy 与 irrigated non-paddy；
- monthly simultaneous growing area；
- physical occupation 与 harvested/multiple-season area 的区别；
- 超过 land area、沿海格点、缺测、单位和 grid registration。

23 crops、subcrop 和 calendar 当前仅允许登记数据集级与文件级 provenance，
不提取 calendar 特征、不聚类、不映射 WOFOST 参数，也不据此建立 crop classes、
vegetation tiles 或月度 calendar forcing。

### D. MODIS-MIRCA 公平比较与融合敏感性

- 对 2005、2010、2015 比较所有 MODIS mosaic 情景；
- difference、ratio、存在性分类和 MIRCA fraction 分层；
- MODIS-only、MIRCA-only 和异常 composition fallback 候选；
- 所有候选保持 `sum(management crop Cv) = MODIS cropland Cv`；
- 全球、洲际及重点农业区 QA 图。

### E. WATERUSE 数据契约

- irrigation efficiency 来源、年份、单位与有效范围；
- groundwater fraction 来源及 paddy 被源码强制为 0 的后果；
- surface/groundwater availability；
- renewable/nonrenewable withdrawal 与 pumping；
- routing、dam、local/remote withdrawal 的接口和时间顺序；
- forcing 时间分辨率、缺测、边界年份与未来外推。

### F. Version A 时间表达

必须比较并由用户冻结：

- static management fractions；
- annual dynamic management fractions；
- 如研究问题确需季节面积，再单独评估 monthly management `Cv`。

由于 WOFOST 关闭时 calendar 不生效，不能用 MIRCA `Cc` 代替 management `Cv`
forcing。

## 3. 当前明确延期

以下内容只保留计划，不进行分析、代码生产、参数生产、Slurm 运行或 VIC smoke：

- `IRRIGATION + WATERUSE + WOFOST`；
- `WOFOST_DIST_SEASON=FALSE/TRUE` 对照；
- crop calendar 特征分析和聚类；
- WOFOST crop parameter inventory；
- Version B crop grouping；
- 多 crop classes 共享 vegetation tile 的数值试验；
- WATERUSE 与 WOFOST management irrigation 双入口试验。

## 4. 当前建议执行顺序

根据 2026-08-14 用户决策，先推进 human-impact 各组件参数生产；在大部分参数完成后再集中进行更多 smoke test：

1. 完成 irrigation parameter candidate 及组件级 QA；
2. MODIS raw 12/14 inventory；
3. MIRCA management inventory；
4. 正式逐格点面积比较；
5. cropland master fallback 敏感性；
6. WATERUSE 数据契约及参数生产；
7. 冻结 Version A static/dynamic 表达并组装 human-impact bundle；
8. 运行 `IRRIGATION + WATERUSE` 最小合成、耦合和更完整的 smoke matrix；
9. 根据集成 QA 决定各 candidate 的 production promotion。

irrigation parameter candidate v1 已完成组件级 schema、坐标、范围、缺测、来源重叠域和 class mapping QA。当前未运行 image-driver smoke 属计划延期，不是组件生产阻塞；但在集成 smoke 通过前不得切换正式运行配置或声明完整 human-impact bundle 可用于生产模拟。
