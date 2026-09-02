# 任务：核心雪模块 `snow_melt.c` 的 pack 近零热容除法 + 冷含量转移顺序错误

> 提出方：H 线运行验证侧，2026-08-25
> 优先级：**非阻塞**（单格点、纯记账、全年 1 次），但这是**真正的入口**，
> 与已合入的 `fix-luapply-pack-capacity-guard` 不是同一处。
> 分支要求：**新建分支**，不要在 `fix-surf-eb-errorprint-canoplayerbnd`
> 或 `fix-luapply-pack-capacity-guard` 上改。

## 0. 先纠正一个已经发生的误判，避免重复走弯路

分支 `fix-luapply-pack-capacity-guard`（`8fb04973`）按更早的任务书加固了
**landuse 插件**的 `lu_apply` / `get_heat_capacities`。那个改动本身是对的
（尤其修掉了零热容分支单向丢弃负能量的缺陷），**但它修不好本文要说的爆点**。

**证据**（Gate H3 全年运行，Snellius job `26012528`，2003 整年）：

1. `lu_apply()` 被三层门控：`plugin_simulation.c:46` → `lu_forcing()` →
   `lu_force.c:69` 的 `if (plugin_global_param.forcerun[FORCING_CV])`。
   CV 是 **YEAR 频率**，该标志只在 `dmy[current].year != dmy[current-1].year`
   （及首步 `current == 0`）置位。
2. 该运行 `Nrecs = 365`，严格 2003-01-01…12-31，**年份从不变化** →
   `lu_apply()` 全程只在 **2003-01-01 执行过一次**。
3. 各 rank 日志中 `lu_apply` 的能量守恒诊断触发次数 **= 0**。
4. 爆点出现在 **2003-12**，且灌溉开/关两臂**逐位相同**，
   在 **14 类与 16 类两种 bundle** 下数值完全一致（5 位有效数字）。

因此爆点与 land-use 迁移无关。`Natural_luapply切换单格点爆点机制分析_20260823.md`
是纯代码取证（当时拿不到 Snellius 数据），把"12 月记录里恰好含年际切换步"
误读成了因果——**该文档的机制结论对本问题不适用，但它对 pack 热容 ε 除法
这一"数值形态"的描述仍然准确**，可作为背景阅读。

## 1. 复现坐标（确定、现成）

| 项 | 值 |
|---|---|
| 格点 | **50.5417°N / −124.3750°W**（BC 海岸山脉） |
| 时间 | **2003-12** 月记录 |
| `OUT_ENERGY_ERROR` | **−1.2060e8 W/m²** |
| `OUT_WATER_ERROR` | **−2.8708e6 mm** |
| `OUT_SWE` | 98.397（11 月 28.454 → 12 月 98.397，快速积雪期） |
| 复现配置 | `/projects/0/prjs2087/vic/simulations/h3/global_h3yr.txt` |
| 已有输出 | `/scratch-shared/sliu/h3/result_h3yr/h3yr.2003-01.nc`（12 条月记录） |

全年 `|EE| > 100` 仅此 1 次；剔除该格点后 12 月 `EE_mean` 从 **55.166 降到 0.0619**。
`OUT_*_ERROR` 是 `put_data` 的残差诊断、不回写状态，所以是**诊断量被污染**，
不是数据损坏——但它会污染月均统计，必须修。

**scratch 有 14 天清理线（约 2026-09-08），需要基线输出请尽早取用或重跑。**

## 2. 缺陷一：`snow_melt.c:475` 的 pack 热容无守护除法

`vic/vic_run/src/snow_melt.c:453-477`：

```c
Ice = PackSwq + SurfaceSwq;

if (Ice > param.SNOW_MAX_SURFACE_SWE) {
    SurfaceCC = CONST_VCPICE_WQ * snow->surf_temp * SurfaceSwq;
    PackCC    = CONST_VCPICE_WQ * snow->pack_temp * PackSwq;
    if (SurfaceSwq > param.SNOW_MAX_SURFACE_SWE) {
        ...
    }
    else if (SurfaceSwq < param.SNOW_MAX_SURFACE_SWE) {
        PackCC    -= PackCC * (param.SNOW_MAX_SURFACE_SWE - SurfaceSwq) / PackSwq;
        SurfaceCC += PackCC * (param.SNOW_MAX_SURFACE_SWE - SurfaceSwq) / PackSwq;
        PackSwq   -= param.SNOW_MAX_SURFACE_SWE - SurfaceSwq;   /* ← PackSwq 被压小 */
        SurfaceSwq += param.SNOW_MAX_SURFACE_SWE - SurfaceSwq;
    }
    snow->pack_temp = PackCC / (CONST_VCPICE_WQ * PackSwq);     /* ← 无守护 */
    snow->surf_temp = SurfaceCC / (CONST_VCPICE_WQ * SurfaceSwq);
}
```

