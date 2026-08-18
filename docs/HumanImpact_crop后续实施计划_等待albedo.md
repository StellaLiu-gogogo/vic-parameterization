# Human-impact crop后续实施计划（albedo验收后）

> 状态更新：2026-08-13。MODIS VIC-14 albedo 2003--2022已正式验收，
> albedo数据源门禁已解除。本文件保留原文件名以避免旧引用失效，
> 但不再表示生产线处于等待albedo状态。

## 当前已完成

- MIRCA-OS v2官方数据完整升级与版本审计。
- 2003--2022 Candidate-L v2 cropland master。
- rainfed、irrigated non-paddy、irrigated paddy三类年度面积主产品。
- 无MIRCA support的MODIS crop归入rainfed，并保留fallback追踪变量。
- 2003--2022 synthetic-natural敏感性版及全球/重点区域QA图。

## 新的正式输入

- dynamic albedo：
  `outputs/vegetation/final_vic14/albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`；
- static albedo：
  `outputs/vegetation/final_vic14/albedo_VIC14_static_climatology_2003_2022_domain_nogl.nc`；
- 正式验收manifest：
  `manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_formal_acceptance_2003_2022.json`；
- 正式科学方案使用MODIS-observed barren；固定`0.2`只保留为sensitivity。

## 实施阶段

### A0. 输入冻结与覆盖诊断

1. 验证LAI、fcanopy、albedo与Candidate-L v2/Cv16的坐标、时间、class和checksum。
2. 逐年统计“Candidate-L crop > 0但正式VIC14 crop支持为0”的面积、格点数和区域分布。
3. 分开报告原生MODIS crop、Candidate-L donor-conversion crop、rainfed fallback和unmet mask。
4. 产出全球图、重点农区图、manifest和checksum。

### A1. Parent-crop canopy扩展候选

1. 仅从已验收VIC class 12 crop支持场为新footprint建立LAI/fcanopy/albedo，
   禁止继承被扣减的grass/shrub/barren参数。
2. 保留原产品的月序列和回退层级：同格同月气候态、同类同月邻域、
   纬度带/全球同类同月统计。
3. 将正式albedo使用的`500 km`最近邻作为首个候选，而不是未审计的新定义；
   同时输出距离分布以决定是否需要区域化上限。
4. 三个变量使用独立provenance flag，不假设LAI、fcanopy和albedo的有效支持完全相同。
5. 先生成小域与全球候选及QA，通过后才冻结parent-crop canopy。

### A2. Version A三tile vegetation产品

1. 将parent crop的LAI、fcanopy、albedo逐格逐月原样复制到rainfed、
   irrigated non-paddy和irrigated paddy。
2. 不引入paddy专属canopy差异，保证management split前后面积加权参数不变。
3. 生成dynamic 2003--2022 vegetation history和static 12-month climatology两套明确分开的产品。
4. 执行class 12/14/15/16顺序、Cv闭合、Nveg、fill、范围、provenance和
   area-weighted invariance QA。

### A3. 静态参数与完整bundle

1. 审计并冻结一个crop vegetation-library/root template。
2. 将root depth/fraction、roughness、displacement及其他VIC必需植被库常数复制到三tile。
3. 使用新的16-class schema组装human-impact bundle，不修改natural VIC14 bundle。
4. 所有required replacements必须来自已验收产品，输出必须是新路径并附checksum。

### A4. VIC运行验收

1. 参数schema和VIC读取测试。
2. natural baseline与Candidate-L parent-crop单格水量/能量比较。
3. 三tile、irrigation/paddy关闭，用于隔离tile编号和Nveg问题。
4. `IRRIGATION + WATERUSE`的non-paddy、再paddy分阶段小域smoke。
5. 重点灌区和全球短期smoke，检查energy/water balance、ET、runoff、soil moisture、
   irrigation withdrawal和paddy ponding。
6. 主产品与rainfed-fallback/synthetic-natural sensitivity不混用，分开报告。

