# Natural参数Bundle组装契约

> 状态更新（2026-08-18）：Root-A/Root-B、bundle-ready static vegetation
> component 与两个 NAT-S v1 bundle 均已生成。结构和科学闭合检查通过，但 v1
> release QA 发现 `overstory` 在 inactive cells 的 mask/fill 没有保持来源一致，
> 因而 manifest 正确标为 `failed`。修复后的 v2 正在重组和复验。Gate E1 已完成；
> E2 代表流域全年、Root-A/B 对照和 E3 spin-up 尚未关闭。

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

## 7. 2026-08-13 至 2026-08-18 实施状态

已完成：

- Root-A 和 Root-B 参数接口、生成算法与全球数值 QA；
- static vegetation component；
- Root-A/Root-B NAT-S v1 bundle 实际组装；
- 维度、坐标、压缩、显式 replacement、Cv/Nveg、snow-band 和 root closure 检查；
- Root-B bundle 的 Gate E1 五站点、31天严格能水量 smoke。

v1 尚未通过 release QA 的唯一变量是 `overstory`。vegetation library 使用
`int8/_FillValue=-127`，soil template 中的目标变量使用
`float64/_FillValue=-9999`。旧 assembler 将 masked int8 数据直接赋给 float64
目标，导致 inactive cells 写成普通数值 `-127`，而不是目标 fill。active-cell
有效值没有发生差异，但 mask-level source identity 不成立，因此不得把 v1
manifest 改写成通过。

修复要求是先转换到目标 dtype，再用目标 `_FillValue` 填充 source mask；修复后
必须生成新版本文件，不能覆盖 v1，并重新运行完整变量级 release QA。

v2 首次组装还暴露了同一类更上游问题：soil v10 template 的 `avg_T` 使用
`missing_value=-9999`，但真正的 `_FillValue` 被旧 NCO 流程误写成反向属性
`eulaVlliF_`。NetCDF4 会按 `missing_value` 返回 masked array，因此安全 assembler
现在会在缺少合法 `_FillValue` 时，将 scalar `missing_value` 提升为新文件的真实
`_FillValue`。这属于修复 NetCDF mask 契约，不改变任何 active-cell 科学数值。

物理 smoke 状态：Gate E1 water balance 达到机器精度；四类站点 energy error
接近机器精度，但森林+积雪站点仍有最高约 10.33 W m-2 的未解释残差。该残差不
阻止记录 E1 已执行，但阻止宣称完整 energy-balance 验收已经关闭。
