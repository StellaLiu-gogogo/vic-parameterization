# Routing 传播参数同口径审计

## 结论

30″ 路径上尺度与 5′ DEM 河网的最终比较必须只更换
`downstream_id/downstream`，其余传播口径固定。新工具
`tools/build_routing_propagation_parameters.py` 从任意已审查的 5′ D8
拓扑生成 strict-compatible 的 `cell_dist`、`cell_area`、`tp`、
`uh_runoff` 和 `uh_inflow`。

旧文件重建验证（2,188,551 active cells）：

- `cell_dist` 最大绝对差 `9.93e-10 m`；
- `cell_area` 最大绝对差 `4.92e-6 m2`；
- `tp` 转为 float32 后不一致数为 `0`。

这些微小 double 差异来自运算表达式/舍入，不影响存储的 `tp`。

## 固定口径

- 地球半径：6,371,000 m，haversine 中心距；
- N/S 用 meridional，E/W 用 zonal，对角用 diagonal；
- self-link/outlet 按旧规则使用 zonal width，不是零距离；
- `cell_area = zonal * meridional`（这是旧近似，不是椭球面积）；
- `min_tp=1000 s`，Kirpich/SCS 公式不变；
- 时间轴 `0..172800 s`、间隔 3600 s，共 49 点；
- SCS UH 逐 cell 离散归一；
- river Green UH：velocity=1、diffusion=2000，逐 cell 离散归一；
- inactive integer fill=-1、float fill=1e20；
- NetCDF4 zlib compression level=7，UH chunk `(1, min(240,nlat), nlon)`；
- 工具拒绝覆盖输出，并先写 `.partial` 后原子改名。

工具严格拒绝非 D8 粗网格链接。经度首尾相邻视为 periodic D8；其余跨越
多个粗格的 link 必须先在 topology 阶段解决，不能用直线距离悄悄接受。

## 坡度下限：待明确记录的科学选择

历史 strict 代码只对 `slope == 0` 替换 `1e-5`，因此极小正坡度没有下限。
旧 strict 文件的 `tp` 最大值为约 `1.5809236e11 s`（约 5,010 年），显然
远长于 49 点/2 日 UH 窗口。已有灵敏度结果为：

| floor | affected | max tp (s) | tp > 2 days |
|---:|---:|---:|---:|
| 1e-6 | 10,104 | 235,358 | 4,720 |
| 1e-5 | 10,378 | 96,991 | 0 |
| 1e-4 | 12,510 | 39,970 | 0 |

因此新工具默认候选是 `maximum(slope,1e-5)`；`--legacy-zero-only` 仅用于
数值复现旧 strict。选择 `1e-5` 会改变 `tp/uh_runoff`，不会改变 topology、
`cell_dist/cell_area` 或 `uh_inflow`。最终产品采用哪个 policy 必须写入
manifest，不能把旧复现与科学修正混为一谈。

## 3 日 smoke 的负 discharge 不是 UH 凭空生成

三个 routing 参数候选均出现近乎相同负值（7999/7999/7997，最小值均
`-137.6551 m3/s`）。输入直接证据：

- init state 的 `STATE_DISCHARGE_DT` 有 173,061 个负值，最小 `-6.58449`；
- routing forcing 的 `discharge_mf` 有 86,279 个负值，最小 `-92.31583`；
- smoke 配置同时启用该 init state 与 `ROUTING_FORCE TRUE`。

`rout_restore.c` 原样恢复 `STATE_DISCHARGE_DT`；`rout_basin_run.c` 将 routing
forcing 和 upstream state 相加后卷积，二者都没有非负截断。本审计生成的
两种 UH 权重均非负且逐 cell 和为 1，所以它们不能由非负输入创造负流量。
负 state/forcing 可沿上游叠加，足以解释输出负值；三个候选最小值完全相同
也不支持把问题归因于 slope floor。

若要把 VIC smoke 纳入最终选择，建议另做同一短窗口的
“零 routing state + `ROUTING_FORCE FALSE`”控制实验。是否允许这么改变实验
边界属于科学选择，本工具不自动执行。

## 使用

Slurm 草案为 `slurm/build_routing_propagation_parameters.slurm`。它要求显式
设置 `ROUTING_TOPOLOGY` 和全新 `ROUTING_OUTPUT`，未提交任何 job。