## 执行优先级

1. 立即执行A0。
2. A0通过后执行A1候选生产与地图QA。
3. A1冻结后执行A2。
4. A3在静态crop template决策后执行。
5. A4仅使用A3完整bundle，不用Cv16接口文件冒充参数bundle。

## A0/A1执行结果（2026-08-12）

- Slurm生产任务`42013539`和依赖QA任务`42013595`已结束；日志无运行时错误。
- A0发现需要空间扩展的Candidate-L crop面积从2003年`147.06 Mha`增至
  2022年`187.76 Mha`。这些格点数量多但多为低crop fraction，因此必须同时报告
  格点数和面积，不能只看格点比例。
- A1已生成2003--2022 dynamic parent-crop LAI/fcanopy/albedo候选。全部active值完整，
  inactive保持fill，LAI范围`0--7`、fcanopy范围`0.01--1`、albedo范围
  `0.006327--0.9944`，机器QA全部通过。
- 三个变量的最近formal-crop donor距离一致。按Candidate-L crop面积加权，
  p50/p90/p95/p99分别为`13.0/59.7/105.6/258.0 km`，`99.94%`在`500 km`内。
  超出`500 km`的部分使用明示的5度纬度带或全球crop-month回退。
- 机器报告位于`manifests/human_impact/crop_canopy/`，图件位于
  `figures/human_impact/crop_canopy/`。A1仍是候选，不是已发布VIC bundle。

## A2 dynamic执行结果（2026-08-12）

- 接受`500 km`作为Candidate-L parent-crop同类最近邻上限；超过部分继续保留
  明示的纬度带或全球crop-month provenance。
- Slurm任务`42014830`生成了2003--2022逐月rainfed、irrigated non-paddy和
  irrigated paddy三tile LAI/fcanopy/albedo dynamic候选。
- 三tile数值及provenance均与parent crop逐值一致。面积加权最大绝对误差为
  LAI `9.54e-7`、fcanopy `1.79e-7`、albedo `1.19e-7`，全部低于`2e-6`门限。
- NetCDF4无损压缩、class `[12,14,15]`、时间轴、坐标、chunk和checksum通过独立审计。
- 技术验收记录为
  `manifests/human_impact/crop_canopy/A2_dynamic_crop_tiles_technical_acceptance.json`。
  该产品仍只包含dynamic crop canopy，不是完整VIC parameter bundle。

## A3来源预审计结果（2026-08-12）

- 权威VIC源码树为`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`，
  审计commit为`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`。
- Image driver的non-carbon必需crop静态字段及root闭合约束已定位。
- 历史HumanImpact复制脚本依赖Marin文件和被排除的`01oc_natural`参数，
  不进入新生产线。当前soil smoke candidate也不是crop vegetation-library来源。
- VIC官方corn/soy示例为8个共同常数提供了可追溯候选；但crop height和
  root profile仍需单独确认。
- 详细记录见`docs/HumanImpact_A3_crop静态参数源审计.md`及
  `manifests/source_audit/human_impact_A3_crop_static_source_audit_20260812.json`。
- 用户已冻结VIC共同常数与`H1 + R1`。Slurm作业`42017141`已生成全球
  A3 crop static component；`1,122,622`个Candidate-L union crop格点及三tile
  identity/root closure QA通过。产品仍不是完整VIC bundle。

## 尚需科学决策

- crop vegetation-library/root template的权威来源；
- static smoke使用2003--2022全时期气候态，还是与模拟时段匹配的子时期；
- generic crop的统一height和root profile。

## v5 Cv/forcing更新后的vegetation参数缺口与未来计划（2026-08-13）

natural生产线新增`barren_fallback_v1`后，Version A v5已使用该Cv作为domain
baseline：canonical active domain内无MODIS terrestrial support的格点先作为
numerical class-14 barren；只有Candidate-L提供年度crop证据时，才允许三个crop
management tiles占用部分numerical barren。v5 Cv16及2003--2022 land-use forcing
已通过技术QA，但这不代表16类vegetation参数已同步完成。

