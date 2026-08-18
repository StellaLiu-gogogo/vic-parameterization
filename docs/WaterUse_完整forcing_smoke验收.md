# 完整 water-use forcing 的 VIC smoke test 验收

> 日期：2026-08-18　　Slurm array `42085811`
> 目的：验证重建的全部 water-use forcing 与参数文件在 VIC 中可读、可用、不破坏水量闭合。

## 1. 配置

2010-01-01…03，全球 5′，32 MPI，复用 routing smoke 的骨架（含 `INIT_STATE`）。
挂载**全部 9 条 water-use forcing** 与新的参数文件：

| 条目 | 来源 |
|---|---|
| `MUN_DEMAND` / `MUN_CONSUMPTION` | `sectors/v1.1.0_20260818/histsoc/domestic/` |
| `MAN_DEMAND` / `MAN_CONSUMPTION` | `sectors/v1.1.0_20260818/histsoc/industrial/` |
| `LIV_DEMAND` | `livestock/v1.1.0_20260818/demand/` |
| `LIV_CONSUMPTION` | `livestock/v1.1.0_20260818/cons/` |
| `MUN_/MAN_/LIV_GROUNDWATER` | `gwfrac/v1.1.0_20260818/` |
| `WATERUSE_PARAMETERS` | `receiving_network/v1.0.0_20260817/` |
| `DECOMPOSITION_PARAMETERS` | 同上（water-use 专用分组） |

`IRRIGATION = FALSE`（irrigation gwfrac 是参数不是 forcing，且 irrigation 参数尚未重建）。

跑两条线：

- **`GWM = TRUE`** —— 与 MODFLOW 单向耦合的生产线，保留外部 `DISCHARGE` baseflow forcing；
- **`GWM = FALSE`** —— benchmark 线，gwfrac 真正参与水量分配，
  同时**关闭** `ROUTING_FORCE`（外部 baseflow 是 MODFLOW 产物，VIC 自算 baseflow 时再喂入会重复计入）。

## 2. 结果：两条线均通过

| | GWM=TRUE | GWM=FALSE |
|---|---|---|
| 退出码 | **0** | **0** |
| 耗时 | 11 min 26 s | 29 min 53 s |
| `[ERROR]` | **0** | **0** |
| `wu_set_routing_order made no progress` | 无 | 无 |
| `No receiving cells were found` | 无 | 无 |
| 输出 | 3 个时间步，145 MB | 3 个时间步，126 MB |

唯一的 `[WARN]` 是与 water use 无关的 `QUICK_FLUX`/`Nnodes` 提示。

`GWM=FALSE` 慢 2.6 倍是预期的：该模式下 `calculate_availability_local`
（`wu_run_local.c:96-137`）要逐植被 tile、逐雪带累加土壤最深层可用水。

## 3. 水量闭合：**没有因 water use 而变差**

| 运行 | `OUT_WATER_ERROR` max | mean | >1e-6 的格点 |
|---|---|---|---|
| 仅 receiving network（需求为 0） | 0.1048 | 1.79e-05 | 16,577 |
| 完整 forcing，GWM=TRUE | **0.1048** | **1.79e-05** | **16,577** |
| 完整 forcing，GWM=FALSE | **0.1048** | **1.79e-05** | 16,577 |

三者**完全相同**。残余误差是陆面/路由本身既有的，与 water-use forcing 无关。

## 4. forcing 确实被应用（不是被静默忽略）

在**其他设置完全一致**的前提下，对比「完整 forcing GWM=TRUE」与「仅 receiving，需求为 0」：

- 河道流量发生变化的格点：**5,126,705 / 6,565,653 = 78.1%**
- 变化量：mean **−0.019 m³/s**，min −41.7，max +85.8

全球净效应为负（取水），局地出现正值来自回流（`1 − consumption_fraction`）
与 remote withdrawal 的跨格点调配。这证明九条 forcing 被读入并真实参与了水量分配。

## 5. 一处需要澄清的比较

`GWM=TRUE` 与 `GWM=FALSE` 两次运行的平均河道流量分别为 38.4 与 139.4 m³/s。
**这个 3.6 倍的差异不能归因于 water use**，因为两个配置同时改了
`ROUTING_FORCE`（前者用外部 MODFLOW baseflow，后者用 VIC 自算 baseflow）。
两者的流量量级不可直接比较；本 smoke 也不以此为验收指标。
water-use 本身的效应由 §4 的同配置对比给出。

## 6. 结论与遗留

**通过**。重建的 water-use forcing 与参数文件在 VIC 的两种 GWM 模式下都能正常读取与运行，
不引入水量闭合误差，且确实改变了水文状态。

遗留：

1. 仅跑 3 天，未做长时段与 restart 一致性检验。
2. `IRRIGATION = FALSE`；irrigation 参数（含静态 gwfrac 与 efficiency）尚未重建，
   `IRRIGATION + WATERUSE` 的组合未测。
3. 未做 SSP 期 forcing 的 smoke（接口与 histsoc 相同，风险低）。
4. 未检验 `NONRENEWABLE_WITHDRAWAL = TRUE` 的分支。
