# Dropper 使用的 Nijssen 原始 soil 文件来源追踪

> 日期：2026-08-04。范围为只读证据追踪，未修改来源文件。

## 1. 文件定位

Dropper 的账户级 `Data` 目录包含：

| 文件 | 大小/结构 | 作用 |
|---|---|---|
| `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/0.5deg/global_soil_param_new` | 20,212,962 bytes；61,345行；每行53列 | Dropper 0.5° baseflow、soil、depth 和 infilt 转换脚本的直接输入 |
| `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/2deg/world.soil.parameter.hdr` | 432 bytes；48个原始token | 53列数据的紧凑header，需按Dropper规则展开 |
| `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/vic_global_2001/config/vicsoil/world.soil.parameter.hdr` | 432 bytes | Nijssen 2001发布包内的header副本 |
| `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/vicsoil_global.tar.gz` | 43,094,199 bytes | 原始soil数据库、生成说明、surface和程序资料 |
| `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Nijssen2001/vic_global_2001.tar.gz` | 1,045,052,351 bytes | Nijssen 2001模拟、参数、forcing、源码与说明发布包 |

两个header的SHA-256均为：

```text
feebc0a82091b9f13f88d7f3af318dbdb089fb47a4c5bbeeb9eff073ffb19c5f
```

文件时间均为2021-11-11，所有者显示为`nobody`。这是归档迁移/解包时间，不能作为
科学产品生成日期。

## 2. Dropper 脚本的角色

Dropper 的以下脚本读取 `global_soil_param_new`：

- `CreateBaseflowMap_Nijssen_0.5deg.R`：读取第6至9列形成D1-D4地图；
- `CreateSoilMap_Nijssen_0.5deg.R`：根据header提取三层hydraulic/thermal soil字段；
- `CreateInfiltMap_Nijssen_0.5deg.R`：提取variable infiltration参数；
- `CreateDepthMap_Nijssen_0.5deg.R`：提取三层depth；
- 其他0.5°组装脚本把这些RDS转换结果写入Dropper的VIC NetCDF。

在Dropper树中未发现写出名为`global_soil_param_new`或
`world.soil.parameter.hdr`的脚本。因此两者不是Dropper本地计算产物，而是作为
Nijssen/UW VIC已发布输入导入。

数据与header并非简单一一对应：`global_soil_param_new`每行53列，而header只有48个
token。`CreateSoilMap_Nijssen_0.5deg.R`保留header第1至27项，把header中的单个
`bubble`和`quartz`位置分别展开为`bubble[1:3]`和`quartz[1:3]`，再接header第30至
48项并追加`frozen_flag`，最终构造53个字段名。这是历史格式契约，不是header损坏。

## 3. 已确认的上游生成链

`vicsoil_global.tar.gz`中的`soil.readme`明确描述：

1. 原始空间土壤图为全球5 arc-minute FAO Digital Soil Map of the World。
2. 土壤剖面属性来自WISE pedon/soil-horizon database。
3. Windows版SoilData按FAO map unit和指定深度生成属性及统计。
4. SoilData先生成5′ IDRISI surface；`Scalesrf.c`再聚合到5′整数倍分辨率。
5. 全球应用采用0–30 cm topsoil和30–100 cm subsoil。
6. 最初尝试van Genuchten参数，后来生产路线改为soil-texture based hydraulic
   parameters。
7. sand、silt、clay和bulk density来自SoilData；USDA texture triangle确定texture
   class，再利用Cosby et al. (1984) lookup table生成hydraulic properties。

归档中实际包含FAO map文件、WISE ASCII数据库、SoilData程序、5′和0.5°surface、
`Scalesrf.c`、USDA triangle相关程序和Cosby派生surface，因此这不是只有说明而没有
原始素材的空壳归档。

## 4. `global_soil_param_new`的身份

该文件具有VIC官方全球0.5°参数文件的标准名称和53列布局：

```text
runflag gridcell lat lon bi d1 d2 d3 d4
N[1:3] Ksat[1:3] phi_s[1:3] init_moist[1:3] elevation
depth[1:3] avg_T dp bubble quartz bulk_density[1:3]
soil_density[1:3] off_gmt Wcr[1:3] Wp[1:3]
surface_roughness snow_roughness annual_prec residual[1:3]
```

VIC官方历史数据页将其归入“Global VIC Input Parameters at 0.5-Degree
Resolution”。VIC 5参数转换示例也直接用同名文件作为旧版全球参数输入。

当前可以确认它源于Nijssen/UW VIC全球参数发布链，而不是Dropper生成。尚未在本地
归档中找到一个单独脚本完成以下最终步骤：把soil surfaces与baseflow、elevation、
temperature、roughness、precipitation等非soil字段组装为53列
`global_soil_param_new`。因此不能把`vicsoil_global`内某个单一程序误标为该文件的
完整生成器。

## 5. 对5′复刻路线的影响

- `vic_soil_fao_wise_cosby_5m_v1`现在具备可靠的0.5°数值回归基准和大量原始
  5′soil surface，可继续做严格provenance恢复。
- 原始surface已经包含5′版本，这比从0.5°文件插值更符合用户要求。
- 但必须核对这些5′surface与最终53列文件所采用的是同一轮Cosby路线，而不是早期
  van Genuchten试验。
- baseflow、elevation、annual precipitation、temperature和三层depth的最终组装链
  仍需分别追踪，不能全部归因于FAO/WISE。
