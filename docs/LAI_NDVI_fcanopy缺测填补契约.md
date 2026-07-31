# LAI、NDVI、fcanopy 缺测审计与填补契约

## 当前掩膜状态

当前可明确追溯的植被掩膜候选是
`work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc`。它包含20年
annual `Cv(year, veg_class, lat, lon)`，文件属性明确记录：

- `small_fraction_threshold = none`；
- `domain_mask_applied = none; intermediate full-grid product`。

项目文档同时记录最终小比例Cv阈值、dynamic类别并集和Nveg初始化规则仍未确认。
因此缺测工具把“20年中任一年 `Cv > 显式阈值`”称为 **reference mask**，
而不是最终VIC活动tile掩膜。manifest必须保存阈值；阈值未获批准前，填补结果
只能标记为candidate。

## 分层规则

每个QA tier独立处理，绝不以usable值填入strict产品：

1. 保留物理范围内的原观测；
2. 使用同格点、同植被类、同月份的2003–2022气候态；
3. 使用八邻域中同植被类的同月气候态均值（经度在日期线循环，纬度不跨极点）；
4. 使用全球同植被类同月气候态中位数；
5. 若仍无参考，保持缺测并标记unresolved。

flag编码为：`0`原值、`1`同格气候态、`2`邻域同类、`3`全球同类月、
`4`裸地物理规则、`5`未解决、`255`非活动tile。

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
