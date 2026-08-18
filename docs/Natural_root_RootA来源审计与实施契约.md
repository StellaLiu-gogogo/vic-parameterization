# Natural run Root-A：来源审计与实施契约

## 1. 本文目的

本文用于让另一台 HPC 上的执行 agent 在不依赖当前对话的情况下，准确理解 natural run 第一版根系参数（Root-A）的科学意图、来源证据、尚未解决的问题和验收门槛。

本文不授权修改任何既有 `vic_global` 产品。所有新产品必须写入 `vic_parameter` 工程指定的 staging/output 目录，并使用新文件名。

## 2. 已锁定的科学意图

- Root-A 先沿用旧流程的植被类型特异参数，作为可运行、可追溯的 baseline。
- 根系参数是静态参数，不随月份或年份改变。
- 当前 natural vegetation 分类继续使用 MODIS MCD12Q1 `LC_Type2` 映射后的 VIC14 轴。
- `LC_Type2=0` 水体不映射为 vegetation；原始 class 11 permanent wetland 在当前数据中为空；最终 VIC14 轴的 class 11 因而无有效覆盖。
- bare（VIC14 class 14）没有植物根系，`root_depth=root_fract=0`。
- Zeng (2001) 根深分布作为后续 Root-B 敏感性试验，不进入首个 baseline。

## 3. “Dropper 方法”包含两个不同层次，不能混称

### 3.1 通用函数的默认值

Dropper 的通用函数
`/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Support/generateFunctions.R`
在调用方未传入 root 数据时使用：

- 非 bare：三段 `root_depth=[0.3, 0.7, 0.0] m`
- 非 bare：三段 `root_fract=[0.5, 0.5, 0.0]`
- 最后一类 bare：全零

这只是 fallback/default，不等于 Dropper 全球正式生产文件的实际 root 来源。

### 3.2 Dropper 全球正式生产链

Dropper 的 `generateVICWUR.R` 使用 MIRCA 聚合后的 vegetation 参数；其 natural classes 又来自 `vegetation_params_VlietDouc_global.nc`。VlietDouc 中的 root 来自旧 VIC vegetation text：

1. `CreateRootMap_Vliet_0.5deg.R` 读取 `Data/Primary/vanVliet2016/global_veg_param.txt`；
2. 从每个旧 VIC vegetation record 提取前两段 root depth/fraction；
3. 第三段显式置零；
4. `generateVlietDouc.R` 写入空间变化的 0.5° root maps；
5. `generateAggregated.R` 把 natural classes 复制进最终 MIRCA vegetation 文件。

因此，严格意义上的 Dropper 全球产品 root 是“旧 Vliet vegetation 参数的空间图”，不是统一的 0.3/0.7 m、0.5/0.5 默认值。Dropper 的 `Data/` 原始数据目前不在可读取的备份代码树中，无法仅凭代码精确重建其每格数值。

## 4. 你此前 5′ 产品实际采用的方法

旧脚本：

- `00pre_analysis/downscaling5min/04Vegetation/02SaveDefaultVars.R`
- `00pre_analysis/downscaling5min/04Vegetation/05GenerateNetCDF.R`

`02SaveDefaultVars.R` 从 `Saves/vegetation_mapping.csv` 按 VIC class 聚合 vegetation library 的 `root.depth.*` 和 `root.frac.*`。该 CSV 已从 nobackup 移走；README 声称位于 archive，但 2026-08-12 从 `login201` 检查时 `/archive/ESG/liu297` 不可见。因此原始表目前不能作为可移植输入。

