# LAI、NDVI、fcanopy 缺测审计与填补契约

## 最终掩膜状态

最终掩膜来自
`work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc`。
它已排除LC_Type2 water、执行Dropper VIC-14映射，并应用no-Greenland domain。
每年保留Cv严格大于`0.001`的class fraction、其余小正值置0，再逐格归一化；
植被历史活动掩膜取20年中任一年超过阈值的class-cell并集。

## 分层规则

最终采用可审计的`strict-first / usable-fallback`混合方案。对每个
`year-month × VIC class × 5′ cell`按以下顺序处理，一旦某一级提供有效值，就停止，
不会被更低优先级覆盖：

1. **strict原始观测**：同年月、同格点、同植被类且通过最严格QA；
2. **usable fallback原始观测**：只有strict缺失时才采用同年月的usable观测；
3. **same-cell climatology**：同格点、同植被类、同一个日历月的2003–2022
   多年气候态。例如缺2010年7月，只使用其他年份7月，不混入6月、8月或邻格；
4. **same-class spatial neighbour**：八邻域中同植被类、同月气候态的均值；
   经度在日期线循环，纬度不跨极点；
5. **global class-month median**：全球同植被类、同日历月的中位数；
6. **显式裸地物理规则**：仅在前述来源均失败且该变量有批准规则时使用；
7. **unresolved**：仍无参考时保持缺测并明确标记。

same-cell climatology保留本地空间、植被类型和季节特征，但会用多年正常状态替代
缺测年份的真实年际异常。因此它比空间或全球fallback优先，但不等同于原始观测。
Dynamic中的same-cell climatology是逐个缺测年月的回退；static climatology则是
对填补完成的240个月按日历月求20年平均，两者不可混为一谈。

flag编码为：`0`strict或单层原值、`1`同格气候态、`2`邻域同类、`3`全球同类月、
`4`裸地物理规则、`5`未解决、`6`strict缺失时采用的usable原值、
`255`非活动tile。

物理范围为LAI `[0,10]`、NDVI `[-1,1]`、fcanopy `[0,1]`。VIC-14 class 14
裸地的LAI和fcanopy使用批准的显式物理规则；NDVI是诊断/中间产品，不人为设为0，仍执行上述
观测填补层级。

## Provenance图术语

`all accepted direct observations (strict + usable)`表示所有直接来自当月MODIS的
最终值，是strict与usable fallback之和；`usable fallback subset`只表示其中
strict缺失、依靠usable保留的子集。二者是包含关系，不是互斥类别。验收统计表中
则分别列出strict-only和usable fallback，二者相加才是全部直接观测覆盖率。

## 决策证据

strict和usable应分别报告：

- 活动class-month总数及原值覆盖比例；
- 各填补层级占比，特别是全球fallback比例；
- 原始物理越界数与最终unresolved数；
- 按植被类、月份和区域分层的缺测差异；
- usable相对strict增加的是原观测支持，还是仅减少后续fallback。

选择tier前还需对Cv阈值做敏感性分析。至少比较 `Cv>0` 与一个获批准的小比例
阈值；不能在阈值尚未决定时把candidate发布成最终VIC参数。
