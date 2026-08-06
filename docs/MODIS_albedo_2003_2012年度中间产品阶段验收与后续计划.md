# MODIS albedo 2003–2012年度中间产品阶段验收与后续计划

更新日期：2026-08-04

说明：项目目标和MCD43A3年度生产从2003开始；当前工程中不存在2002年全球
albedo年度产品、下载清单或正式输出。本文的早期年度检查范围因此为2003–2006。

## 验收范围与结论

本次验收对象是 MCD43A3 Collection 6.1 shortwave white-sky albedo 的年度全球
5 arc-minute class-conditioned **直接观测中间产品**，不是最终 VIC-14 albedo。

2003–2012 的 frozen inventory、逐 tile 下载报告、288-tile 月聚合、全球拼接、
coverage QA、physical QA 和 cleanup eligibility audit 均完整。相关 Slurm 队列为空；
2007–2012 新生产链及 2007 h18v06 损坏 HDF 修复链最终均为 `COMPLETED`。

阶段结论：**2003–2012 年度直接观测基线条件通过；最终 VIC 产品不通过/尚未构建。**

## 年度状态矩阵

证据来自 `sacct`、逐 tile JSON、年度 audit、aggregation report、全球 NetCDF、
global QA JSON/NetCDF 和 cleanup eligibility JSON。

| 年份 | inventory | 下载 | 下载验证 | tile聚合 | 聚合验证 | 全球拼接 | QA | dynamic-ready | cleanup-ready |
|---|---|---|---|---|---|---|---|---|---|
| 2003 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2004 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2005 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2006 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2007 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2008 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2009 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2010 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2011 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2012 | PASS | PASS | PASS 288/288 | PASS 288/288 | PASS | PASS | PASS | NO | PASS* |
| 2013 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2014 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2015 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2016 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2017 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2018 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2019 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2020 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2021 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |
| 2022 | PASS | NOT STARTED | NO | NO | NO | NO | NO | NO | NO |

`PASS*` 只表示现有 cleanup audit 条件通过，不授权删除。由于发现大小容差曾放行
截断 HDF，2007–2012 原始 HDF 在新增全量 HDF readability audit 前均不得清理。

## 数值与格式验收

- 全球网格固定为 `lat=1680, lon=4320`，范围为纬度 −56°至84°、经度
  −180°至180°、分辨率 5 arc-minute。
- 年度中间产品维度为 `month=12, veg_class=16, lat=1680, lon=4320`。
- 文件格式为 NetCDF4；主要变量使用 deflate level 4、shuffle、Fletcher32，
  chunk 为 `1×1×120×240`。
- strict 和 usable 均保留 albedo、weighted subcell-days、valid temporal-days 和
  tile contribution count。
- 2003–2012 physical QA 中，`albedo < 0`、`albedo > 1` 和
  “有 support 但 albedo 缺失”的计数均为 0。
- 每年 tile 数、下载报告数、聚合报告数、可读 tile NetCDF 数均为 288。
- usable 是 accepted direct observation 的扩展层；usable 对 strict 的新增覆盖在
  北半球秋冬最大。两者不能在后续 provenance 中描述为互斥来源。

## 类别轴语义

当前中间产品的 `veg_class=1..16` 不是 VIC 类别，也不是可直接使用的 IGBP-16
编号。真实关系为：

`intermediate veg_class = MCD12Q1 LC_Type2 raw class + 1`

因此：

- 中间槽1是 raw class 0 water，必须在 VIC 映射时排除；
- 中间槽2–12对应 raw 1–11，映射为 VIC 1–11；
- 中间槽13和15对应 raw 12和14，合并为 VIC 12 cropland；
- 中间槽14对应 raw 13，映射为 VIC 13 urban；
- 中间槽16对应 raw 15 Non-vegetated Lands，映射为 VIC 14；
- 当前 raw class 11（中间槽12）support 为0，最终 VIC class 11必须保留空槽；
- 不得把中间槽1 water 直接当作 VIC class 1。

