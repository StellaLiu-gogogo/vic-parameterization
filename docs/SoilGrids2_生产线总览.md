# SoilGrids2 生产线总览

> 作用
>
> 这份文档只描述当前 `soilgrids2` 路线“生成了哪些参数，以及这些参数是如何生成的”。
> 它不替代逐项 QA，也不代表最终全球发布版，只是当前代码链路的可读总图。

## 1. 总体流程

`SoilGrids2 -> native Cosby -> 5′ 聚合 -> FAO/WISE gapfill -> 有效土层深度 -> baseflow 语义映射 -> VIC image-driver 组装`

对应代码主入口：

- [soilgrids.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids.py)
- [soilgrids_tiles.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids_tiles.py)
- [gapfill.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/gapfill.py)
- [effective_depth.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/effective_depth.py)
- [baseflow.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/baseflow.py)
- [assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/assembly.py)
- [global_assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/global_assembly.py)

## 2. 原始输入

SoilGrids2 路线的主输入是 250 m SoilGrids predictor，当前使用的属性是：

- `sand`
- `silt`
- `clay`
- `bdod`

六个标准深度层：

- `0-5cm`
- `5-15cm`
- `15-30cm`
- `30-60cm`
- `60-100cm`
- `100-200cm`

在代码里，`wv003`、`wv1500`、`cfvo`、`soc` 目前只作为 QA 参考，不是这条主生产线的输入。

## 3. SoilGrids2 最终生成的参数

### 3.1 VIC 核心水力参数

| VIC变量 | 来源 | 生成方式 | 备注 |
|---|---|---|---|
| `cosby_b` | SoilGrids texture | 连续 Cosby 参数化 | 不是历史 11 类查表 |
| `expt` | `cosby_b` | `2 * b + 3` | VIC/Campbell 关系 |
| `Ksat` | SoilGrids texture | 连续 Cosby 参数化 | 聚合时主值用算术平均 |
| `porosity` | SoilGrids texture | `theta_s` | 即饱和体积含水量 |
| `phi_s` | SoilGrids texture | Cosby 气泡压力公式 | 单位 kPa |
| `theta_fc` | SoilGrids texture | 33 kPa 处持水曲线 | field capacity |
| `theta_wp` | SoilGrids texture | 1600 kPa 处持水曲线 | wilting point |
| `resid_moist` | SoilGrids texture | 1,000,000 kPa 处持水曲线 | 当前主路线采用 Nauta 一致口径 |
| `bubble` | `expt` | `4.3 + 0.32 * expt` | Campbell bubble pressure |
| `quartz` | `sand` | `sand / 100` | 砂分数换算为 0-1 |

### 3.2 VIC 土层与派生量

| VIC变量 | 来源 | 生成方式 | 备注 |
|---|---|---|---|
| `soil_depth` | Nijssen effective depth | 3 层模型有效深度 | 不是 bedrock depth |
| `soil_density` | `bulk_density`, `porosity` | `bulk_density / (1 - porosity)` | 派生量 |
| `max_moist` | `porosity`, `soil_depth` | `porosity * depth * 1000` | 诊断冗余量；image driver 不读取 |
| `init_moist` | `Wcr_FRACT`, `porosity`, `soil_depth` | `Wcr_FRACT * porosity * depth * 1000` | 初始含水量 |

### 3.3 baseflow 参数

| VIC变量 | 来源 | 生成方式 | 备注 |
|---|---|---|---|
| `Ds` | 历史 Nijssen / baseflow 映射 | 由历史表直接转写或语义转换 | 受 `BASEFLOW` 选项约束 |
| `Dsmax` | 历史 Nijssen / baseflow 映射 | 同上 | 同上 |
| `Ws` | 历史 Nijssen / baseflow 映射 | 同上 | 同上 |
| `c` | 历史 Nijssen / baseflow 映射 | 同上 | 同上 |

### 3.4 模板字段

这些不是 soil 物理参数，但最终 image-driver 文件需要它们：

- `run_cell`
- `infilt`
- `elev`
- `avg_T`
- `dp`
- `rough`
- `snow_rough`
- `annual_prec`
- `fs_active`

### 3.5 追踪字段