不过最终旧参数文件仍可反向审计：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc`

在所有抽样有效 tile 上，其 root 参数均为空间常数：

| VIC14 class | 名称 | root depth (m) | root fraction |
|---:|---|---|---|
| 1 | Evergreen needleleaf forest | 0.3, 0.7, 0.0 | 0.3, 0.7, 0.0 |
| 2 | Evergreen broadleaf forest | 0.3, 0.7, 0.0 | 0.3, 0.7, 0.0 |
| 3 | Deciduous needleleaf forest | 0.3, 0.7, 0.0 | 0.3, 0.7, 0.0 |
| 4 | Deciduous broadleaf forest | 0.3, 0.7, 0.0 | 0.3, 0.7, 0.0 |
| 5 | Mixed forest | 0.3, 0.7, 0.0 | 0.3, 0.7, 0.0 |
| 6 | Closed shrubland | 0.3, 0.7, 0.0 | 0.6, 0.4, 0.0 |
| 7 | Open shrubland | 0.3, 0.7, 0.0 | 0.7, 0.3, 0.0 |
| 8 | Woody savanna | 0.3, 0.7, 0.0 | 0.7, 0.3, 0.0 |
| 9 | Savanna | 0.3, 0.7, 0.0 | 0.6, 0.4, 0.0 |
| 10 | Grassland | 0.3, 0.7, 0.0 | 0.8, 0.2, 0.0 |
| 11 | Permanent wetland (empty) | 0, 0, 0 | 0, 0, 0 |
| 12 | Cropland | 0.3, 0.7, 0.0 | 0.8, 0.2, 0.0 |
| 13 | Urban/built-up | 0.3, 0.7, 0.0 | 0.8, 0.2, 0.0 |
| 14 | Barren | 0, 0, 0 | 0, 0, 0 |

这说明旧 5′ 迁移流程与 Dropper 全球 Vliet 路线并不相同。

## 5. Root-A 的实施定义

首个 natural baseline 的 Root-A 定义为“精确复刻旧 5′ 最终文件中已经实际使用的 VIC14 常数表”，而不是冒充复刻已缺失原始数据的 Dropper Vliet 空间图。

选择理由：

- 与用户要求的“先按原本方法做一版”一致；
- 数值可从已运行过的参数文件独立验证；
- 不需要把 0.5° 空间图伪装成 5′ 信息；
- 允许将根系不确定性与新 soil、MODIS vegetation、energy-balance 调试分离。

## 6. 生成规则

- 输出维度必须为 `(veg_class, root_zone, lat, lon)`。
- active land cell 且 `Cv(class)>0.001`：写入上表常数。
- active land cell 但该 class 不存在：建议仍写入该 class 的合法 library 常数，以满足 image driver 的静态 library 读取；是否按 tile mask 清零必须由源码审计和小规模 smoke test 最终锁定。
- inactive cell：写变量 `_FillValue`，不能写 0 冒充有效值。
- class 11 与 class 14：写全零 library 值；inactive cell 仍为 `_FillValue`。
- 每个有效 vegetated class 必须满足 `sum(root_fract)=1`；bare/empty class 必须为 0。
- 每个有效 vegetated class 的总 root depth 为 1.0 m；后续必须检查 soil profile 总厚度不小于 root depth，避免 VIC 截断造成隐式改变。
- NetCDF-4 压缩、shuffle、合理 chunking；不得为了压缩改变 dtype 或有效数值。

## 7. 必须通过的 QA

1. schema、维度顺序、坐标和 fill value 与目标 parameter schema 一致；
2. active/inactive mask 一致；
3. 每类每个 root zone 的 min/max/unique 值与契约一致；
4. `sum(root_fract)` 对所有有效 vegetated tiles 在容差 `1e-6` 内等于 1；
5. class 11、14 root 全零；
6. 任意有效 root depth 不为负；
7. root 总深度与 soil 总深度冲突的 cell 数、面积和地图必须报告；
8. Cartopy 图至少包括全球各类 total root depth、浅层 root fraction，以及冲突位置；重点流域局部图作为 smoke-test handoff 的附件；
9. 与旧 5′ 文件逐类抽样比对，数值必须完全一致；
10. 生成 manifest，记录代码 commit、输入路径、输入校验和、输出校验和、时间和环境。

## 8. Root-B（暂不生产）

候选方法为 Zeng (2001), *Global Vegetation Root Distribution for Land Modeling*。常见累计根比例形式为：

`Y(d) = 1 - 0.5 * (exp(-a*d) + exp(-b*d))`

其中参数按 vegetation type 变化。Root-B 需要单独完成：原论文表格复核、VIC14 映射、离散到 VIC root zones/soil layers 的算法、质量守恒验证和敏感性试验。不得直接用累计曲线值充当每段 `root_fract`。

## 9. 尚未关闭的问题

- 找回 archive 中原始 `vegetation_mapping.csv` 后，要核对反推常数表是否完整一致。
- 源码审计要确认 image driver 对“Cv=0 但 library root 非零”的读取约束。
- urban class 是否应作为 vegetated tile 保留 root，只属于旧流程复刻；在最终自然植被科学设计中可另设决策，不在 Root-A 中静默改变。
- Root-A 通过后，再决定是否值得重建 Dropper Vliet 空间图，或直接进入 Zeng Root-B。

## 10. 2026-08-12 全球候选生产与验收结果

Slurm job `42016092` 成功完成（exit code 0，wall time 1分34秒，MaxRSS约7.20 GiB）。生成：

- `outputs/natural/root/root_vic14_legacy5min_v1.nc`（约26 MiB）；
- `manifests/verification/root/root_vic14_legacy5min_v1.json`；
- `figures/natural/root_vic14_legacy5min_v1/` 下3张全球图和5张重点区域图。

数值硬检查：

- active cells：2,188,551；
- negative root depth/fraction：0；
- 有效 vegetation tile 的 root-fraction sum 失败数：0；
- root NetCDF SHA256：`fa43bec4c369c8c0d490f20082c5ebe3794ed5e7baa250bc658577f04a0c1b8a`。

发现32,350个 active cells（占 active cells 的1.4781%）的 Root-A 总深度1 m超过当前旧 parameter file 的 soil-profile 总深度。空间上集中在高纬、山地和薄土区。这不是文件生成错误，而是旧固定 root depth 与空间变化 soil depth 的物理冲突。

因此当前状态为：

- Root-A 的“旧5′方法数值复刻”已经通过；
- Root-A 尚未被批准写入最终 natural bundle；
- 最终 bundle 必须使用选定的新 soil 候选重新执行冲突检查；
- 未经明确科学决策，不得静默截断 root depth、加厚 soil profile 或重新归一化被截断的 root fractions。
