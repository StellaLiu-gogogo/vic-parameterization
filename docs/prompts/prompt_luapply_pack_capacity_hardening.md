# 任务：加固 `lu_apply` 的雪 pack 热容近零除法（新建分支，勿动现有分支）

> 提出方：H 线运行验证侧，2026-08-25
> 依据：`vic_global/vic_parameter/docs/Natural_luapply切换单格点爆点机制分析_20260823.md` §5.3
> 前置调查：同文档 §1–§3（时序、机制、"纯记账"判定已完成，无需重做）
> 优先级：**非阻塞**。自然线已判定可容忍；H 线在 H5（2003–2007，四次年际切换）
> 前落地为宜。请勿为此中断其它工作。

## 0. 分支要求（负责人明确指示）

**必须新建分支，不要在 `fix-surf-eb-errorprint-canoplayerbnd` 上改。**

当前镜像状态：`wur-wsg/VIC`，分支 `fix-surf-eb-errorprint-canoplayerbnd`，
HEAD `b8958af4`（内含 `1b0597b9` CanopLayerBnd 保护与 `f2f2dbde` routing 相对容差）。
建议从 `f2f2dbde` 或当前 HEAD 切出，分支名类似
`fix-luapply-pack-capacity-guard`。构建产物按既有约定部署为新 SHA 目录
（`/projects/0/prjs2087/vic/code/VIC-<sha>`，带 fingerprint.txt）。
ADR-0003：不就地改已部署 SHA。

## 0b. 【2026-08-25 重要更正】归因已被新证据推翻，请先读这一节

原任务书（本文档 §1、§5）依据 `Natural_luapply…机制分析_20260823.md`，把
50.5417°N/−124.3750°W 在 2003-12 记录的 `EE = −1.206e8` / `WE = −2.871e6`
归因于 **2004-01-01 年际 Cv 切换时 `lu_apply` 的迁移**。

**H 线的 Gate H3 全年运行（job 26012528，2003 整年）推翻了这一归因**：

1. `Nrecs = 365`——该运行严格 2003-01-01…12-31，**没有 2004-01-01 时步**，
   `plugin_start_forcing` 的年份变更条件从未满足，年际切换根本没发生；
2. 各 rank 日志中 `lu_apply` 的能量守恒诊断触发次数 **= 0**；
3. 灌溉开/关两臂**逐位相同**；
4. 该值在 **14 类（E5c）与 16 类（H3）两种 bundle** 下**完全一致**
   （5 位有效数字）。若由 Cv 迁移驱动，两种底座 Cv 结构不同，量值不应一致。

**结论：该爆点是核心雪模块在该格点特定气象下的事件，`lu_apply` 不是入口。
本补丁不会修好它。**

**那么本任务还要不要做？** 要，但请重新定位它的价值与验收：

- §2.1（pack 热容下限）与 §2.2（零热容分支改双向、修掉冷含量被静默丢弃的
  能量泄漏）**本身仍是正确的加固**，尤其 §2.2 是一个确凿的单向丢弃缺陷，
  与归因无关。
- **但 §3 的验收判据 1"目标格点复现消失"已经失效**——该格点的异常不由此路径
  产生，补丁后它**仍会出现**。请勿以此判定补丁失败。
- **替换后的验收判据**：以"守护是否按预期激活 + 全域 diff 是否严格局限于
  守护触发格点 + 能量守恒检查不新增告警"为准（原 §3 的第 2、3、4 条），
  并额外报告：打补丁前后该病态格点的 EE/WE **应当基本不变**——若它变了，
  说明改动的影响面超出了预期，需要回报。
- 若有余力，可顺带定位核心雪模块中同类的近零热容除法（`vic_run` 侧，
  非 landuse 插件），但**不要**把它并入本次改动——那会破坏"diff 局限于
  守护触发格点"这条唯一能证明影响面可控的判据。

## 1. 问题

年际 dynamic Cv 切换时 `lu_apply` 迁移瓦片状态。所有广延量的迁移都是有界凸组合
（已逐项排除，见依据文档 §2.1）。**唯一**能产生无界数值的是雪 pack 层的热容除法。

`vic/plugins/landuse/src/lu_support.c`（`get_heat_capacities`，约 60–75 行）：

```c
snow_ice = snow[iVeg][iBand].swq - snow[iVeg][iBand].surf_water -
           snow[iVeg][iBand].pack_water;
if (snow_ice > param.SNOW_MAX_SURFACE_SWE) {
    snow_surf_swq = param.SNOW_MAX_SURFACE_SWE;
}
else {
    snow_surf_swq = snow_ice;
}
snow_pack_swq = snow_ice - snow_surf_swq;          /* 可任意接近 0 */

if (Cv[iVeg] > 0) {
    snow_surf_capacity[iVeg] = CONST_VCPICE_WQ * snow_surf_swq;
    snow_pack_capacity[iVeg] = CONST_VCPICE_WQ * snow_pack_swq;   /* ← ε */
```

`vic/plugins/landuse/src/lu_apply.c`（约 710–729 行）：

