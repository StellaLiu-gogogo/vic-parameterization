# Natural 双轨 spin-up v2 结果（VIC-e083c9f3）：收敛判定与跨轨差异

> 日期：2026-09-01
> 站点：Snellius；源码 `wur-wsg/VIC` `e083c9f3`（分支
> `fix-restart-luapply-snow-state`，clean；= `f2f2dbde` + lu_apply/snow
> 三数值守卫 + 3 个 restart 修复：年中重启跳过 lu_apply、雪深入 state、
> 无雪面能量平衡初值入 state——**state schema 变更**，与旧 state 不兼容）
> 配置：生产基线（veghist 月 forcing + routing FILE/groups256 + bundle v3 +
> `TFALLBACK TRUE` + `STATE_COMPRESS 2` + **两轨均 `BASEFLOW NIJSSEN2001`**
> ——bundle 的 `Ds/Dsmax/Ws/c` 是 Nijssen d1–d4，见 v1 doc 的 2026-08-26
> 根因记录；GWM=TRUE 下该选项惰性），1979–1988 循环 3 轮，冷启动。
> 双轨：**F 轨 `GWM FALSE`** vs **G 轨 `GWM TRUE`**。
> 资源：每 cycle **96 核半 fat_genoa 节点**（负责人方案，两轨拼节点并行；
> 实测墙钟 18.3–19.5 h/cycle，与旧 192 核持平 → 同工作量 SBU 减半）。
> 作业：F c1–c3 = 26211220–22，G c1g–c3g = 26211223–25，评估 26211247–51。
> 全部 6 cycle + 5 评估 **0 ERROR**。
> 本文取代 `Natural_双轨spinup结果_20260826.md`（已整体作废，仅存档）。

## 1. 收敛判定：两轨均 3 轮收敛，通过

面积加权 |Δ|（末态逐轮差）与衰减比 Δ₂₃/Δ₁₂：

| 场 | F 轨 Δ₁₂→Δ₂₃（比） | G 轨 Δ₁₂→Δ₂₃（比） |
|---|---|---|
| 土壤水 L1 (mm) | 0.0060→0.0018 (0.30) | 0.0082→0.0028 (0.35) |
| 土壤水 L2 (mm) | 1.43→0.63 (0.44) | 1.44→0.64 (0.44) |
| 土壤水 L3 (mm) | 0.00066→0.00023 (0.35) | 0.56→0.29 (0.51) |
| 节点温 N1–N3 (°C) | 比 0.35–0.44 | 比 0.35–0.44 |
| snow_pack_temp | 比 0.27 | 比 0.29 |

- 全部优于 0.5 参考线（G 轨 L3 的 0.51 贴线，但末轮 Δ 仅 0.29 mm，
  相对柱基准 <0.3%，无需加轮）。SWE mean 比值 1.00 是 E3 已记录的
  离散跳变假象，判据用 p99（~0，正常）。
- **F 轨（NIJSSEN2001 生效后）L3 平衡态 ~20.6 mm、几乎一轮贴死**
  （Δ₁₂ 就只有 0.0007 mm）：baseflow 通了之后深层排水畅通、记忆极短，
  与 G 轨"变干土柱记忆短"同机制。

## 2. 跨轨差异：集中于 L3 的结构性差，浅层几乎一致

新 c3 ↔ c3g（`compare_tracks_c3.json`）：

| 场 | |Δ| 面积加权 | p99 |
|---|---|---|
| 土壤水 L1 | 0.067 mm | 0.50 |
| 土壤水 L2 | 0.72 mm | 6.8 |
| **土壤水 L3** | **41.1 mm** | 54.2 |
| 节点温 | 0.002–0.004 °C | ≤0.05 |

- v1 时代"L2 差 61 mm/14%"的巨大跨轨差**大部分是 BASEFLOW 误配本身**；
  修正后两轨浅层与热状态几乎重合，结构性差异只剩下边界条件的直接后果：
  Nijssen baseflow（F）与 recharge 流出（G）给出不同的**深层（L3）平衡**。
- 对耦合的含义不变：spin-up 必须匹配生产的 GWM 设置；G 轨末态供
  GWM=TRUE 生产与 E7 耦合起点。

## 3. 与作废 run 的交叉验证（修复零副作用的证据）

v2 的土壤水/节点温收敛数字与作废前的对应 run（F 轨 NIJSSEN2001 重跑、
G 轨 v1）**逐位一致到 3–4 位有效数字**，仅雪相关量有微小变化——
`e083c9f3` 的修复只改雪区重启路径与 state 内容，不扰动土壤演化，
符合设计预期。

## 4. 通量验收（cycle-3 十年均值，面积加权）：通过

| 量 | F 轨 | G 轨 |
|---|---|---|
| P / E | 854.9 / 532.9 | 854.9 / 534.7 mm/yr |
| R（径流） | 163.3 | 159.1 mm/yr |
| **baseflow** | **158.7** | 0（设计如此） mm/yr |
| **recharge** | —（未输出） | **161.0** mm/yr |
| 能量误差 | +0.035 | +0.035 W/m²（过 A 线 mean<0.5） |
| 预算残差 | +0.004% of P | +0.000% of P |
| SM L3 | 21.5 | 61.9 mm（即 §2 的 41 mm 结构差） |

- **F baseflow 158.7 ≈ G recharge 161.0**：同一股深层排水换出口，
  双轨物理自洽的决定性证据（v1 时代 F 只有 0.207 mm/yr）。
- discharge 面积均值 F 100.6 vs G 52.7 m³/s：G 轨 recharge 离开系统、
  不进河道，差值即耦合时 MODFLOW 需要回补的部分。

## 5. 产物与复现

- 末态 + 5 份评估 json 归档 `archive/spinup_dualtrack_10yr_v2/`（md5）。
- 通量验收图：`/scratch-shared/sliu/spinup/accept_plots_v2/`
  （脚本 `spinup_accept_plots.py`，job 26273862）。
- 生产（41 年 NAT-PCV，GWM=TRUE）已由依赖链自动接力：p1=26211252 起，
  INIT_STATE=本次 c3g；p2→injlucv（给 p2 末态注入 STATE_LU_CV）→p3→p4。
- 逐行运行记录：`vic_infra/runs/2026-08.md`（提交）与 `2026-09.md`（完成）。
