# Natural参数Bundle组装契约

> 状态：2026-08-13已建立安全assembler骨架和合成测试；Root-B 与
> bundle-ready static vegetation component 正在生产，尚未组装或发布最终参数文件。

## 1. 边界

组装器只负责把已经验收并显式映射的变量写入一个新的NetCDF。它不负责决定：

- Cv最小比例阈值或Nveg规则；
- LAI、Albedo、fcanopy的QA tier和缺测填补；
- 裸地Albedo采用固定0.2还是MODIS；
- static或dynamic vegetation的最终运行方案；
- soil路线或root细化方案。

这些决定必须先由独立证据、地图和VIC smoke锁定，再作为显式输入传给组装器。

## 2. 当前VIC参数接口

当前5′ natural参数模板包含56个变量和以下核心维度：

- `lat=1680`，`lon=4320`；
- `snow_band=5`；
- `veg_class=14`（旧模板；新MODIS生产类别契约尚未冻结）；
- `nlayer=3`，`month=12`，`root_zone=3`。

VIC image driver已确认直接读取：

- 地形与snow band：`elev`、`AreaFract`、`elevation`、`Pfactor`；
- vegetation：`Cv`、`LAI`、`albedo`、`fcanopy`及静态植被库参数；
- tile分配：二维静态`Nveg`；
- root：`root_depth`、`root_fract`；
- soil水热和baseflow变量。

`Nelev`存在于旧文件，但当前VIC运行时snow-band数组长度由配置中的
`SNOW_BAND`决定；`Nelev`仍可作为诊断变量保留，不能替代全局维度设置。

## 3. 安全写入规则

实现位于`src/vic_parameter/bundle.py`：

1. template、所有source和output必须是不同路径；
2. output已存在时拒绝覆盖；
3. `.partial`存在时拒绝继续，要求先人工检查；
4. replacement必须显式写出`output variable → source file/source variable`；
5. 变量维度、shape和同名坐标必须完全一致；
6. 大数组沿第一维逐slice复制，避免一次加载全球4D场；
7. 数据变量采用无损压缩，默认level 4；
8. 全部写完后才原子rename；
9. output记录template和显式replacement列表；
10. production调用必须提供`required_replacements`，缺一项即失败。

最后一条用于防止一个看似成功的新bundle悄悄继承旧文件中的Cv、LAI或soil。

## 4. Static与dynamic边界

parameter bundle中的`LAI/albedo/fcanopy`契约仍是
`(veg_class, month, lat, lon)`的12个月气候态。240个月dynamic产品应作为
独立forcing文件进入VIC，不把`time=240`强塞进parameter变量。

Cv在基础parameter中仍是`(veg_class, lat, lon)`。NAT-S 已锁定 active
pure-water/domain-conflict cell 的显式 fallback：class14 Cv=1、Nveg=0、LAI/fcanopy=0、
albedo=0.2。这些值由独立 component builder 写入，assembler 仍不做科学填补。

dynamic land-use forcing的
类别并集、初始tile分配和占位Cv问题必须先通过单独smoke；组装器不会自行创建
极小正占位值。

## 5. SnowBand与terrain接入

全球HydroSHEDS候选已经同时生成`elev`与snow-band变量。最终组装时四个字段必须
来自同一个已验收文件：

- `elev`
- `AreaFract`
- `elevation`
- `Pfactor`

这样可以保持`elev == sum(elevation * AreaFract)`，禁止从另一个terrain文件
混入独立计算的`elev`。

## 6. 正式组装前门禁

- 所有required replacements已有checksum和QA pass报告；
- active mask、lat/lon和维度完全一致；
- static/dynamic各自产物命名和来源不可混淆；
- vegetation class编号与VIC配置一致；
- Nveg与最终Cv及dynamic类别并集一致；
- root fraction逐tile闭合；
- soil变量无active缺测并通过两路线对比；
- 输出schema审计、逐变量数值报告和地图全部生成；
- water balance与energy balance smoke通过；
- 最终文件仍写入`vic_parameter/outputs`，不得覆盖既有`vic_global`文件。
