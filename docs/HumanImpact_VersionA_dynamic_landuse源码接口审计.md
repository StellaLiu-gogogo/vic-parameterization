# Human-impact Version A dynamic land-use源码接口审计

> 审计日期：2026-08-12
> 权威源码：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> branch：`modflow_coupled`；commit：`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`

## 1. 结论

Version A正式运行不应使用static cropland或static canopy，而应使用两类动态输入：

1. annual dynamic `Cv`：通过VIC-WUR land-use plugin的`LANDUSE_FORCE TRUE`输入；
2. monthly dynamic LAI/fcanopy/albedo：通过image driver的`FROM_VEGHIST`输入。

A3 crop static component只提供root、resistance和aerodynamic常数，不包含`Cv`，
也不替代上述两类动态输入。

## 2. Dynamic canopy路径

`vic_force.c:271--289`先用当月parameter climatology初始化`veg_hist`。当`LAI_SRC`、
`FCAN_SRC`或`ALB_SRC`为`FROM_VEGHIST`时，`vic_force.c:294--367`再从四维
`time,veg_class,lat,lon`输入覆盖LAI、fcanopy和albedo。

因此A2的2003--2022逐月产品应被转换为VIC veg-history forcing，不应在正式动态运行中
平均成12个月气候态。parameter中的12个月值仅作初始化/回退和cold-start依赖，
不是正式canopy time series。

## 3. Dynamic Cv路径

- `lu_get_global_param.c:43--46`用`LANDUSE_FORCE`开关启用land-use forcing；
- `plugin_set_force_type.c:62--64`识别`CV`，`143--154`允许`YEAR`频率；
- `lu_start.c:45--61`打开`<prefix><startyear>.nc`，并强制forcing与parameter file
  的`NVEGTYPES`相同；
- `lu_force.c:65--94`读取`time,veg_class,lat,lon`的当前记录并调用`lu_apply()`；
- `plugin_simulation.c:38--57`中land use在WATERUSE和WOFOST forcing前应用；
- `lu_apply.c:993--1029`更新并归一化`Cv`，然后对状态进行守恒迁移；
- `lu_state.c:77--95,129--143`将`STATE_LU_CV`写入/恢复restart。

## 4. Union preallocation是必需条件

`lu_force.c:80--90`只能更新parameter file初始化时已分配的vegetation tile。如果某类
在初始parameter file中没有`vidx`，但未来forcing的`Cv>0`，VIC会直接`log_err`终止。

因此：

- parameter bundle的`Nveg`和active tile allocation必须使用2003--2022所有年份的union；
- 不能只用2003年`Cv>0`的类建立parameter tile；
- 不能在运行中新建未分配tile；
- 初始`Cv=0`但未来可变为正值的tile，必须有完整static和cold-start canopy参数。

## 5. 正式文件契约

### 5.1 Parameter bundle

- 16 classes，barren为class 16且最后；
- tile allocation使用2003--2022 union mask；
- root、vegetation-library常数和12-month cold-start fields对union tile完整；
- parameter `Cv`建议使用start-year值，但allocation不能由start-year positive mask限制。

### 5.2 Land-use forcing

- 每年一个`<prefix><year>.nc`；
- `coverage(time,veg_class,lat,lon)`，每个年文件一条记录；
- `PLUGIN_FORCE_TYPE CV coverage YEAR <prefix>`；
- 每个active cell的16类和必须为1；
- 不对annual `Cv`做月间插值；变化在每年首个forcing记录应用。

### 5.3 Vegetation-history forcing

- LAI/fcanopy/albedo使用共同`time,veg_class,lat,lon`轴；
- 2003-01至2022-12保留逐月动态值；
- crop classes 12/14/15来自A2；其仙13 classes来自已验收VIC14动态产品的
  16-class映射；
- union allocation tile的所有时间记录必须有效，不得以当年`Cv=0`为由写fill。

## 6. 下一步

1. 生成union preallocation机器审计和地图。
2. 将现有20个Cv16 interface转换为20个YEAR-frequency land-use forcing文件。
3. 生成完整16-class monthly veg-history forcing。
4. 为14→16 class parameter bundle实现union-aware专用组装器。
5. 先做无irrigation的dynamic-Cv restart/single-cell water-energy conservation smoke，
   再启用`IRRIGATION + WATERUSE`。

## 7. Union preallocation审计结果

20个2003--2022 Cv16 interface文件的流式审计已通过。相对2003年初始allocation：

- 至少有一类在后续年份由0变为正值的格点：`1,012,475`；
- rainfed crop（class 12）后出现格点：`145,508`；
- irrigated non-paddy（class 14）后出现格点：`35,215`；
- irrigated paddy（class 15）后出现格点：`31,328`。

这些数字说明不能用2003年`Nveg`作为完整运行期的tile allocation。机器报告为
`manifests/human_impact/version_a_dynamic_landuse_union_audit.json`。该报告暂不授权bundle发布；
union mask NetCDF、全球图和重点农业区图仍是parameter assembly前的必需QA。

## 8. Canonical domain与MODIS terrestrial coverage冲突

跨年forcing QA发现Cv16的有效格点数少于固定VIC domain的`2,188,551`。
专项诊断结果：