- 0–30和30–100 cm原始soil属性只有两层，而最终VIC文件有三层。对61,345个0.5°
  格点的数值反演已确认：第三层的`N`、`Ksat`、`phi_s`、bulk/soil density、
  `Wcr`、`Wp`和residual逐格复制第二层，精确一致率均为100%；第三层厚度按
  `depth3 = 100 mm / (porosity * 1000 mm m-1)`构造，使每格第三层饱和储水量为
  100 mm（文本舍入后范围99.9978–100.0033 mm）。这一规则现已实现为自动回归测试。

### Soil depth科学语义决策

当前5′生产采用Nijssen有效储水层厚路线，但必须在NetCDF和QA中标记：

- `depth[0]`保持历史浅层结构；
- `depth[1]`是VIC水文桶的**model-effective storage depth**，是可调参数，不是
  observation-based soil thickness或depth to bedrock；
- `depth[2] = 100 / (1000 * porosity)` m，是100 mm饱和储水量的等效厚度，
  同样不是观测地层厚度；
- Pelletier 2016和Shangguan 2017只用于物理合理性QA和独立敏感性试验，不在
  主生产中静默替换这套有效深度。

因此，即使文件变量名仍为`depth`，也不得在provenance中将它描述为全球
观测soil depth。后续若用流量或water-balance目标重新校准`depth[1]`，必须发布
新的calibration manifest，不覆盖prior产品。

## 6. Cosby查表与空间聚合顺序

归档说明和`soilprogram/Scalesrf.c`共同锁定了历史水力属性的操作顺序：

1. 在原始5′ FAO/WISE格点上取得sand、silt、clay并运行USDA texture多边形分类器；
2. 对每个5′类别应用Cosby (1984)离散查表，得到`Ksat`、porosity、field capacity、
   wilting point和Cosby `b`；
3. 对每个派生属性面分别运行`Scalesrf.c`，按目标格内有效5′像元做算术平均。

这与“先把sand/clay聚合到目标网格，再应用连续Cosby PTF”不是同一算法。后者属于
Nauta MPR或后续区域脚本的另一条参数化路线，不能标成历史兼容复刻。

`Scalesrf.c:289-323`的精确缺测语义是：`-2`为ocean，`-1`为void；两者都不参与
均值。只有目标块全部为ocean时输出`-2`，无有效值且非全ocean时输出`-1`，否则输出
全部有效像元的无权算术平均。Python实现位于
`src/vic_parameter/soil/legacy_texture.py`并有独立单元测试。

生产查表必须使用归档内实际的`cosby.1984.csv`，不能替换为新版VIC文档中的另一张
12类表。归档表包含11个有水力属性的类别，`Ksat`已是mm/day，porosity、field
capacity和wilting point以百分数保存。转换为VIC变量时：

- `expt = 3 + 2b`；
- `Wcr_FRACT = 0.8 * field_capacity / porosity`；
- `Wpwp_FRACT = wilting_point / porosity`。

USDA分类器会把边界点输出为斜杠分隔的多个类别；`texture2prop.awk`对各类别的每个
属性取算术平均。已保存的0.5° topsoil分类中有63格为
`sandy loam/sandy clay loam`、1格为`silty clay loam/clay loam`，没有纯`silt`格点。
这些边界行为已纳入Python回归测试。

## 7. 发布包中的装配阶段证据

`vic_global_2001.tar.gz`还包含：

- `config/vicsoil/soil_uncal.txt`：完整48列未校准2°参数；
- `config/vicsoil/soil_cal_tran.merged.txt`：完整48列校准后2°参数；
- `config/vicsoil/world.soil.parameter.hdr`：字段契约；
- `misc/soildepth.*.nc.gz`和`misc/soilstorage.*.nc.gz`：校准前后层厚和储量诊断。

逐行示例表明，校准阶段会改变`b_infilt`、前两层`expt`和`Ksat`、第二层厚度及相应
`init_moist`，而第三层保留固定100 mm饱和储量构造。baseflow四参数在该示例中保持
Nijssen2001语义。由此可区分“FAO/WISE先验soil属性”和“水文校准后VIC参数”，二者
不得混合成一套未经标识的5′产品。

仍未发现生成0.5° `global_soil_param_new`的单一完整装配脚本。因此legacy-compatible
5′路线可以严格复刻已锁定的soil texture/hydraulic和第三层规则，但校准字段不能由
2°或0.5°值直接空间细化后宣称为5′原生参数。最终生产前必须为这些字段选择明确策略：
保持未校准先验、进行新的5′校准，或作为带显式来源标记的历史兼容常数/映射。

使用`0.0051`绝对容差和`1e-6`相对容差排除文本舍入后，3462个2°格点中只有以下
字段发生有意义变化：

| 字段 | 变化格点比例 | 判读 |
|---|---:|---|
| `runflag` | 38.33% | 校准/模拟选择掩膜，不是raw soil属性 |
| `bi` | 100% | variable infiltration校准参数 |
| `N[1]` | 66.64% | 第一层`expt`校准 |
| `N[2]` | 77.09% | 第二层`expt`校准 |
| `Ksat[1]` | 79.95% | 第一层conductivity校准 |
| `Ksat[2]` | 83.82% | 第二层conductivity校准 |
| `depth[2]` | 100% | 第二层储量/层厚校准 |
| `init_moist[2]` | 100% | 随第二层厚度联动重算 |

其余字段在当前容差下没有实质变化。机器可读证据为
`manifests/soil/nijssen_2deg_calibration_delta_v1.json`，生成命令为
`vic-soil compare-historical`。因此最终53列装配的raw-soil部分已经足以开展tile复刻，
但上述校准字段在选择显式校准策略前必须强制失败，不能自动继承粗分辨率值。
