# Snellius scratch → project 空间促升计划（2026-09-18）

`/scratch-shared/sliu` 14 天自动清除。2026-09-16 已整体 touch 一次，窗口推到 **09-30**。
这是权宜之计：**要么每两周再 touch，要么把该留的促升进 project 空间**。本文档回答后者。

## 1. 空间约束（必须先确认）

| | 用量 |
| --- | --- |
| `/projects/0/prjs2087/vic` 现用 | **≈ 1.9 TB**（data 753 G、coupled 581 G、archive 542 G、simulations 18 G、bundles 14 G） |
| 配额 | run log 09-06 记「3 TB」；`myquota` 查不到 project 配额，**请负责人确认实际数字** |
| 正在增长 | POC 后十年 +≈400 GB、FOC 十年 +≈400 GB（每月 2.4–3 GB 状态 + 870 MB MODFLOW workspace） |

若配额确为 3 TB：**扣掉两条耦合链的增长后，促升余量只有约 300 GB**。所以促升必须分优先级，
并配合 §4 的回收。

## 2. scratch 现状（1.3 TB，mtime 已统一为 09-16）

| 目录 | 体量 | 内容 | archive 里已有的 |
| --- | --- | --- | --- |
| `prod` | 147 G | 自然线 GWM=TRUE 41 年：4 段月文件 62.6 G + 日文件 76.5 G + 诊断 | 末态 ×5、diag、config、图、`mf_ss_inputs`（`prod_natpcv_41yr_gwm_v1` 204 G） |
| `prodf` | 231 G | 自然线 GWM=FALSE 41 年：月 65 G + 日 116 G + f2 作废半截 43 G | 末态、diag、config、图（`prod_natpcv_41yr_nogwm_v1` 247 G） |
| `hprod` | 242 G | H 线 41 年两臂：8 个 result_hp* 各 24–32 G | 末态、accept、图（`hprod_41yr_v1` 31 G） |
| `hprod_gwm_v2` | 124 G | H 线 GWM 臂补 recharge 重跑 | `hprod_41yr_v1/gwm_v2_recharge`（部分） |
| `abdiag` + `abdiag_e083` | 166 G | 爆点格点取证用的末态与短段 | 无 |
| `spinup` | 105 G | 双轨 spin-up v2 全部循环末态与结果 | 末态 ×6（`spinup_dualtrack_10yr_v2` 20 G） |
| `hspin` | 88 G | H 线 spin-up 三循环 | 无 |
| `h5` | 34 G | H5 五年全配置验收 | 无 |
| `h1/h1r/h2/h2r/h3/h3r/h4/h4r` | ≈115 G | H 线各门控实验 | 无 |
| `e2/e3/e4a/e5/e6` | ≈52 G | 早期实验 | e2 16 G、e3 末态 2.2 G 已归档 |
| `anunna_rerun` | 6 M | 脚本与元数据 | 无 |

**archive 里只有末态和诊断，41 年生产线的月/日结果本身不在。** 这是最大的缺口。

## 3. 促升优先级

| 级 | 项 | 体量 | 理由 |
| --- | --- | --- | --- |
| **P0** | `prod` 月文件（p1–p4） | 63 G | 自然线正式产品；稳态输入的源；耦合对比的基准。**不可再生成本 ≈ 26k SBU** |
| **P0** | `prodf` 月文件（f1–f4） | 65 G | F 线正式产品，同上 |
| **P1** | `prodf` 日文件（f1–f4） | 116 G | F 臂 bankfull 尚未算过，日文件是唯一来源 |
| **P1** | `hprod` 8 个 result_hp* | ≈230 G | H 线正式产品；archive 只有末态。**需负责人确认是否两臂都留** |
| **P2** | `prod` 日文件（p1–p4） | 77 G | 只用于 bankfull，已算过并归档（`mf_ss_inputs`）；除非要重算 |
| **P2** | `hprod_gwm_v2` 结果 | ≈110 G | 视 H 线 recharge 反算方案而定 |
| **P3** | `spinup`、`hspin`、`abdiag*`、`h1–h5`、`e*` | ≈560 G | 末态已归档的不必再留；其余属诊断/实验，**建议 touch 维持到相关文档定稿后放弃** |

P0 合计 **128 GB，现在就放得下**。P0+P1 ≈ 474 GB，**要先做 §4 回收**。

## 4. 回收 project 空间（腾给促升）

耦合树里最大的两项过了当月就无人再读：

| 项 | 每 10 年 | 处置 |
| --- | --- | --- |
| MODFLOW workspace（每月 cbb 753 M + hds 116 M） | ≈104 G | 段完成并验收后删，只留末月 |
| 月状态文件（每月 2.4–3 G） | ≈330 G | 只留每年 1 月 1 日的（重启点），其余删 → 十年从 330 G 降到 33 G |

POC 前十年即可回收 **≈ 400 GB**，足够放下 P0+P1。`Simulation_rst*`、`Simulation_focrst*`
（各 15 G，共 90 G）是重启验证证据，验收文档定稿后可删。

## 5. 建议的执行顺序

1. **今天**：促升 P0（128 G）到 `archive/prod_natpcv_41yr_gwm_v1/results/` 与
   `.../nogwm_v1/results/`，走 `staging` 分区，`rsync -a --partial` + 到达后 `md5sum -c`，
   更新各自 `MD5SUMS` 与 README。
2. **POC 前十年验收已完成** → 回收其 workspace 与非年初状态（≈400 G）。
3. 回收后促升 P1 的 `prodf` 日文件（116 G）。
4. `hprod` 是否促升、留哪一臂：**等负责人决定**。
5. P3 维持 touch；每份相关验收文档定稿时，由该线负责的 agent 决定放弃。

## 6. 需要负责人拍板

- project 配额到底是多少（决定 P1 能不能一起上）。
- `hprod` 两臂 230 GB 要不要留全量结果。
- 耦合树的状态文件是否同意只留年初（影响后续从任意月重启的能力——但段边界都在年初，不受影响）。

**本文档只是计划，尚未执行任何 rsync 或删除。**
