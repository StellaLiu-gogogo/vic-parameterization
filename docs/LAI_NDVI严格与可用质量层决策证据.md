# LAI、NDVI 与 fcanopy：strict/usable 决策证据

## 目的

本审计不替代科学决策，也不预设 strict、usable 或混合回退方案。它在完全相同的
2003–2022 全球 5′ 网格、16 个 IGBP 类别和 240 个自然月上，量化选择质量层会
改变多少覆盖、哪些区域和植被类型受影响，以及两个质量层在共同有值处的数值差异。

## 输入与统计口径

- LAI：`MCD15A2H_dynamic_monthly_2003_2022.nc`；
- NDVI：`MOD13A1_dynamic_monthly_2003_2022.nc`；
- fcanopy：由同一 NDVI 线性转换得到，且裸地 class 16 按既定规则设为 0；
- 均值使用 `weighted_subcell_days` 加权；
- 覆盖数量按 5′ `month × vegetation class × grid cell` 计数，不做面积加权；
- “usable 新增”表示 strict 无有效支持而 usable 有有效支持；
- 数值差异只在 strict 和 usable 同时有正支持的位置计算；
- 全球逐类时间序列是观测支持加权，不是陆地面积加权，不能解释成全球面积平均。

## 必须共同查看的证据

1. 物理范围：LAI `[0,10]`、NDVI `[-1,1]`、fcanopy `[0,1]` 的越界数量；
2. 完整性：usable 是否从未丢失 strict 已有支持，即 `strict_only == 0`；
3. 覆盖收益：usable 新增比例、逐月和逐植被类型新增量；
4. 数值代价：共同有效位置的平均绝对差、平均有符号差和最大绝对差；
5. 空间分布：全球图及 Amazon、Sahel、Europe、East Asia 放大图；
6. 时间行为：12 月气候态季节振幅、20 个年平均的年际 CV 和线性趋势；
7. 下游影响：NDVI 的差异需同时在 fcanopy 空间中查看，因为 VIC 不直接读取 NDVI。

## 结果文件

每个变量产生：

- 原子写出的 JSON：
  `manifests/verification/global_timeseries/<variable>_tier_decision_2003_2022.json`；
- 压缩诊断 NetCDF：
  `diagnostics/netcdf/global_vegetation_tier_qa/<variable>_2003_2022.nc`；
- 全球、四个重点区域及逐类覆盖图：
  `figures/modis_global_vegetation_qa/<variable>/`。

诊断 NetCDF 只保留决策所需二维摘要，不复制 240 个月原始场。所有大文件按纬度块
和时间块读取，避免把全球 20 年数据装入内存。

## 决策时需要避免的误区

- strict 空白不等于植被参数应为零；
- usable 增加覆盖也不自动证明其数值更可靠；
- 裸地、雪冰类与活动植被类应分开解释；
- 不能只依据全球均值决定，高纬冬季、干旱区和热带多云区需要看局部图；
- 不能依据旧模型拟合优劣反向挑选 QA tier；
- 若最终使用“strict 优先、usable 补缺”，仍需另行定义最低支持天数和回退层级，
  并对填补后的最终 VIC 输入再次 QA。

## 全球运行结果（2003--2022）

三项任务均已完成，且 strict 有值而 usable 缺失的槽位均为0，说明 usable 在覆盖
意义上是 strict 的超集。但 usable 并不只是补充空白：它会改变共同有效槽位内的
月平均值。

|变量|strict有效槽位|usable新增槽位|共同有效处平均绝对差|usable-strict平均差|
|---|---:|---:|---:|---:|
|LAI|1,005,088,937|120,848,869|0.29797|+0.26222|
|NDVI|1,111,499,812|82,925,010|0.007900|-0.001191|
|fcanopy|1,111,499,812|82,925,010|0.009597|-0.001283|

LAI的差异不能忽略，尤其落叶针叶林的共同有效槽位平均绝对差为1.3003、平均偏差
为+1.2410。因此不建议把 usable 全量覆盖 strict。当前重点检验的第三方案是：
保留所有 strict 数值，仅在 strict 无有效观测时采用 usable，并为这些值写入独立的
来源标志；其余缺测再执行多年同月气候态、同类邻域和同类全球中位数回退。

旧 fcanopy static 与从 dynamic fcanopy 重算的最大差异0.29247并非线性公式写错，
而是“先对NDVI做20年平均再执行带截断的转换”和“先逐月转换并截断、再做20年
平均”不具有交换性。最终 static fcanopy 必须直接从验收后的 dynamic fcanopy
合成，不能继续使用旧 static NDVI 转换结果。

## Cv 小比例阈值敏感性

已比较 `0`、`0.0001`、`0.001`、`0.005` 和 `0.01`。20年中所有阈值均未造成
任何原活动网格失去全部植被，但较大阈值会广泛减少伴生 vegetation tile。

|Cv阈值|20年平均保留Cv比例|活动网格平均nveg|相对0阈值的平均nveg变化|
|---:|---:|---:|---:|
|0|100%|1.815168|0|
|0.0001|100%|1.815168|0|
|0.001|99.999573%|1.808331|-0.006837|
|0.005|99.965862%|1.708724|-0.106444|
|0.01|99.907371%|1.632205|-0.182963|

当前保守推荐为 `Cv > 0.001`：它去掉的Cv质量约为0.000427%，未删除任何网格的
全部植被，空间影响仍较零散；`0.005`及以上已经在全球大范围改变nveg。
证据图为
`figures/modis_global_vegetation_qa/cv/cv_threshold_sensitivity_2003_2022.png`，
完整逐年数字位于
`manifests/verification/global_timeseries/cv_threshold_sensitivity_2003_2022.json`。

进一步将每个“植被类别×5′网格”按2003--2022最大年度Cv分组，并核对240个月
LAI/NDVI观测。`0 < max(Cv) <= 0.001` 共41,793个class-cell；其LAI和NDVI在
strict与usable两层的有效月槽位均为0，即四种组合的缺测率全部为100%。这些tile
若保留，不会保留任何本地MODIS植被状态信息，只能100%依靠气候态、邻域或全球
同类值填补。相比之下，`0.001 < max(Cv) <= 0.005` 已包含真实观测：strict LAI
有效率8.10%、strict NDVI有效率12.57%，因此不应把阈值继续提高到0.005。

这个结果使 `Cv > 0.001` 从“简化nveg的经验选择”变为有直接观测证据的质量控制
选择。过滤对象是极小的植被class-tile，不是删除整个5′网格；20年任何一年均无
活动网格因此失去全部植被。完整统计为
`manifests/verification/global_timeseries/lai_small_cv_observation_coverage_2003_2022.json`
与
`manifests/verification/global_timeseries/ndvi_small_cv_observation_coverage_2003_2022.json`。

## 最终决策

混合候选及其填补来源统计完成后，再由用户决定：

1. 全部使用 strict；
2. 全部使用 usable；
3. strict 优先、usable 仅补缺；
4. 按变量、月份或植被类型采用不同规则。

无论选择哪一种，原始 strict 与 usable 产品都保留，最终参数文件记录选择规则、
填补来源和受影响比例。