**病态路径**：进入时 `Ice` 仅略大于 `SNOW_MAX_SURFACE_SWE`（默认 0.125 m），
且 `SurfaceSwq < SNOW_MAX_SURFACE_SWE` → 走 `else if` → 执行后
`PackSwq = Ice − SNOW_MAX_SURFACE_SWE`，**Ice 逼近阈值时可任意小**。
随后第 475 行以它做分母。

代数上 `PackCC` 也按同比例缩小、理论可约掉；**但当 `thr − SurfaceSwq` 与
`PackSwq` 接近时，`PackSwq -= …` 发生灾难性抵消**，浮点残差与 `PackCC` 的
缩放不再匹配，比值失界。这与 `SWE` 从 28 mm 快速涨到 98 mm 的积雪期
（新雪反复把表层推过阈值）完全吻合。

**注意本文件对 `PackSwq` 的守护极不一致**：
`snow_melt.c:159` 与 `:415` 有 `if (PackSwq > 0.0)`，
**而 `:475` 一个都没有**。`> 0.0` 本身也不足以防 ε。

同构位置（本次配置 `LAKES FALSE` 走不到，但同样缺守护，建议一并评估）：
`ice_melt.c:172, 509, 566, 568`。

## 3. 缺陷二：`snow_melt.c:468-472` 冷含量转移的取值顺序错误

对比两个兄弟分支：

```c
/* SurfaceSwq > thr 分支（顺序正确）*/
PackCC    += SurfaceCC * f;      /* 用的是原始 SurfaceCC */
SurfaceCC -= SurfaceCC * f;      /* 再减 */

/* SurfaceSwq < thr 分支（顺序错误）*/
PackCC    -= PackCC * g;         /* PackCC 先被改成 PackCC_old*(1−g) */
SurfaceCC += PackCC * g;         /* ← 却用了改后的 PackCC */
```

应当转移 `PackCC_old * g`，实际转移了 `PackCC_old * (1−g) * g`，
**每次经过该分支泄漏 `PackCC_old * g²` 的冷含量**。这是与 ε 除法**独立**的
守恒缺陷，即使不触发爆点也在持续泄漏。

修法：与兄弟分支对称——先算转移量再各自加减，例如引入中间量
`double dCC = PackCC * g;` 然后 `PackCC -= dCC; SurfaceCC += dCC;`。
建议对两个分支都改成这种显式中间量写法，消除顺序敏感性。

## 4. 要求的改动

1. **给 pack 热容加数值下限**，形态照抄已合入的
   `fix-luapply-pack-capacity-guard`（`8fb04973`）：
   `vic/plugins/landuse/src/lu_support.c` 里的 `LU_PACK_MIN_SWQ 1.0e-4`
   （m SWE = 0.1 mm）+ 限流告警（`LU_PACK_GUARD_LOG_LIMIT 20`，打印
   `global_idx`/经纬度）。核心侧建议同值同形态，命名如 `SNOW_PACK_MIN_SWQ`。
   低于阈值时按 0 处理，并把 pack 能量并入 surface（**双向，正负都并**，
   同样照抄该分支对 `distribute_energy_balance_terms` 的改法）。
   补上 `:475` 缺失的守护，并统一 `:159`、`:415`、`:475` 三处的判据。
2. **修正 §3 的顺序错误**，两个分支都改用显式中间量。
3. 守护触发处打印 cell id，便于验收枚举。

## 5. 验收

1. **目标格点异常消失**：以 `global_h3yr.txt` 同配置重跑，
   50.5417°N/−124.3750°W 的 2003-12 记录不再出现 `|EE| ~ 1e8`，
   且守护/顺序修正确实在该格点触发（打印可见）。
   **这一条这次是有效判据**——与 `lu_apply` 那次不同，本处确实在调用路径上。
2. **全域 diff 局限性**：与未打补丁的 `f2f2dbde`（或
   `fix-luapply-pack-capacity-guard`）输出逐变量比对，
   差异格点集合 ⊆ 守护触发格点 ∪ 经过 §3 那个分支的格点。
   §3 的修正会改变所有经过该分支的格点（不止病态格点），
   **所以 diff 面会比 lu_apply 那次大**，这是预期的，请如实报告规模。
3. 全年 `|EE| > 100` 的出现次数应从 **1 降到 0**；
   12 月 `EE_mean` 应从 **55.166** 降到 **0.062 量级**。
4. 全域水量/能量闭合统计不劣化（逐月 mean/p99 与基线对比）。

## 6. 不要做的事

- 不要改 `SNOW_MAX_SURFACE_SWE` 本身（物理参数，不是数值守护）。
- 不要把 landuse 插件的改动回退——那个分支解决的是另一处真实缺陷。
- 不要顺手重构 `snow_melt.c` 的其它部分；本次改动要能用判据 2 论证影响面。
