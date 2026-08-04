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

- `dropper_legacy_compatible_5m_v1`现在具备可靠的0.5°数值回归基准和大量原始
  5′soil surface，可继续做严格provenance恢复。
- 原始surface已经包含5′版本，这比从0.5°文件插值更符合用户要求。
- 但必须核对这些5′surface与最终53列文件所采用的是同一轮Cosby路线，而不是早期
  van Genuchten试验。
- baseflow、elevation、annual precipitation、temperature和三层depth的最终组装链
  仍需分别追踪，不能全部归因于FAO/WISE。
- 0–30和30–100 cm原始soil属性只有两层，而最终VIC文件有三层；第三层如何复制、
  延伸或赋值必须从最终组装代码/数值关系中反演确认。
