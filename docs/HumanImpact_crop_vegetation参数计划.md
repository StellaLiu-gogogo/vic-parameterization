# Human-impact crop vegetation-related 参数计划

## 1. 目标与基本原则

本计划服务于优先生产线`IRRIGATION + WATERUSE`、`WOFOST=FALSE`。Candidate-L
reconciled cropland先作为一个parent crop tile建立完整的canopy/energy/root参数，
随后才按MIRCA management composition拆成：

1. rainfed crop；
2. irrigated non-paddy crop；
3. irrigated paddy crop。

Version A第一版中，三个management tiles必须逐格逐月复制同一个parent crop的
vegetation-related参数。management split只改变面积和灌溉/paddy标志，不同时改变
canopy energy physics。这样可将energy-balance问题定位到面积重分配、tile接口或
irrigation physics，而不是混入未经验证的作物生物物理差异。

## 2. 参数来源

### 2.1 LAI

上游为已验收的MODIS class-conditioned VIC14动态产品：

`outputs/vegetation/final_vic14/lai_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`

使用VIC class 12 crop的240个月序列。现有产品footprint由旧`Cv > 0.001` union
控制，Candidate-L新增cropland必须重新运行crop-class footprint扩展，不能把fill
value写入活动crop tile。

扩展优先级保持与正式产品一致：直接strict crop observation、usable fallback、
同格同类同月多年气候态、邻域crop同月气候态、全球crop同月中位数。新增footprint
的每个值必须保存独立`gapfill_flag`，并单独统计直接观测与各级填补比例。

### 2.2 fcanopy

上游为：

`outputs/vegetation/final_vic14/fcanopy_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`

沿用已批准公式`clip((NDVI - 0.1) / 0.7, 0.01, 1.0)`。新增crop footprint按照与
LAI相同的crop-class空间支持策略扩展。NDVI保留为上游和QA变量，不直接进入VIC。

### 2.3 albedo

使用2026-08-12已正式验收的MCD43A3 shortwave white-sky albedo、
产品自身mandatory-quality flag和class-conditioned crop聚合。正式方案为
MODIS-observed barren，固定`0.2` barren仅作敏感性候选。

dynamic输入为：

`outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`

static输入为：

`outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc`

正式验收记录为：

`manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_formal_acceptance_2003_2022.json`

正式验收只保证原VIC14 active class-cell完整，不自动覆盖Candidate-L
新增cropland。禁止用固定crop albedo、barren albedo或donor land-type albedo静默填补。
正式crop albedo需在Candidate-L新增footprint上执行同格同月气候态、同类同月
邻域和纬度带/全球同类同月回退，并保留独立provenance。首个候选沿用
正式albedo生产线的`500 km`同类最近邻，是否最终接受由新footprint距离QA决定。

### 2.4 roughness、displacement、height和植被库常数

第一版从一个审计通过的VIC crop vegetation-library template取得，并复制到三个
management tiles。至少包括`veg_rough`、`displacement`、canopy height及当前
VIC image parameter schema要求的其他静态植被常数。不得从被扣减的grass、shrub
或barren donor继承这些参数。

在没有观测支持前，不为paddy单独修改roughness、height或aerodynamic参数。

### 2.5 root_depth与root_fract

第一版使用同一crop root template复制到三个management tiles；每个活动tile的
`root_fract`严格闭合到1，depth为正且与3层soil接口一致。paddy积水和灌溉行为由
VIC irrigation/paddy路径表达，不通过未经验证的浅根假设重复表达。

未来只有在独立root数据和VIC smoke支持时，才允许paddy或有限crop groups使用
不同root参数。

## 3. 时间接口

- Candidate-L `Cv`为annual；用于月接口时同一年12个月保持不变；
- LAI、albedo、fcanopy为2003-01至2022-12逐月动态；
- static smoke版本使用明确时期的12个月crop climatology，不把240个月强塞入
  parameter bundle；
- dynamic vegetation history与static parameter bundle分文件保存；
- 2015后MIRCA面积/management可保持，但MODIS canopy变量继续使用对应年度观测，
  不冻结到2015。

