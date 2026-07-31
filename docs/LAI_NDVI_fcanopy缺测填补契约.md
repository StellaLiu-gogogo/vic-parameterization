# LAI、NDVI、fcanopy 缺测审计与填补契约

## 当前掩膜状态

当前可明确追溯的植被掩膜候选是
`work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc`。它包含20年
annual `Cv(year, veg_class, lat, lon)`，文件属性明确记录：

- `small_fraction_threshold = none`；
- `domain_mask_applied = none; intermediate full-grid product`。

2026-07-31已确认最终规则：每年保留Cv严格大于`0.001`的class fraction、其余
小正值置0，并在该年每个活动网格内重新归一化；植被历史活动掩膜取20年中任一
年超过该阈值的class-cell并集。现有`Cv > 0` gap-fill文件仍只是阈值开发阶段
candidate，必须按已确认阈值重跑后才能验收。

## 分层规则

strict与usable独立candidate仍保留。另建立可审计的混合candidate：strict原观测
优先，仅当strict缺失时才采用usable原观测，并把后者标记为独立来源；随后执行：

1. 保留物理范围内的原观测；
2. 使用同格点、同植被类、同月份的2003–2022气候态；
3. 使用八邻域中同植被类的同月气候态均值（经度在日期线循环，纬度不跨极点）；
4. 使用全球同植被类同月气候态中位数；
5. 若仍无参考，保持缺测并标记unresolved。

flag编码为：`0`strict或单层原值、`1`同格气候态、`2`邻域同类、`3`全球同类月、
`4`裸地物理规则、`5`未解决、`6`strict缺失时采用的usable原值、
`255`非活动tile。

物理范围为LAI `[0,10]`、NDVI `[-1,1]`、fcanopy `[0,1]`。VIC class 16
裸地的LAI和fcanopy明确置0；NDVI是诊断/中间产品，不人为设为0，仍执行上述
观测填补层级。

## 决策证据

strict和usable应分别报告：

- 活动class-month总数及原值覆盖比例；
- 各填补层级占比，特别是全球fallback比例；
- 原始物理越界数与最终unresolved数；
- 按植被类、月份和区域分层的缺测差异；
- usable相对strict增加的是原观测支持，还是仅减少后续fallback。

选择tier前还需对Cv阈值做敏感性分析。至少比较 `Cv>0` 与一个获批准的小比例
阈值；不能在阈值尚未决定时把candidate发布成最终VIC参数。
