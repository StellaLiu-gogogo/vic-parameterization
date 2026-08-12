# MODIS albedo VIC-14 gap-fill与裸地方案契约

## 科学定义

- 输入为MCD43A3 Collection 6.1 shortwave white-sky albedo。
- `LC_Type2` raw 0排除；1–11保持；12与14支持度加权合并为VIC 12；13映射VIC 13；15映射VIC 14。
- 活动类别由年度`Cv > 0.001`阈值、归一化后的`Cv > 0`确定。
- VIC class 11为空槽，水体不进入vegetation维。

## 互斥gap-fill顺序

1. strict直接观测；
2. usable对strict的新增直接观测；
3. 同格、同类、同calendar month的2003–2022支持度加权气候态；
4. 同类同月最近气候态，球面大圆距离不超过500 km；
5. 同类同月、5度有符号纬度带支持度加权统计；
6. 全球同类同月支持度加权统计。

500 km是最近邻最大接受距离，不是500 km窗口平均。direct support始终保留为观测或气候态donor的真实支持度，不制造伪观测支持。

## 裸地决策

主产品采用VIC class 14的MODIS-observed结果。固定0.2产品保留在候选目录作为Dropper兼容敏感性方案，不进入正式产品。

选择依据：MODIS barren中位数约0.306，90.8%为直接观测；固定0.2在Sahara和Arabian Peninsula明显偏低，对全球陆地Cv加权grid-cell albedo的平均影响约0.0208。高纬冬季全球回退比例较高，已通过provenance和极区图公开，不作为隐藏填补。

## Static与dynamic

- dynamic覆盖2003-01至2022-12，共240个月，并应用年度dynamic Cv活动规则。
- static为12个calendar month；直接部分以原始支持度构建，随后使用同一空间回退层级。
- static不是对已填补dynamic结果的无权平均。

## VIC接口

static维度为`month × veg_class × lat × lon`，文件存储顺序对应VIC image driver循环读取的`veg_class, month, lat, lon`切片。dynamic维度为`time × veg_class × lat × lon`，可由`FROM_VEGHIST` forcing接口读取。

Nveg由Cv/vegetation mapping决定，albedo不单独修改Nveg。类别顺序与Cv、LAI、fcanopy一致；class 11保持空槽。VIC在有雪时计算雪面albedo，并与无雪地表albedo按雪覆盖率混合，因此本产品提供的是植被或无雪地表albedo，不替代VIC雪面albedo参数化。
