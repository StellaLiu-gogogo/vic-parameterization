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

## 待运行后填写

运行完成后，应将三份 JSON 的核心数字汇入同一张证据表，再由用户决定：

1. 全部使用 strict；
2. 全部使用 usable；
3. strict 优先、usable 仅补缺；
4. 按变量、月份或植被类型采用不同规则。

无论选择哪一种，原始 strict 与 usable 产品都保留，最终参数文件记录选择规则、
填补来源和受影响比例。
