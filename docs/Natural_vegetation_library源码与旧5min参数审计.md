# Natural vegetation library：源码与旧5′参数审计

## 1. 审计对象和可复现记录

旧参数文件：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc`

全字段抽样审计由 Slurm job `42017119` 完成：exit code 0，wall time 2分13秒，MaxRSS约380 MiB。机器可读结果为：

`manifests/source_audit/legacy_5min_vegetation_library.json`

本次审计针对 VIC-WUR commit：

`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`

## 2. 核心发现

旧文件中的以下字段均为逐 vegetation class 的空间常数：

- `overstory`, `rarc`, `rmin`, `RGL`；
- `rad_atten`, `wind_atten`, `trunk_ratio`, `wind_h`。

`veg_rough` 和 `displacement` 虽然带有 `month` 维，但同一 class 的12个月完全相同，也没有空间变化。旧生成脚本说明二者来自固定 canopy height：

- `displacement = height * 0.67`；
- `veg_rough = height * 0.123`。

因此它们不是由 LAI、NDVI 或 albedo 动态推导的，也不能随 LAI 一起任意变化。

## 3. VIC14 旧值

| Class | overstory | height m | rarc | rmin | RGL | rad/wind atten | trunk ratio |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 ENF | 1 | 20 | 50 | 120 | 30 | 0.5 | 0.2 |
| 2 EBF | 1 | 30 | 50 | 80 | 30 | 0.5 | 0.2 |
| 3 DNF | 1 | 10 | 40 | 120 | 30 | 0.5 | 0.2 |
| 4 DBF | 1 | 20 | 40 | 80 | 30 | 0.5 | 0.2 |
| 5 Mixed forest | 1 | 15 | 45 | 100 | 50 | 0.5 | 0.2 |
| 6 Closed shrub | 0 | 5 | 3 | 135 | 75 | 0.5 | 0.2 |
| 7 Open shrub | 0 | 5 | 2.5 | 135 | 75 | 0.5 | 0.2 |
| 8 Woody savanna | 0 | 2.5 | 3 | 110 | 75 | 0.5 | 0.2 |
| 9 Savanna | 0 | 1 | 2 | 80 | 100 | 0.5 | 0.2 |
| 10 Grassland | 0 | 0.5 | 2 | 80 | 100 | 0.5 | 0.2 |
| 11 Wetland（当前为空） | — | — | — | — | — | — | — |
| 12 Cropland | 0 | 2 | 2 | 80 | 100 | 0.5 | 0.2 |
| 13 Urban | 0 | 0.5 | 3 | 135 | 100 | 0.5 | 0.2 |
| 14 Barren | 0 | 0 | 100 | 0 | 0 | 旧文件0.5 | 旧文件0 |

`rarc/rmin` 单位为 s m-1，`RGL` 为 W m-2。`wind_h` 在所有 class 中均为10 m。

## 4. 源码中的实际作用

### overstory

它不是标签而是控制分支：影响 aerodynamic resistance、canopy/snow interception、积雪上方冠层能量交换和 grid-cell albedo。树类错误地设成0，或非树类错误设成1，会改变雪和能量过程。

### displacement、veg_rough、wind_atten、trunk_ratio

VIC 在每个 vegetation tile、每个时间步使用 `displacement` 与 `veg_rough` 计算 vegetation height、reference height 和 aerodynamic resistance。`wind_atten/trunk_ratio` 进入 overstory 风场与空气动力阻力计算。

源码在 `roughness==0` 时回退到 soil roughness。因此 bare 的零 roughness 是有定义的行为，不应为了避免0而填一个植被粗糙度。

### rad_atten

进入：

`surf_atten = (1-fcanopy) + fcanopy * exp(-rad_atten * LAI)`

它直接影响到达地表的短波衰减。因而 `fcanopy/LAI/rad_atten` 必须作为一组进行物理 QA。

### rmin、RGL、rarc

- `rmin` 和 `RGL` 进入 canopy resistance；
- `rarc` 进入 Penman 蒸散；
- 它们会直接影响 vegetation transpiration、canopy evaporation 和 potential evaporation。

因此对 crop/urban 随意复用另一类的值会改变蒸散，不能仅视为 metadata。

### wind_h

`vic_run.c` 的源码注释写着 assigned `wind_h` “is ignored below”，但变量随后仍参与 reference-height 判断和计算。基于当前代码，不能删除该字段；第一版继续保留10 m，并在 smoke test 中监控空气动力计算告警。

## 5. 对旧值的修正边界

旧文件把 barren 的 `rad_atten/wind_atten` 写成0.5。这与 Dropper 的 vegetation generation 路径不同：Dropper 会把最后一个 bare class 的 attenuation、trunk 和 overstory 设成0。

在 VIC 中真正的 bare tile 使用 `fcanopy=0`、零 vegetation height/roughness，并在 roughness 为0时回退至 soil roughness；因此新 library 候选将 class 14 的 `rad_atten/wind_atten/trunk_ratio` 统一设为0。该变化必须在 legacy comparison 中明确报告，不能声称 bitwise 复刻。

class 11 当前没有任何 `Cv>0.001` tile，也统一设为零占位。

## 6. 尚需负责人决策的 urban 问题

旧流程把 class 13 urban 当成低矮、非 overstory vegetation：height 0.5 m、非零 root、`rmin=135`。这只是兼容旧 VIC vegetation library，并不等于显式 urban land-surface physics。

第一版有两个合理选择：

1. **Legacy-compatible**：保留 class 13 的低矮 vegetation 参数，使当前 MODIS urban Cv 可运行；
2. **Naturalized urban**：在 natural run 中把 urban fraction 映射到相邻潜在自然植被。这需要额外的 potential-natural-vegetation 数据或明确填补规则。

在没有相应数据与负责人决定前，生产代码可以生成 legacy-compatible candidate，但不得把它标记为最终 natural-science choice。

## 7. 生产与 QA 结果

候选产品已完成：

- NetCDF：`outputs/natural/vegetation_library/vegetation_library_vic14_legacy5min_v1.nc`；
- 契约：`configs/vegetation_library_vic14_legacy5min_v1.yaml`；
- 机器验收：`manifests/verification/vegetation_library/vegetation_library_vic14_legacy5min_v1.json`；
- 地图：`figures/natural/vegetation_library_vic14_legacy5min_v1/`。

生成 job `42017174` 已成功写出 NetCDF，但首次绘图因 int8 masked array
不能以 NaN 填充而失败。修复只影响绘图读取，未改写产品。独立 QA job
`42017191` 已完成：wall time 2分36秒，MaxRSS 约5.39 GiB。

验收结果：

- active cells：`2,188,551`；
- 所有必需字段 finite failure：`0`；
- 12个月 `displacement` 最大差异：`0`；
- 12个月 `veg_rough` 最大差异：`0`；
- 已绘制 height、roughness、overstory、rmin 和 RGL 五张全球图。

因此该 library-only candidate 已通过结构与数值 QA。它仍保留第6节所述
urban 科学含义限制，并且还需在 strict-energy smoke test 中验证
aerodynamic/energy diagnostics；“QA通过”不等于已完成全球物理标定。
