# 任务：修 `lu_apply` 的 `MINCOVERAGECHANGE` 死区不对称（H 线阻断）

> 提出：2026-08-26
> 来源：Gate H4 重跑 job `26043908` / `26043909` 双臂中止
> 背景文档：`vic_parameter/docs/HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md`
> 优先级：**阻断级**——H5、H 线 spin-up、H 生产在此修好前都跑不了

## 0. 现象

两臂（DAMS TRUE / FALSE）各 22/32 个 rank 在 2003→2004 年际 Cv 切换的
第一步同时报：

```
[ERROR] ../../plugins/landuse/src/lu_apply.c:779: errno: None: Energy balance error
```

`log_err` 中止全局，exit 137，约 1,296 SBU 报废。2003 的输出与
2004-01-01 的 state 都已成功落盘，崩点在其后第一个 `lu_apply()`。

## 0b. 这不是已知的那两个爆点

- 与 `prompt_luapply_pack_capacity_hardening.md`（`8fb04973`）**不是同一个东西**。
  那个改的是 `snow_pack_capacity == 0` 分支的能量转移方向，发生在
  `after_energy` 计算之后，改不动本次的失衡来源。
- 与 `prompt_snowmelt_pack_capacity_and_cc_order.md`（`48f4fa69`）无关。
- 与 H3 §6.3 那个 BC 海岸山单格点（50.5417°N / −124.3750°W）也不是一回事：
  那个是纯记账污染、不中止运行，且已证明与 lu_apply 无关。

**注意**：`8fb04973` 与 `48f4fa69` 至今**从未在 Snellius 构建部署**，
运行用的一直是 `f2f2dbde`。本任务的新 SHA 应当把三件事一起带上。

## 1. 机制（已定位到行）

`vic/plugins/landuse/src/lu_apply.c`，`landuse.h:31` 定义
`MINCOVERAGECHANGE = 0.00001`：

```c
// 算可接收面积：只认越过死区的"扩大"瓦片
for (i = 0; i < nVegs; i++) {                       // :110-114
    if (Cv_change[iVegs[i]] > MINCOVERAGECHANGE) {
        Cv_avail += Cv_change[iVegs[i]];
    }
}

// 收：只认越过死区的"缩小"瓦片
for (i = 0; i < nVegs; i++) {                       // :129-150
    if (Cv_change[iVegs[i]] < -MINCOVERAGECHANGE) {
        Wdew += ...; swq += ...; moist[iLayer] += ...;   // 收进池子
    }
}

// 放：又要求越过死区
for (i = 0; i < nVegs; i++) {                       // :152+
    if (Cv_change[iVegs[i]] > MINCOVERAGECHANGE) {
        add_frac = (Cv_change[iVegs[i]] / Cv_avail) / Cv_new[iVegs[i]];
        ...
    }
}
```

**两个条件可以不同时成立**。当格点里有一片瓦片缩小 > 1e-5、而所有扩大的瓦片
都 < 1e-5 时：`Cv_avail = 0`、"放"的循环零次执行、"收"照收不误 →
池子里的水/雪/土壤水/能量凭空消失 → `distribute_energy_balance_terms`
的守恒检查（:773-779）逮到并中止。

同样的结构也出现在 `distribute_energy_balance_terms` 与
`distribute_irrigation_balance_terms` 里，**一并检查**。

## 2. 实测证据（22 份失败转储）

所有非零 `Cv_change` 共 83 个：min **−1.834e-5**、median +1.613e-6、
max **+9.974e-6**；`|Cv_change| > 1e-5` 的恰好 **22 个，每份转储一个，全是负值**。
即：**没有任何一个扩大的瓦片越过阈值**。

样本格点（rank 0，nv_active = 8）：iVeg0 Cv 0.99→0.99（+5.24e-10）、
iVeg1/iVeg3 各 0.00498404→0.00499202（+7.98e-6），每片的 `TEnergy` 前后完全相同，
而汇总仍挂着 `TEnergy 0/1/2 = 379.28/367.98/7773.36 J m⁻²` 无处安放。

## 3. 为什么以前没炸

`plugin_forcing_utils.c:173-185` 让 `current == 0` **无条件** `forcerun = true`，
所以每次运行第一步都会 `lu_apply()`。H2/H3/H4 都是 2003-01-01 冷启动，
第一步是"bundle 静态 Cv → 2003 动态 Cv"的**大幅度**切换，扩大侧轻松过阈值。
2003→2004 的作物 Cv 变化以 1e-6 量级为主，才把"只收不放"的窗口打开。

## 4. 要求

**候选 1（倾向）**：`Cv_avail` 改为**所有正 `Cv_change` 之和**，
"放"的循环相应改为 `Cv_change > 0`，与"收"侧的死区配对；
死区只保留在"收"侧（避免对无意义的微小缩小做搬运）。

**候选 2**：先算 `Cv_avail`，为 0 时**整体跳过收放**（两边都不动）。
若取此路，必须论证那片缩小瓦片的面积变化不带走状态量时守恒仍成立
（`Cv_new` 变了而状态量没变，等于隐式改变了格点总量）。

无论哪条：

1. 三处 `distribute_*_balance_terms` 的判据必须自洽，不能只改一处。
2. 保持 ADR-0003：不就地改已部署的 SHA，走新分支 + 新构建。
3. 新 SHA 一并带上 `8fb04973`、`48f4fa69`（至今未部署）。

## 5. 验收

| 判据 | 要求 |
|---|---|
| **H 线跨年际切换** | 用 `simulations/h4r/global_h4e.txt`（2003–2004）跑通，**0 `[ERROR]`** |
| **自然线 bitwise 回归** | 大幅度切换下结果不应改变：E5c 或 E6 的既有输出逐位一致（做法照 `20260823-snel-e6-f2f2-verify` 那次） |
| 守恒 | 切换步的 `OUT_ENERGY_ERROR` / `OUT_WATER_ERROR` 不劣于切换前后月份 |
| 诊断 | 死区导致"只收不放"的格点数逐年记一条 log（限流），供后续监测 |

## 6. 交付

- 新 SHA + Snellius 构建（沿 `scripts/build_vic.sh`，记 binary sha256）
- `vic_infra/runs/2026-08.md` 增 build 行
- 修复说明写进 `vic_parameter/docs/`（中文，带日期后缀）