## 4. management split不变量

设parent crop面积为`Cv_crop`，三个management面积为`Cv_rf`、`Cv_ir_nonpaddy`、
`Cv_ir_paddy`：

`Cv_rf + Cv_ir_nonpaddy + Cv_ir_paddy = Cv_crop`。

第一版对任意参数`P ∈ {LAI, albedo, fcanopy, root, roughness, displacement, height}`：

`P_rf = P_ir_nonpaddy = P_ir_paddy = P_parent_crop`。

因此split前后的面积加权canopy参数必须保持：

`Cv_crop * P_parent = sum(Cv_management * P_management)`。

该不变量按格点、月份和年份检查。任何误差超过float32累计容差都阻止bundle发布。

## 5. 新增cropland footprint的特殊QA

对原MODIS crop为零、Candidate-L crop为正的格点单独输出：

- LAI/albedo/fcanopy gapfill来源；
- 月度范围和季节振幅；
- 与最近原生MODIS crop格点的距离；
- tropical forest、wetland冲突和unmet mask；
- global及Indus、Ganges、North China Plain、Nile、Mississippi、Murray-Darling、
  South America、Southeast Asia、Sub-Saharan Africa地图。

不得把donor land type的LAI/albedo/fcanopy继续留在新增crop tile，否则同一面积已
变为crop而能量参数仍代表grass、forest或barren。

## 6. Energy-balance smoke顺序

1. natural baseline；
2. Candidate-L parent crop、尚未拆management；
3. 三tile split，但三者参数完全相同，irrigation/paddy关闭；
4. irrigation + WATERUSE，non-paddy；
5. 启用paddy标志；
6. 仅在以上稳定后测试management-specific canopy敏感性。

第2步失败优先检查reconciliation和parent crop参数；第3步失败优先检查`Nveg`、
tile编号、极小`Cv`与面积加权；第4–5步才追踪irrigation/paddy源码路径。

## 7. Version B边界

有限WOFOST crop groups不直接继承Version A的“三tile同参数”作为最终定义。只有
当crop calendar、WOFOST参数和MODIS/其他观测支持明确时，才为不同group建立独立
LAI或其他vegetation curves。多个crop classes仍可映射到同一management vegetation
tile，不因MIRCA名称数量复制vegetation tiles。

## 8. 尚未锁定

- 正式crop vegetation-library template及其root/roughness来源；
- Candidate-L新增footprint的最大邻域搜索距离和区域化回退；
- paddy是否需要独立canopy/root敏感性；
- static smoke采用哪一时期的crop climatology。

## 9. v5 numerical-barren baseline后的修订计划（2026-08-13）

v5采用已批准natural `barren_fallback_v1`作为canonical-domain baseline，并允许
有Candidate-L证据的crop占用numerical barren。该更新发生在A2 dynamic crop canopy
和A3 crop static生产之后，因此旧A2/A3不能直接宣布与v5兼容。

正式补齐任务分为两个互不混淆的footprint：

1. `crop_from_numerical_barren>0`：必须使用parent-crop参数扩展，随后复制给
   rainfed、irrigated non-paddy和irrigated paddy；
2. residual numerical barren：必须使用明确批准的class-16 barren参数定义，不得
   从crop或最近邻自然植被静默继承。

每个footprint同时生产：

- dynamic 2003-01至2022-12 LAI、fcanopy和albedo；
- static 12-month LAI、fcanopy和albedo climatology；
- root depth/fraction；
- roughness、displacement及VIC image driver要求的全部vegetation-library字段；
- provenance、checksum、全球图和重点区域图。

最终验收以v5逐年`Cv16>0`为期望mask，而不是旧A2/A3自身的finite mask。任意活动
class-cell缺少一个required vegetation field都必须使bundle组装失败。最终输出必须
是独立16-class dynamic/static产品；现有natural VIC14、A2、A3和v4/v5诊断产品
全部保留，不覆盖或删除。