这些字段用于 QA 和 provenance：

- `soil_parameter_source_flag`
- `soil_profile_source_flag`
- `gapfill_distance_degrees`
- `bulk_density_source_flag`
- `phi_s_compatibility_flag`
- `soil_depth_source_class`
- `soil_depth_nearest_distance_km`
- `baseflow_source_distance_km`

## 4. 每一步怎么生成

### 4.1 原始 SoilGrids 转单位

在 [soilgrids.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids.py) 中：

- `sand/silt/clay` 从 `g/kg` 转成 `percent`
- `bdod` 从 `cg/cm3` 转成 `kg/m3`
- texture 三分量先做 closure 检查，再按阈值归一

### 4.2 连续 Cosby 公式

在 [cosby.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/cosby.py) 中：

- `b = 3.10 + 0.157 * clay - 0.003 * sand`
- `Ksat = 612 * 10^( -0.6 + 0.0126 * sand - 0.0064 * clay )`
- `theta_s = (50.5 - 0.142 * sand - 0.037 * clay) / 100`
- `phi_s = 0.0980665 * 10^( 1.54 - 0.0095 * sand + 0.0063 * silt )`
- `theta_fc = theta_s * (33 / phi_s)^(-1 / b)`
- `theta_wp = theta_s * (1600 / phi_s)^(-1 / b)`
- `resid_moist = theta_s * (1000000 / phi_s)^(-1 / b)`
- `expt = 2 * b + 3`
- `bubble = 4.3 + 0.32 * expt`
- `quartz = sand / 100`

### 4.3 5′ 空间聚合

在 [soilgrids_tiles.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids_tiles.py) 中：

- 连续变量用 `cos(latitude)` 加权算术平均
- `Ksat` 保留三种口径：
  - 主值：算术平均
  - 诊断值：几何平均
  - 诊断值：调和平均
- 每个变量都记录有效子像元比例
- 覆盖太低的格点保持缺测，交给后续 gapfill

### 4.4 FAO/WISE gapfill

在 [gapfill.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/gapfill.py) 中：

- 先尝试同格点 FAO/WISE
- 再尝试邻近 FAO/WISE
- 再退到历史 Nijssen 同父格点
- 最后退到纬向带默认值

gapfill 仍然输出同一套 VIC 参数，而不是另起一套 schema。

### 4.5 有效土层深度

在 [effective_depth.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/effective_depth.py) 中：

- 第 1、2 层优先历史 Nijssen，有缺口时可用最近邻或 prior
- 第 3 层固定为 `100 mm` 饱和储水等效深度
- 公式为 `depth = 0.1 / porosity`

这一步的 `soil_depth` 是 VIC model-effective depth，不是 bedrock depth。

### 4.6 baseflow 语义

在 [baseflow.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/baseflow.py) 中：

- VIC image driver 支持 `ARNO` 与 `NIJSSEN2001`
- soil 文件里变量名仍然是 `Ds/Dsmax/Ws/c`
- 真正物理语义由 `BASEFLOW` 选项决定
- 读取后可发生内部转换，不是简单“文件里写什么就代表什么”

### 4.7 最终组装

在 [assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/assembly.py) 和 [global_assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/global_assembly.py) 中：

- 把 tile 级参数拼成完整 image-driver soil 文件
- 继承模板字段
- 写入 `soil_density / init_moist / max_moist`
- 用 canonical mask 约束 active cell
- 写入 provenance 属性和 QA 标志

### 4.8 VIC 含水量约束

在 [vic_constraints.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/vic_constraints.py) 中，canonical mask 之后执行：

- 强制 active cell 满足 `resid_moist < theta_wp`，其中 `theta_wp = Wpwp_FRACT * porosity`
- 对 Cosby、gap-fill 和 default 来源，按 `Wcr_FRACT = Wpwp_FRACT + 0.7 * (Wfc_FRACT - Wpwp_FRACT)` 重算临界含水量
- 对保留历史值的来源，如果 `Wcr_FRACT < Wpwp_FRACT`，则把 `Wcr_FRACT` 最小幅度抬到 wilting point 之上
- 任何修复若导致 `Wpwp_FRACT > Wfc_FRACT` 或 `Wcr_FRACT > Wfc_FRACT`，立即失败，不静默截断
- 全局属性分别记录 wilting-point 和 critical-moisture 修复数量，供 tile QA 与最终验收汇总

