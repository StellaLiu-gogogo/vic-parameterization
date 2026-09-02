# Natural 双轨 spin-up 结果：GWM 开/关的平衡态差异与收敛判定

> **🛑 2026-08-29 全文作废（负责人指示）：** H 线 smoke 发现**重启后雪区
> 状态不一致**，修复在 `fix-restart-luapply-snow-state` 分支
> （`e083c9f3`，含 `0ff3e996` 的三个 lu_apply/snow 数值守卫 + 3 个
> restart 修复：跳过年中重启的 lu_apply、state 增雪深/雪-植被结转/
> 无雪面能量平衡初值变量）。spin-up 每轮、生产每段都是重启，**本文全部
> 结果（含 G 轨、2026-08-29 完成的 F 轨 NIJSSEN2001 重跑、生产 p1/p2）
> 一并作废**；旧 state 与新 state schema 不兼容。scratch 产物已清，
> `archive/spinup_dualtrack_10yr_v1/` 留作取证。全线已在 `VIC-e083c9f3`
> 下重跑并于 2026-09-01 验收通过——**现行结果见
> `Natural_双轨spinup结果_v2_20260901.md`**，归档
> `archive/spinup_dualtrack_10yr_v2/`。以下内容仅作历史记录与方法
> 参考。F 轨 v2 收敛数字（衰减比 0.30–0.44；baseflow 修复后 F↔G 跨轨
> L1/L2 差仅 0.07/0.72 mm，残余结构差集中于 L3 41 mm）见
> `vic_infra/runs/2026-08.md` `20260829-snel-ftrackv2-done` 行。

> **⚠️ 2026-08-26 验收更新（负责人判定）：F 轨（GWM=FALSE）验收失败。**
> 通量验收图发现 F 轨 `OUT_BASEFLOW` 全球面积加权均值仅 0.207 mm/yr
> （正常应为 ~10² mm/yr 量级）。
>
> **根因（2026-08-26 当日更正，负责人指出后核实）：配置侧的 BASEFLOW
> 选项错误，bundle 参数本身没有问题。** bundle v3 的 `Ds/Dsmax/Ws/c`
> 四个字段按设计存的是 **Nijssen et al. (2001) 的 d1–d4**（Nauta MPR 线
> 产出；`FAO_WISE与SoilGrids2_Cosby代表区比较阶段报告.md` 白纸黑字：
> "`Ds/Dsmax/Ws/c` 均为历史 NIJSSEN2001 兼容字段"；d3 单位 mm、范围
> ≤99.6 与 L3 的 100 mm 储水量构造自洽；units 属性 ",mm"、"mm-2 day-1"
> 均为 Nijssen 形式的痕迹）。VIC 在 `BASEFLOW NIJSSEN2001` 下由
> `vic_init.c:846-860` 把 d1–d4 转换为 ARNO 参数（换算后 Dsmax≈74 mm/day、
> Ws≈0.48，完全健康）；老生产线（marin052
> `historic_ssp126_humanimpacted/03Config/vic_config.txt`）正是这么用的。
> **但本项目从 E1 起所有配置写的都是 `BASEFLOW ARNO`**（有的注明
> "# default"），把 d1–d4 直读为 ARNO 参数：线性项 `Dsmax·Ds/Ws`
> 被 d3=48 mm（误当分数）压低 ~100 倍、非线性项（rel_moist>48）永不
> 触发——理论反算 0.21 mm/yr 与实测 0.207 精确吻合，归因闭合。
> 最初怀疑的"bundle `Ws` 百分数单位 bug"不成立，撤回。
>
> 后果：F 轨土柱偏湿、深层排水改道为 saturation-excess 径流
> （R_F 300.4 ≈ R_G 159.1 + recharge_G 161.0 mm/yr）。**`cycle3_state`
> 是错误配置下的平衡态，禁用**；§1 的 F 轨收敛为"收敛到错误吸引子"，
> §2 的跨轨差异量化因 F 侧有偏而降级为参考。**G 轨不受影响**（GWM=TRUE
> 走 `runoff_GWM()`，不用这四个参数——`runoff.c` 中 `runoff_GWM` 的
> `Dsmax` 局部变量赋值后从未使用，是死代码；文档也已注明 GWM=TRUE 时
> 这些字段不参与运行时计算），`cycle3g_state` 与 41 年 GWM=TRUE 生产
> 计划维持有效。
>
> 影响面：**从 E1 起所有 GWM=FALSE 的 run（E1–E5 全系）以及 H 线
> 各 gate 的 baseflow/runoff 分量拆分全部失真**（能量/水量闭合验收
> 不受影响，账是平的）；涉及范围核查见
> `vic_infra/runs/2026-08.md` 2026-08-26 叙述节。
> 修复走配置侧：`BASEFLOW NIJSSEN2001`（一行），改后**重跑 F 轨**方可
> 给 GWM=FALSE 产品供 state；任务书
> `prompts/prompt_baseflow_option_fix_ftrack_rerun.md`。
> 验收图与统计：Snellius `/scratch-shared/sliu/spinup/accept_plots/`
> （fig1–fig5 + accept_summary.md，脚本 `spinup_accept_plots.py`）。