- 每年缺少terrestrial Cv的active cells约`14,048--14,210`；
- 20年内至少缺失一次：`14,934`格；
- 20年全部缺失：`13,529`格；
- 这些格点的domain `frac`均为`1.0`；
- 其MODIS raw class-0 water fraction的20年平均中位数为`1.0`。

因此这是VIC canonical land domain与MCD12Q1水/陆分类的空间冲突。VIC没有
water vegetation class，land-use forcing又要求所有active cells的coverage和为1，所以必须
显式选择terrestrial fallback。

产品与全球图位于：

- `diagnostics/human_impact/version_a_cv_domain_gaps_2003_2022.nc`；
- `figures/human_impact/version_a_cv_domain_gaps_2003_2022.png`；
- `manifests/human_impact/version_a_cv_domain_gaps_2003_2022.json`。

### Option D1：分层terrestrial composition fallback（已确认实施）

1. 同格其他年有terrestrial composition时，使用该格的有效年气候态composition；
2. 20年始终纯水的domain-active格点，使用最近同年terrestrial composition，
   并保存距离；
3. 候选距离上限先用`500 km`，超出时明示使用5度纬度带/全球回退；
4. fallback后逐格归一到1，且保存来源flag与distance。

用户进一步确认：沿用natural产品的陆地面积定义。即先排除MCD12Q1
LC_Type2 raw class 0 open water；只要同格仍有terrestrial support，就将其
归一化到`sum(Cv)=1`。只有移除open water后terrestrial sum为0的canonical
active cell才进入D1 fallback。对于这类格点，若Candidate-L的
`requested_crop_fraction`和MIRCA management composition提供农业证据，则先固定
三个crop tile的面积，natural donor composition只分配剩余的`1-crop`面积；不得
通过natural fallback抹掉农业证据，也不得凭fallback新增crop。

新实现和生产入口为：

- `src/vic_parameter/human_impact/domain_reconciliation.py`；
- `tools/build_version_a_cv16_reconciled.py`；
- `slurm/human_impact_cv16_reconciled_v3.slurm`。

v3写入独立目录，不修改v1/v2、natural产品或canonical domain。逐年硬QA要求所有
canonical active cells的Cv有限、非负、至少一个tile为正且`sum(Cv)=1`。来源flag
区分原始terrestrial、同格跨年natural composition、500 km内最近natural donor和
500 km外donor；超距格点必须在正式接收前单独制图审阅。

v3审阅发现：长期纯水冲突格若逐年使用最近同年donor，会将donor处MCD12Q1年际
分类噪声引入fallback格。例如西北太平洋远洋岛屿可在barren、grassland和forest
之间跳变。用户因此确认v4修订：对20年始终没有同格terrestrial support的格点，
一次性选择最近的2003--2022 climatological terrestrial donor，并在所有年份固定
其natural composition和distance；逐年动态仅保留有证据的Candidate-L crop。
短期缺失格继续使用本格其他有效年份的climatological composition。v3保留为诊断，
不得用于forcing；v4通过重新审计后取代v3候选。

v4 forcing生产将`tools/audit_version_a_cv16_climatology.py`设为release-blocking
前置门槛，要求长期fallback mask和donor distance逐年完全固定、natural residual
归一化composition变化不超过浮点容差、全canonical domain closure通过。只有该
审计成功后，`slurm/human_impact_landuse_forcing_v4.slurm`才导出2003--2022逐年
`coverage`并汇总年度checksum和QA manifest。

### Natural barren-fallback更新与v5

natural生产线随后发布独立`barren_fallback_v1` Cv：它不是将所有混合格的open
water fraction加入barren，而是仅把canonical active domain内无terrestrial Cv的
年度格设为class 14 barren=1；普通水陆混合格仍保持去水后terrestrial归一化。
因此v4最近邻climatology forcing虽通过技术QA，但科学定义已被替代，不得作为正式
forcing。用户确认v5允许Candidate-L crop在有年度requested crop证据时占用这种
numerical barren，剩余面积保持barren；必须逐年保存转换fraction、面积和footprint。
普通Candidate-L有效格不因本次更新重算。

v5空间审计通过：2003--2022 union共有`1,273`格发生
`crop_from_numerical_barren>0`；逐年为`9--1,211`格，面积约
`0.000350--0.022254 Mha`。provenance与三crop tile之和、barren residual与
`1-crop`均逐值一致，最大误差为0；全Cv closure最大误差`2.3842e-7`。分布主要
位于加拿大草原湖区、印度海岸和东非湖区等水陆分类冲突位置。该QA作为v5 forcing
生产的release-blocking前置条件。

这一方案不会把纯水冲突格统一改为barren，也不会改动canonical VIC domain。

### Option D2：全部设为barren

实现简单，但会系统性地向海岸/岛屿冲突格引入barren能量参数，且用户
之前已关注挤压barren与energy-balance error的关系，因此不推荐。

### Option D3：从VIC domain删除这些格点

会改变domain、forcing、routing、water-use和已有参数的共同索引，违背本项目不改
旧输入的原则，拒绝作为当前路线。

## 9. 当前forcing候选状态

- v1因QA错把domain外零值当作active而失败；
- v2修复了QA mask，20年内部closure最大误差`2.3842e-7`，但暴露了上述
  canonical-domain gap；
- v1/v2都保留作诊断，均不得进入正式运行；
- 用户选定D1/D2之前不生产正式v3 forcing。