当前组件状态：

- natural VIC14 dynamic/static LAI、fcanopy和albedo已经存在并验收，但验收active
  mask早于`barren_fallback_v1`；
- A2有2003--2022三crop-tile dynamic LAI、fcanopy、albedo，A3有三crop-tile
  root、roughness、displacement和vegetation-library常数；
- A2/A3均按旧Candidate-L footprint生产，尚未覆盖v5新增的
  `crop_from_numerical_barren` footprint；
- 尚未生成class顺序为`1--11,12 rainfed,13 urban,14 irrigated non-paddy,
  15 irrigated paddy,16 barren`的完整16-class dynamic/static参数文件；
- 因此当前`Cv16`和land-use forcing不得被当作可运行parameter bundle。

已量化缺口：

- 2003年v5 numerical-barren-to-crop共有17格，A2 LAI/fcanopy/albedo在17格全部
  缺失；A3 root、roughness和library字段在其中14格缺失；
- 2003--2022 numerical-barren-to-crop union为1,273格，必须按全年union重新审计，
  不得只补2003年；
- 2003年14,528个natural barren-fallback格中，dynamic LAI和fcanopy各缺14,128
  格，dynamic albedo缺14,528格；static 12-month产品需执行同样的逐月审计；
- v5 crop-from-numerical-barren逐年面积约0.000350--0.022254 Mha，虽然全球面积小，
  但必须参数完整，不能因面积小而留fill value。

后续生产按以下顺序执行：

1. **B0：冻结v5 activity masks。** 建立2003--2022逐年16-class mask、240个月
   activity mask及全时期union；分别保存ordinary Candidate-L crop、
   crop-from-numerical-barren和residual numerical barren provenance。
2. **B1：补齐crop canopy。** 将A1 parent-crop LAI/fcanopy/albedo扩展到v5新增
   crop footprint，再逐值复制到classes 12/14/15；不得继承numerical barren参数。
3. **B2：补齐crop static。** 将已冻结A3 template扩展到v5 crop union，确保
   root closure、roughness/displacement和全部library字段在每个活动crop tile完整。
4. **B3：补齐numerical barren。** 对v5 residual class-16 barren建立明确的dynamic
   240个月和static 12个月LAI/fcanopy/albedo，以及root和vegetation-library字段。
   该步骤必须在文档中声明是numerical compatibility fallback，不是观测到的barren。
5. **B4：组装16-class产品。** 按锁定class顺序分别生成dynamic vegetation history
   和static parameter component，不覆盖natural VIC14或旧A2/A3产品。
6. **B5：端到端硬QA。** 对每年、每月、每个`Cv>0` class-cell要求LAI、fcanopy、
   albedo、root及library字段有限且物理范围有效；检查class顺序、bare-last、Nveg、
   crop三tile identity、面积加权不变量、checksum、压缩和全球/重点区图。
7. **B6：完整bundle与smoke。** 只有B5通过后才能组装Version A parameter bundle，
   然后依次运行三tile irrigation关闭、`IRRIGATION + WATERUSE` non-paddy和paddy
   smoke；B0--B5期间不得启动正式VIC运行。

本阶段不自行决定numerical barren的LAI/fcanopy/albedo物理值。若现有正式barren
产品不能提供可追溯值，必须先向用户提交候选定义及敏感性选项，不能静默使用固定值
或远距离land-type donor。

## 仍不得做的事

- 不使用临时常数或natural donor albedo冒充正式crop albedo。
- 不把原VIC14 crop footprint上的“active complete”误解为Candidate-L新footprint已完成参数化。
- 不在A3/A4通过前宣布human-impact bundle可用于正式VIC生产。
- 不将synthetic-natural敏感性版当作观测natural baseline。
- 不在Version A稳定前启动WOFOST生产运行。
- 不把v5 Cv/forcing技术验收误写为16-class vegetation参数或完整bundle验收。