> 日期：2026-08-26
> 站点：Snellius；源码 `wur-wsg/VIC` `f2f2dbde`（clean）
> 配置：生产基线（veghist 月 forcing + routing FILE/groups256 + bundle v3 +
> `TFALLBACK TRUE` + `STATE_COMPRESS 2`），1979–1988 循环 3 轮，冷启动。
> 双轨：**F 轨 `GWM FALSE`**（ARNO baseflow 下边界）vs **G 轨 `GWM TRUE`**
> （recharge 下边界、baseflow=0；GWM smoke 已先行验证 recharge 全域非零）。
> 全部 6 个 cycle **0 ERROR**；末态与 6 份评估 json 归档于
> `archive/spinup_dualtrack_10yr_v1/`（md5）。
> 背景与决策：`Natural_生产准备计划_20260822.md`（负责人决定 C，2026-08-23）。

## 1. 已确定：两轨各自都在 3 轮内收敛

面积加权 |Δ|（末态逐轮差，Cv×AreaFract 聚合到格元；SWE 用 p99 判据）：

| 场 | F 轨 Δ₁₂→Δ₂₃（比） | G 轨 Δ₁₂→Δ₂₃（比） |
|---|---|---|
| 土壤水 L1 (mm) | 0.037→0.013 (0.36) | 0.008→0.003 (0.35) |
| 土壤水 L2 (mm) | 3.14→1.58 (0.50) | 1.44→0.64 (0.44) |
| **土壤水 L3 (mm)** | 1.67→0.90 (**0.54**) | 0.56→0.29 (**0.51**) |
| 节点温 N1–N3 (°C) | 比 0.32–0.46 | 比 0.35–0.44 |

- 按比值几何外推，F 轨 L2/L3 距平衡 ≲1.6/1.0 mm（柱基准 537/84 mm 的
  0.3%/1.2%）；G 轨更小。**判定：3 轮足够，两轨均无需加轮。**
- **10 年/轮显著优于 E3 的 5 年/轮**：E3 的 L3 衰减比恶化到 0.75，
  本次两轨 L3 均 ~0.5 且未恶化——更长的循环段吸收了年际气候差异的重注入。
- SWE 的 mean 比值恒 1.00 是 E3 已记录的假象（p99 正常下降），不作判据。
- G 轨收敛快于 F 轨（各层 Δ 约为 F 的一半）：变干土柱记忆更短。

## 2. 已确定：GWM 开/关的平衡态差异是结构性的，且巨大

跨轨对比（同轮末态，c1↔c1g 与 c3↔c3g）：

| 场 | 1 轮后差 | **3 轮后差** | 相对量 | 对照轨内 Δ₂₃ |
|---|---|---|---|---|
| 土壤水 L2 | 58.5 | **61.3 mm** | 14.1% | 1.6 / 0.6 |
| 土壤水 L3 | 22.1 | **23.9 mm** | **28.0%** | 0.90 / 0.29 |
| 土壤水 L1 | 4.9 | 5.0 mm | 6.6% | 0.013 / 0.003 |
| 节点温 | ~0.14 | ~0.14 °C | ~4% | ~0.001 |

- **差异不随轮次衰减，反而微增**（58.5→61.3）：两轨收敛到**不同吸引子**，
  不是瞬态——差异量级是轨内残余漂移的 **40–80 倍**。
- 空间上系统性：7 大流域全柱土壤水**全部为负**（G 轨更干），
  −55（Mississippi）至 −151 mm（西伯利亚流域）；机制即设计预期：
  recharge 流出、无 baseflow/毛细回补。

## 3. 结论与生产含义

1. **spin-up 必须与生产的 GWM 设置一致**——错配的代价（~60/24 mm）是
   spin-up 自身精度的几十倍，等于白做。双轨（负责人决定 C）被数据完全证立。
2. **GWM=TRUE 生产（41 年 NAT-PCV，供 MF6 SS 输入）从 `cycle3g_state` 起跑**。
   ~~GWM=FALSE 的任何产品用 `cycle3_state`~~ —— **已作废（2026-08-26
   验收失败，见文首）**：`cycle3_state` 是 `BASEFLOW ARNO` 误读
   Nijssen d1–d4 参数下的错误平衡态，GWM=FALSE 产品须待配置改为
   `BASEFLOW NIJSSEN2001` 并重跑 F 轨。两个末态均已归档（F 轨末态仅留作
   取证对照）。
3. G 轨末态同时是 E7 全耦合 spin-up 的 VIC 侧起点（耦合还差毛细回补与
   baseflow 回灌两个效应，见生产准备计划 E7 段）。

## 4. 运行记录

6 cycle + 2 smoke + 6 评估，共 ~20,000 SBU；逐行见 `vic_infra/runs/2026-08.md`。
复现：`simulations/spinup/global_cycle{1..3}{,g}.txt`、`run_spinup.slurm`、
`scripts/spinup_converge.py`、`scripts/spinup_compare_tracks.py`。