```c
if (snow_pack_capacity[iVeg] > 0) {
    snow[iVeg][iBand].pack_temp = new_pack_tempEnergy[iVeg] /
                                  snow_pack_capacity[iVeg];      /* ← ε 除法 */
}
else {
    if (new_pack_tempEnergy[iVeg] > 0) {          /* ← 单向：只搬正能量 */
        new_surf_tempEnergy[iVeg] += new_pack_tempEnergy[iVeg];
    }
    /* 负能量（冷含量）被静默丢弃 —— 这是第二个缺陷 */
}

if (snow_surf_capacity[iVeg] > 0) {
    snow[iVeg][iBand].surf_temp = new_surf_tempEnergy[iVeg] /
                                  snow_surf_capacity[iVeg];
}
else {
    if (new_surf_tempEnergy[iVeg] > 0) {          /* ← 同样单向 */
        new_TEnergy[iVeg][0] += new_surf_tempEnergy[iVeg];
    }
}
```

当迁移把 `SNOW_MAX_SURFACE_SWE`（0.125 m SWE）阈值两侧的瓦片混合、混合后
`snow_ice` 恰落在 `0.125 + ε`（ε 可小到 1e-9 m）时，捐出方整段 pack 冷含量被记到
近零质量的 pack 层上 → `pack_temp` 达 −1e7…−1e9 °C 量级。

实测：E5c（自然线，5 年 4 次切换 × 219 万格点 ≈ 876 万次抽签）命中 **1 次**，
50.5417°N/−124.3750°W，`OUT_ENERGY_ERROR = −1.206e8 W/m²`、
`OUT_WATER_ERROR = −2.871e6 mm`，次月自愈，后续三次切换零复发。

**这是纯记账异常**：`OUT_*_ERROR` 是 `put_data` 的残差诊断，不回写状态；
状态量迁移逐项有界，格元总储量守恒。所以**不是数据损坏，是诊断量被污染**。

## 2. 要求的改动（依据文档 §5.3）

### 2.1 `get_heat_capacities`：给 pack 热容加下限

`snow_pack_swq` 小于 `PACK_MIN_SWQ` 时按 0 处理（建议 `1e-4` m = 0.1 mm SWE）。
这样这些瓦片走进 `lu_apply` 的 `else` 分支，而不是做 ε 除法。

常量放置：优先跟随既有参数惯例（若放进 `param` 结构并允许配置覆盖，
参照 `SNOW_MAX_SURFACE_SWE` 在 `get_parameters.c:324` 的写法；
若判断不值得暴露为用户选项，用带注释的编译期常量亦可，请说明选择理由）。

### 2.2 `lu_apply` 的零热容分支：改为双向转移

pack 能量无论正负都并入 surf；surf 能量无论正负都并入土壤节点 0。
即去掉两处 `if (... > 0)` 的符号限制。这顺带修掉冷含量被静默丢弃的能量泄漏
（依据文档 §2.2 提到的同一处）。

注意 `lu_apply.c` 末尾已有能量守恒检查
（`before_energy` vs `after_energy`，容差 `MINCOVERAGECHANGE`）——
改成双向后该检查应当更容易通过，请确认没有反向触发新告警。

### 2.3 触发处打印 cell id

守护被激活时打印格点标识（`local_domain.locations[iCell].global_idx` 与经纬度），
以便验收时枚举受影响格点。可复用 `wu_remote.c` 的告警限流写法
（前 N 条打印、之后计数抑制），避免病态输入下刷屏。

## 3. 验收（照 `prompt_rout_balance_tolerance_fix.md` 的模式）

在 Snellius 上以 **E5c 同配置**重跑并比对：

1. **目标格点复现消失**：50.5417°N/−124.3750°W 在 2003→2004 切换处不再出现
   异常 EE/WE，且守护分支确实在该格点触发（打印可见）。
2. **全域 diff 仅限守护触发格点**：与未打补丁的 `f2f2dbde` 输出逐变量比对，
   差异格点集合 ⊆ 守护触发格点集合。这是本补丁"影响面可论证"的核心证据。
3. **触发格点数量级** ~1e1–1e3。若显著超出，说明阈值选大了，请回报再议。
4. 能量守恒检查（§2.2 末）未新增告警。

E5c 配置在 `/projects/0/prjs2087/vic/simulations/e5/global_e5c.txt`。
scratch 上的原始输出有 14 天清理线（约 2026-09-06），**若已被清理，
比对基线需要用未打补丁的 SHA 重跑一次**，请把这一步计入工作量。

## 4. 不要做的事

- 不要改 `f2f2dbde` 已部署的二进制或其源码树。
- 不要顺手改动 `distribute_water/carbon_balance_terms` 等其它迁移函数——
  它们已被逐项论证有界（依据文档 §2.1），改动会扩大 diff 面并破坏验收判据 2。
- 不要为此调整 `SNOW_MAX_SURFACE_SWE` 本身（它是物理参数，不是数值守护）。

## 5. 背景：为什么 H 线更需要它

作物 Cv 的年际跳变幅度远大于自然演替（轮作、灌溉面积变化 vs 森林缓慢演替），
每次切换迁移的状态量更大，落进病态窄带的机会更多。**命中率会上升，
但上升多少没有量化过**。H 线的计划是：H5（2003–2007）把切换步作为标准监测项，
拿到实测命中率；补丁若已就绪则直接用打过补丁的 SHA 跑，省一轮返工。