旧版2003–2012 physical QA使用了错位的 `IGBP_NAMES` 标签，数值统计可用但类别
名称不可用。代码已改为 LC_Type2 raw-class标签；2003–2006修正版报告、诊断
NetCDF和图输出至带 `v3_lctype2_labels` 的独立目录，旧文件保留为历史证据。
修复任务 `41832696_[2003-2006]` 均为 `COMPLETED (0:0)`；逐年比较确认新旧JSON
除标签和输出路径字段外，所有共有数值字段完全一致。先前任务 `41832687` 因发现
绘图阶段仍引用旧变量名而主动取消，其可能留下的v2部分文件不作为验收依据。

修正版机器报告位于：

`manifests/verification/global_albedo_2003_2022/mosaic_v3_lctype2_labels/`

修正版诊断NetCDF位于：

`work/modis_regrid/global_albedo_2003_2022/qa_v3_lctype2_labels/`

修正版年度图位于：

`figures/modis_global_albedo/<year>/physical_v3_lctype2_labels/`

## 图件

修正版跨年图位于：

`figures/modis_global_albedo/acceptance_2003_2012_intermediate_LCType2_raw0_15/`

包括：年度全球均值、十年均值与年际标准差、strict/usable新增覆盖月变化、
LC_Type2 raw-class跨年对比，以及高纬、Sahara/Arabia、Amazon/Congo、Australia
局部图。机器可读 inventory 位于：

`manifests/verification/global_albedo_2003_2022/figures/`

首版 `acceptance_2003_2012_intermediate_IGBP16/` 的数值图未损坏，但类别命名错误，
标记为 obsolete-label；未经确认不删除。

## 已发现风险

1. 下载器 `_size_matches` 允许 CMR size 的1%偏差。2007 h18v06 的一个 HDF 少
   35,783 bytes仍被判为完整，直到 rasterio 聚合才发现尾部截断。
2. 当前 download audit 只证明数量/大小，不证明每个 HDF science/QA subdataset
   可打开；cleanup audit 的 tile NetCDF readability 也不能替代 raw HDF readability。
3. 当前全球中间图包含 Greenland，最终产品必须应用正式
   `vic_global_5min_domain_nogl.nc mask > 0`。
4. 当前只有 2003–2012；2013–2022 尚未下载和生产。
5. 尚未执行 VIC-14 remap、annual dynamic Cv活动规则、gap-fill、provenance、
   static support weighting、裸地双候选和 VIC/Nveg接口 smoke test。

## 后续执行计划

1. 修复下载完整性契约：对有精确 CMR byte size 的对象使用精确大小；verify阶段
   打开每个 HDF 并检查 MCD43A3 science/QA subdataset；补测试和全量年度审计。
2. 修正 physical QA 类别标签与机器报告字段，明确 raw class和中间槽的关系。
3. 完成 sinusoidal→5′验证：20×20/40×40采样、随机点、tile边界、高纬、赤道、
   日期线两侧及独立小范围重投影交叉验证。
4. 以年度隔离链生产 2013–2022；下载任务24小时，已知慢 tile可用36–48小时，
   只按失败/未验证索引补跑。
5. 将2003–2022 raw-class中间产品按锁定映射转换为 VIC-14，并应用 no-Greenland
   domain和年度 `Cv > 0.001`活动规则；先生成 candidate，不写入 final目录。
6. 统计 strict、all accepted direct observations、usable新增覆盖、同格同类同月
   多年气候态可填比例、邻域/全球回退和 unresolved；据证据提出 albedo gap-fill
   契约并请求科学确认。
7. 分离构建 barren fixed-0.2 与 MODIS-observed 两个候选，完成差异、区域、季节、
   年际和 Cv加权影响图；在能量平衡 smoke test前不选最终方案。
8. 构建240月 dynamic候选和12月 support-weighted static候选，保留完整provenance
   与support；完成 VIC class顺序、class 11空槽、Nveg接口和VIC读取测试。
9. 生成最终数值验收JSON、checksum、figure inventory和正式验收报告；经确认后才
   冻结至 `outputs/vegetation/final_vic14/`。

## 存储快照

- 文件系统剩余空间：约159 TiB。
- 2007–2012 raw HDF：每年约104,376–104,657个文件，合计约26 TiB。
- 2003–2012全球mosaic及tile/QA工作区：约24 GiB。
- albedo图件：约62 MiB；verification manifests：约58 MiB。
- 不执行自动删除。2007–2012潜在可释放量约26 TiB，但在增强raw HDF audit并获得
  明确确认前不可生成实际删除动作。