该步骤写入新的 `vic_constraints` 候选目录，不覆盖 canonical masked 产品。

## 5. 哪些变量是“主产物”

主产物建议这样理解：

- 直接由 SoilGrids2 + Cosby 得到：`Ksat`, `porosity`, `phi_s`, `theta_fc`, `theta_wp`, `resid_moist`, `cosby_b`, `expt`, `bubble`, `quartz`
- 由有效深度方案得到：`soil_depth`
- 由 baseflow 语义映射得到：`Ds`, `Dsmax`, `Ws`, `c`
- 由组装步骤派生：`soil_density`, `init_moist`, `max_moist`

## 6. 重要语义提醒

1. `soil_depth` 不是观测 bedrock depth，而是 VIC 的模型有效深度。
2. `resid_moist` 不能简单设为 0，也不能随便沿用历史模板值。
3. `Ds/Dsmax/Ws/c` 的物理意义依赖 VIC `BASEFLOW` 选项，文件变量名本身不够。
4. `Ksat` 在 5′ 聚合阶段保留了多种诊断口径，但主值仍是算术平均。
5. gapfill/default 值是为了完成 VIC 参数完整性，不应误读为目标格点观测。
6. 当前 image driver 不从 NetCDF 读取 `max_moist`。它在初始化时由
   `depth * (1 - bulk_density / soil_density) * 1000` 计算；文件中的同名变量仅用于
   QA，不控制模拟。

## 7. 当前可直接用于验收的阅读顺序

如果你只想快速查一遍这条线，建议按这个顺序看：

1. [configs/soil/soilgrids2_cosby.yaml](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/configs/soil/soilgrids2_cosby.yaml)
2. [src/vic_parameter/soil/soilgrids.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids.py)
3. [src/vic_parameter/soil/soilgrids_tiles.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/soilgrids_tiles.py)
4. [src/vic_parameter/soil/gapfill.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/gapfill.py)
5. [src/vic_parameter/soil/effective_depth.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/effective_depth.py)
6. [src/vic_parameter/soil/baseflow.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/baseflow.py)
7. [src/vic_parameter/soil/assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/assembly.py)
8. [src/vic_parameter/soil/global_assembly.py](/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src/vic_parameter/soil/global_assembly.py)

## 8. 当前状态

这条线已经不是“只有 SoilGrids2 单独参数”的概念，而是：

- SoilGrids2 连续 Cosby 主线
- FAO/WISE 缺口补齐
- Nijssen 有效深度
- VIC baseflow 语义映射
- image driver 完整组装

## 9. 正式验收结论（2026-08-11）

SoilGrids2-Cosby-residual v10 已通过全局 schema、mask、缺测、物理约束、checksum、
Cartopy 空间图和 VIC image-driver 一日 cold-start smoke test，批准作为本工程已验收
soil 生产线。该结论是参数完整性、物理结构和可初始化性验收，不等同于流量或水量平衡
性能优于其他路线。

验收对照文件
`/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc`
是 2025 年 4 月组装的 Nauta VIC-MPR 5′ prior，不是 Dropper 0.5° 参数的直接
重采样。其 `max_moist` 标注和存储为 `m3/m3`，与 VIC 内部的 mm 储水量不同，因此
旧图包中该变量的直接差异面板不作为验收证据。后续绘图代码改为从对照文件的
`depth`、`bulk_density` 和 `soil_density` 重建可比的 runtime `max_moist`。

当前源码证据为
`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC` 的 `modflow_coupled` 分支、commit
`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`：`vic_init.c` 不读取 NetCDF
`max_moist`，而在初始化中计算 porosity 和每层最大储水量。故候选文件保留
`max_moist` 只作为可复算的诊断变量。

产品若重新生成或科学配置发生变化，必须重新检查：

- canonical mask 是否完全一致
- `BASEFLOW` 语义是否与文件变量一致
- `resid_moist < theta_wp < theta_fc < porosity` 是否全局成立
- 最终产品能否通过 VIC image driver smoke test
