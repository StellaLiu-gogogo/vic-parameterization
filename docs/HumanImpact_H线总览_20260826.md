# Human-impact（H）线总览 — 到 2026-08-26 的全部成果与状态

> 本文是 H 线的**索引与现状**。每一项的细节都在各自的文档里，这里只给结论、
> 位置和相互关系。新接手的人从这里开始读。
> 范围：负责人 2026-08-25 收窄——只负责 H 线；自然线 41 年生产、双轨 spin-up、
> MODFLOW steady-state 已交接。

## 1. 一句话现状

> **2026-09-06 收官**：**41 年生产（1979–2019，全插件，两臂）八段全部跑完并验收**——
> GWM=FALSE 臂通过，GWM=TRUE 臂跑通但带 20% 开口水量平衡（知情决定）；
> 全程 ≈26.1k SBU，末态与验收产物已归档。保留两项：爆点 11 个格点月（两种签名）、
> 水库的两个口径。→ [**41 年生产验收**](HumanImpact_生产41年验收_20260906.md)、§7 未决项。
> 以下 §1–§6 是到 H5 为止的历史现状，按时间顺序保留。

H 阶梯 **H0–H4 全部通过**（2026-08-27，Anunna 全线重跑，`BASEFLOW NIJSSEN2001`）。
H4 首轮的死因——**6,294 座全球坝整年一步未动**——已消除：2004 年
**5,695 座全球坝运行**，已建成却闲置的为 **0 座**。
**H5 已完成并通过（GWM=FALSE）**，H 阶梯全线走完。
**回到 Snellius 执行**——H 线当初搬 Anunna 只因队列不周转，这类工作本属 Snellius。
**2026-08-29/30：state 往返不无损的问题已修复并验证**（`e083c9f3`，三个提交），
物理量逐位无损，冷启动不受影响故 H1–H4 无需重跑 → §5.9。参数侧交付了**坝参数 v2** 与**分解 v1.1.0**；
代码侧交付了 **`0ff3e996`**（含三个此前未部署的修复）；
**H 线 spin-up 四段配置已就绪未提交**。
**2026-08-26 晚：四个 gate 全部搬到 Anunna 重跑**（Snellius 队列不周转），
零传输——输入逐项核对与 Snellius 相同。11 个作业中 **7 个已完成并通过**
（H1 两臂、H2 两臂、H3 单月两臂、H3 全年对照臂），H3 全年处理臂与 H4 两臂在跑。
**结果回传已完成并端到端核验**（22 文件 / 51.37 GB / `OK=22`），见 §4.5。
**一条引用纪律**：H3 的满足率用**全年**数（5.22%→5.73%），单月 7 月冷启动的 36.1% 是伪信号，见 §5.8。
**2026-08-26 另发现一个跨越全部已跑 gate 的配置错误**：`BASEFLOW` 写了 `ARNO`
而应为 `NIJSSEN2001`，实测 baseflow 只占产流 0.0785%；9 份配置已改正，
已跑结果的可用性逐条见
[`HumanImpact_BASEFLOW配置错误_20260826.md`](HumanImpact_BASEFLOW配置错误_20260826.md)。
**负责人已定：H1–H4 全部重跑**，11 个作业配置就绪未提交，见
[`HumanImpact_全阶梯重跑计划_20260826.md`](HumanImpact_全阶梯重跑计划_20260826.md)。

## 2. 阶梯状态

| Gate | 内容 | 状态 | 文档 |
|---|---|---|---|
| **H0** | 离线契约 preflight（0 SBU） | ✅ 通过（C 项 fcanopy floor 曾不通过，已修） | [`HumanImpact_H0_preflight结果_20260824.md`](HumanImpact_H0_preflight结果_20260824.md) |
| **H1** | +WATERUSE（含 remote withdrawal），1979-01 | ✅ **重跑通过**（Anunna 42178039/42178250，`NIJSSEN2001`） | [重跑验收](HumanImpact_H1_WATERUSE重跑验收_20260826.md)、[原验收](HumanImpact_H1_WATERUSE验收_20260824.md) |
| **H2** | 切 16 类底座 + 月度管理植被 + 动态 crop Cv，2003-01 | ✅ **重跑通过**（Anunna 42178251/52，`NIJSSEN2001`） | [重跑验收](HumanImpact_H2_16class底座重跑验收_20260826.md)、[原验收](HumanImpact_H2_16class底座验收_20260825.md) |
| **H3** | +IRRIGATION，2003-07 单月 + 2003 全年 | ✅ **单月与全年均重跑通过**（42178253/54、42178255/56） | [单月](HumanImpact_H3_IRRIGATION重跑验收_20260826.md)、[**全年**](HumanImpact_H3_全年重跑验收_20260827.md)、[原验收](HumanImpact_H3_IRRIGATION验收_20260825.md) |
| **H4** | +DAMS，有坝/无坝对照 | ✅ **重跑通过**（Anunna 42178257/58）：2004 年 **5,695 座全球坝运行**，首轮死因消除 | [**重跑验收**](HumanImpact_H4_DAMS重跑验收_20260827.md)、[首轮](HumanImpact_H4_DAMS验收_20260825.md)、[阻断分析](HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md) |
| **H5** | 全配置五年组合，2003–2007 | ✅ **GWM=FALSE 通过**（Snellius 26234493）；GWM=TRUE 跑通但水量平衡不闭合 | [**验收**](HumanImpact_H5_全配置五年验收_20260831.md)、[设计稿](HumanImpact_smoke测试设计_20260823.md) |

设计稿：[`HumanImpact_smoke测试设计_20260823.md`](HumanImpact_smoke测试设计_20260823.md)

## 3. H4 的三次运行，分别是什么

| 轮次 | 作业 | 二进制 | 坝参数 | 结果 |
|---|---|---|---|---|
| 首轮 | 26017073 / 26017074 | `f2f2dbde` | v1 | **不通过**：6,294 座全球坝整年一步未动，只测到 1,640 座本地坝 |
| 重跑① | 26043908 / 26043909 / 26043910 | `f2f2dbde` | **v2** | **中止**：2003→2004 切换首步 `lu_apply.c:779` 双臂各 22/32 rank 报 Energy balance error |
| **重跑②** | **26052299 / 26052300 / 26052302** | **`0ff3e996`** | v2 | **进行中** |

重跑②的三个作业：

| 作业 | 时段 | 起点 | DAMS | 角色 |
|---|---|---|---|---|
| `26052299` h4e | 2003-01-01…2004-12-31 | 冷启动 | TRUE | **B 路**（直接跑两年），并在 2004-01-01 中途写 state |
| `26052300` h4ectl | 同上 | 冷启动 | FALSE | 2004 的有坝/无坝对照 |
| `26052302` h4d | 2004 全年 | h4e 的 2004-01-01 state | TRUE | **A 路**（重启），`afterok:26052299` |

**为什么这么切**：2003 是坝的 spin-up 年（见 §5.1），真正的 gate 是 2004。
h4e 一趟同时产出 B 路输出和 A 路起点，2003 只付一次钱（省约 660 SBU）。
A/B 相比可回答一个从未验证过的问题：**VIC 的 state 往返是否无损**。
分析脚本 `scripts/accept_h4r.py`（2004 验收）、`scripts/compare_h4d_h4e.py`（A/B）。

## 4. 交付物清单

### 4.1 参数与数据

| 产物 | 位置 | 状态 |
|---|---|---|
| 16 类 bundle v3 | `bundles/humanimpact_v1/…16class_soil-v10_root-b_v3.nc` | H2 起在用 |
| **坝参数 T3_extended v2** | `data/dams/T3_extended_v2/`（md5 `aa025267…`） | **QA 15/15，已实证有效** → [文档](HumanImpact_Dam参数v2_双坝格点合并_20260825.md) |
| **分解 v1.1.0（wateruse+dams aware）** | `data/decomposition/v1.1.0_20260825/` | H4 起在用 → [文档](Decomposition_wateruse_dams_v1.1.0_20260825.md) |
| 16 类月度管理植被 forcing | `data/forcing/hi_veghist_monthly/`（1979–2008） | fcanopy floor 1.001e-4 已落地 |
| 动态 crop Cv | `data/forcing/hi_coverage/`（1979–2022） | H2 起在用 |
| irrigation candidate_v2 | `data/irrigation/` | H3 验证通过；`OFFSET_IRRIGATION` 须保持 FALSE |
| water-use forcing / params / receiving network | `data/wateruse/…v1.1.0_20260818` 等 | H1 验证通过 |

### 4.2 代码

| SHA | 内容 | 部署 |
|---|---|---|
| `f2f2dbde` | routing 水量平衡改相对+绝对容差 | H1–H4、重跑① |
| `8fb04973` | lu_apply pack 热容近零除法加固 | **曾长期未部署**，随 `0ff3e996` 落地 |
| `48f4fa69` | snow_melt pack 热容加固 + 冷含量转移顺序 | 同上 |
| **`0ff3e996`** | **`lu_apply` 死区不对称修复** | **重跑②起** → [文档](HumanImpact_luapply死区修复_20260826.md) |

### 4.3 工具与脚本

| 用途 | 位置 |
|---|---|
| 坝参数合并（同格双坝） | `vic_parameter/tools/merge_dual_dam_cells.py` + `qa_dam_params_v2.py` |
| 坝状态补种（DAMS-off state → DAMS-on 可 restore） | `vic_parameter/tools/seed_dam_state.py` |
| H4 验收 / 诊断 | `scripts/accept_h4.py`、`diag_h4.py`、`accept_h4r.py`、`verify_v2_field.py` |
| A/B 对照 | `scripts/compare_h4d_h4e.py` |
| 配置生成 | `scripts/make_h4rerun_configs.py`、`make_hspin_configs.py` |
| spin-up 收敛评估 | `scripts/hspin_converge.py` |

### 4.4 spin-up（就绪未提交）

四段：三轮十年（1979–1988，16 类 static Cv，natural 配置，groups256，192 rank）
+ **一年 DAMS 过渡段**（1989，v1.1.0，需先补种坝状态）。
约 12,000–13,000 SBU、串行约 2.6 天。
→ [`HumanImpact_Hline_spinup设计_20260826.md`](HumanImpact_Hline_spinup设计_20260826.md)

### 4.5 Anunna → Snellius 回传（进行中）

负责人 2026-08-26 决定：**H1–H4 全部在 Anunna 重跑，做好之后传回 Snellius。**

| 项 | 位置（Snellius） |
|---|---|
| 输出与 state | `/scratch-shared/sliu/<gate>/result_<kind>/`、`/scratch-shared/sliu/<gate>/` |
| 配置、日志、验收 JSON、传输 manifest | `/projects/0/prjs2087/vic/simulations/<gate>/anunna/` |
| 二进制指纹、分析脚本、作业脚本 | `/projects/0/prjs2087/vic/simulations/anunna_rerun/` |

工具 `vic_runs/xfer_to_snellius.sh`，**逐文件在两端各算一次 md5** 并写入
`xfer_<kind>_manifest.txt`。校验不是防网络（rsync 自带校验），
而是因为**这条线已经两次分析错了文件**（H1 两臂共用 `RESULT_DIR`、
借自然线 E6 当对照）——双端 md5 是唯一能证明"落地的这一份就是这边验收过的
那一份"的东西，且留下书面记录。

**11 个作业全部完成并通过；回传已完成并端到端核验：22 个文件、51.37 GB、
`OK=22 MISMATCH=0 MISSING=0`。** 最终核验是在 Snellius 侧**独立复算 md5**
比对 manifest，不是复用传输时的记录。实测 23–194 MB/s。

**校验真的拦下过一次，起因是脚本缺陷（2026-08-27）**：作业一变 `COMPLETED`
就发起传输，撞上了 **VIC 在最后一个时步之后才写 state** 这件事。
rsync 前抓的尺寸 2.61 GB，传完时文件已长到 3.45 GB，双端比对因此报
`MISMATCH` 并按设计中止。事后核对远端那份是完整正确的，但
**脚本本身可能把正在写的文件当成完整文件运走**——只要尺寸恰好没变就查不出来。
已加"尺寸静止才传、传完重读尺寸记账"，重传后两端 `829aba22…` 一致。

**教训**：Slurm 的 `COMPLETED` 不等于文件写完。任何在作业结束后立即读写
输出/状态文件的自动化，都必须自己等文件稳定。

**站点差异必须随数据一起交付**：Anunna 二进制 sha256 `44210f20…`
（netCDF 4.6.1 串行 + mpich 3.1.3），Snellius 是 `78dfb834…`
（netCDF 4.9.2 并行 + OpenMPI），**两者不可逐位比较**。
这一点写在 `anunna_rerun/anunna_binary_provenance.txt` 里，随数据落地。

## 5. 必须知道的机制结论（H 线的"学费"）

### 5.1 坝：冷启动第一年不工作

全球坝的激活条件 `month == op_month` 里，`op_month` 只在**年变更**时被赋值
（`dam_register.c:344-353`），初值 `NODATA_DAM = -1`。**一次不跨年的冷启动，
6,294 座全球坝一步都不动**——H4 首轮 storage 12 个月逐位不变即此。
连带：`years_running = months_running / 12` 需要**满 12 个月**历史，
`op_release` 才非零。

**推论**：H5 的第一年、H 生产的第一年都是坝的空转年；H 线 spin-up 必须
用过渡段把这一年提前付掉。

### 5.2 `lu_apply` 死区不对称（已修）

死区两边不对称 → "只收不放" → 守恒检查中止。**任何跨年际 Cv 切换的 H 线运行
在 `0ff3e996` 之前都跑不过去**。→ [修复文档](HumanImpact_luapply死区修复_20260826.md)

### 5.3 state 往返的两条硬约束

- **`INIT_STATE` 让首步同时算 new_month 与 new_year**
  （`dam_register.c:331-340`；`plugin_forcing_utils.c:173-185` 让 `current == 0`
  无条件 `forcerun`），所以**重启运行会在第一步做一次 Cv 切换**，
  重启 ≠ 连续运行。
- **DAMS-on 的运行无法 restore DAMS-off 写出的 state**：`dam_restore()`
  用受检的 `nc_inq_varid` 逐个取 13 个坝变量（`dam_state.c:373-376`），
  缺一个就退出。`irr_restore()` / `lu_restore()` 同理。
- VIC **不校验 state 的日期**，所以末态可以回到任意起始年（自然线 E3 已用过）。

### 5.4 分解：铁律的适用范围

"WATERUSE run 必须用 wateruse-aware 分解"**只约束开了 WATERUSE 的运行**。
关掉 WATERUSE/DAMS 时没有跨 rank 链接可丢，应当用 groups256 换取并行度
（v1.1.0 的 `max_usable_ntasks` 只有 31.41）。

### 5.5 求和口径陷阱（三个，都会给出"看起来合理"的错数）

| 陷阱 | 错法 | 正确 | 出处 |
|---|---|---|---|
| `WI_TREM` 镜像 `WI_REM` | 两个都加 | `SURF + GW + REM + DAM` | H1 |
| `OUT_REQUIREMENT` 可为负 | 直接求和当灌溉需求 | 用经 `flag_req` 过滤的 `OUT_DEMAND` | H3 §2b |
| 坝的水量恒等式缺项 | `S(m) − S(m−1) = I − R` | `S(m) = S(m−1) + I − R − water-use 从坝取水` | H4 §5 |
| 回归恒等式只在全球成立 | 逐格点查 `R = W − C` | 开远程取水后水在 A 取、B 还，**只有全球闭合**（逐格点 20,438 个不满足） | H1 重跑 §4 |

### 5.6 `BASEFLOW` 必须是 `NIJSSEN2001`

bundle 把 Nijssen2001 的 d1–d4 存在 ARNO 的变量名 `Ds`/`Dsmax`/`Ws`/`c` 之下
（`Ws` 取值 10–99.6，作为 ARNO 的分数不可能）。写 `ARNO` 就跳过
`vic_init.c:849-860` 的转换，**baseflow 塌到产流的 0.08%**。
H1–H4 全部跑在这个错误上（都是 `GWM FALSE`）。
**但只在 GWM=FALSE 下成立**：`runoff_GWM` 从不给 `cell->baseflow` 赋值、
也不用这四个参数，GWM=TRUE 时 baseflow 恒 0 且移交 MODFLOW，该选项惰性。
两道守门闸因此都按 GWM 分支。→ [专文](HumanImpact_BASEFLOW配置错误_20260826.md)

**重跑后的实测（2026-08-26/27，Anunna）**，判据分档已由两个独立参照校准：

| 场景 | 实测占比 | 参照 |
|---|---|---|
| 冷启动首月（1979-01，H1 两臂） | 0.8291 / 0.8294 | 自然线 `bfsmoke` 1979-01 = **0.8294** |
| 冷启动首月（2003-01，H2 两臂） | 0.8393 / 0.8403 | 同上量级 |
| 冷启动首月（2003-07，H3 两臂） | 0.7697 / 0.7726 | 7 月蒸散强，略低于 1 月 |
| **全年（2003，H3 对照臂）** | **0.5296** | 自然线 `bfsmoke` 全年 = **0.5293** |

**冷启动首月一律偏高，与日历月份无关**（初始土壤水集中排放），
判据据此分档：单月 0.20–0.90、≥6 条记录 0.20–0.70、GWM=TRUE 须恰好为 0。
第一版判据把为全年校准的区间套到单月上，误判过一个完全正常的 1 月。

**两次跨站吻合**（1979-01 的 0.8294、全年的 0.5296 vs 0.5293）发生在
不同机器、不同 netCDF 与 MPI 栈、不同植被底座之间——是有力的旁证，
但**不构成逐位可比的证据**（见 §4.5）。

### 5.6b 模型在作业间逐位可复现（2026-08-27 实证）

`h2r`（2003-01 单月）与 `h3ryrctl`（2003 全年）的**配置在 1 月完全一致**
（同 bundle、同分解、同 `BASEFLOW`、water-use 开 / 灌溉关 / 坝关）。
两者是**两个独立的 Slurm 作业**，不同节点分配、不同 MPI 启动。

**28 个共有 `OUT_` 变量，1 月记录逐位相同，无一例外。**

这条以前从没验过，它同时给出三个结论：

1. VIC 在本配置下**跨作业确定性可复现**——同输入必得同输出；
2. 32-rank 分解的结果**不依赖节点落位**，MPI 归约顺序稳定；
3. **反过来要记住**：H2 的验收数与 H3 全年的 1 月**不是两个独立样本**，
   两者互相印证没有信息量，引用时不能当作交叉验证。

`h3ryrctl` 逐月 baseflow 占比：1 月 0.8393（冷启动）、2–12 月 0.42–0.53、
全年 **0.5296**。1 月与 `h2r` 相同是上述逐位一致的直接推论，不是巧合。

### 5.9 state 往返曾经不无损——**根因已查明，`e083c9f3` 起已修复**

**当前状态（2026-08-29 起）：重启无损。** 结论在本节末，中间几段是当初的
观测与一次被否掉的假设，保留是为了不重蹈；**读到那几段不要当成现状**。

当初的观测（`0ff3e996` 及更早）：A 路（2004 从 state 重启）对 B 路
（2003–2004 连续）**43 个变量中 39 个有差异，从第 1 个月起**。
全局积分量吻合到 **1e-5**，但不逐位相同。

**最终根因**见 §6.7 与
[修复说明](HumanImpact_重启luapply覆写snow状态修复_20260828.md)：
重启第 0 步 `lu_apply()` 覆写已恢复的 `snow.MELTING`，翻转反照率衰减分支。

**一个被自己的数据否掉的候选**（当时曾被列为主嫌）：「重启用气候态 LAI 播种，
而本线用 `FROM_VEGHIST`」
——`lu_apply` 用 LAI 的方式只有一处布尔判断
（`LAI <= 0`，`lu_apply.c:196`），而气候态与 veghist 在该判断上的分歧只有
**0.11%**，实际有差异的 Cv 变化格点是 **12.2%**，差约一百倍。
`lu_apply` 只读 `veg_var` 的三个字段：`Wdew`（state 中已存）、`LAI`（同上）、
`AnnualNPP`（`CARBON FALSE`，恒为 0）。详见专文 §3c。

**已确证的观测**：99.8% 的差异格点是 Cv 年际变化的格点——`lu_apply` 是差异的
**发生地**，但不是已查明的**来源**。陆面差异是**衰减瞬变**（首月最大、随后回落），
而**坝库容是积分器，会持续累积**（单坝 0.11→60.8 hm³）。

**⚠️ 2026-08-29 已修复（`e083c9f3`），上述三条生产纪律全部作废。**
实测：S1（年中重启）与 S2（跨年重启）**18/19 变量逐位相同**，
全部物理量与通量无差异；唯一残差是 `OUT_WATER_ERROR` 的 ULP 级记账噪声
（2⁻³⁶ / 2⁻³⁰），不回写状态。冷启动 19/19 逐位不变，故 **H1–H4 验收未重跑**。
**41 年生产可按任意日期分段。**
→ [专文 §7](HumanImpact_state往返无损性_A对B_20260827.md)

**唯一保留的约束**：跨 SHA 续跑必须重新生成 state——旧 SHA 写出的 state
缺少新增的六个状态变量，代码会降级并打警告（不中止），
但那样的重启不具备已验证的无损性。

→ [专文](HumanImpact_state往返无损性_A对B_20260827.md)

### 5.10 判据纪律：float32 输出必须用 float32 容差

H4 首次验收报出 140 次库容越界与 220 个预算失衡格点。量化后全年超出量合计
**0.000383 hm³**（占总库容 5.8e-9%，单次约 1 立方米）——**输出是 float32 写的**，
蓄至库容的水库回读会高出一个 ULP，四项 float32 相加的残差也不可能紧于几个 ULP。
判据当初按 float64 写，把舍入当成了错误。容差改为 float32 精度后：**0 和 0**。

**假阳性会消耗对判据的信任**，与漏报同样有害。凡对 float32 输出做有界性或
守恒检验，容差必须按 float32 定。

### 5.7 配置纪律（负责人 2026-08-24 定）

所有 smoke **只在 Snellius 跑**；配置**把全部 VIC 选项写全**，默认值也显式写出
并标 `# default`；**被禁插件的路径类选项写成注释**（写实值触发路径校验）。
两个例外：`OUTPUT_FORCE` 与 `ATMOS_STEPS_PER_DAY` 在 image driver 里写了必败。

### 5.8 `OUT_DEMAND` 是逐时步累加的通量，单月冷启动会严重失真

`wu_output.c:385`：`out_data[...][OUT_DEMAND][0] += ...`，**每时步累加、按输出间隔求和**。
一个始终得不到水的格点**每个时步都重新贡献一次需求**；灌到位后 `flag_req`
转假（`irr_run.c:205-215`），累加才停止。

后果有两个，都在 H3 重跑里实测到了：

1. **供水越差，月度需求看起来越大。** ARNO 轮河道近乎无水，缺水格点整月反复累加，
   单月需求比本轮高 40.3%；而**全年尺度上需求反而低 6.9%**（正确基流排干土柱→
   土壤更干→真实需求更高）。**同一个量，两个尺度符号相反。**
2. **冷启动单月不可用于绝对量。** 同为 2003-07：冷启动需求 20,551,439，
   spin-up 六个月后 66,376,767，**相差 3.23 倍**。

**纪律**：灌溉满足率、需求量这类比值与绝对量，**只引用 spin-up 之后的多月/全年数**。
H3 单月那个 18.2%→36.1% 是冷启动伪信号，已在单月验收文档顶部标注不可引用。
这条是继四个"求和口径陷阱"（§5.5）之后的第五个，性质相同：
**量本身没错，错在把它当成了另一种量**。

### 5.11 `OUT_DISCHARGE` 是 `m3 s-1`，是唯一不是 mm 的通量

本批输出里 `OUT_GDAM_*` 是 `hm3`，**`OUT_DISCHARGE` 是 `m3 s-1`**，其余通量都是 mm。
H5 分析最初把它与 mm 类一同"逐月求和 ÷ 年数"并标 `mm/yr`——单位错，
且**把瞬时流量率按月累加本身没有物理意义**。

**纪律**：处理 VIC 输出前先读 `units` 属性，不要按变量名归类。
基于错误绝对量的**比值**仍成立（同量相除抵消），但绝对量必须作废。
→ [H5 验收 §7a](HumanImpact_H5_全配置五年验收_20260831.md)

### 5.13 跨插件重启：补种的状态要按配置列全，且要补冷启动第一年做的事（2026-09-04）

三次同类失败，一天之内：

| 死在 | 缺的 | 为什么会缺 |
|---|---|---|
| trans 2h19m | 坝的入流历史（0/0 = NaN） | 冷启动第一年坝不运行、白攒历史；seeded restart 跳过了这一年 |
| hp1 18 s | `STATE_LU_CV` | spin-up 关 landuse，生产开 |
| hp1 23 min | `STATE_IRR_LEFTOVER` 等四个 | spin-up 关 irrigation，生产开——**补了 landuse 就没再往下列** |

每个插件的 `*_restore()` 读自己的状态变量都是无条件的。规则：

1. **列清单要从配置读**，不是从记忆——`seed_plugin_state.py` 读目标配置里
   开着的插件，对照每个插件的状态变量表，缺什么补什么；`run_hprod.slurm` 的
   preflight 同样按配置核对（本次查 10 个）。
2. **补什么值**：有真值用真值（`STATE_LU_CV` = bundle 静态 Cv，逐位一致）；
   没有就用冷启动初值（四个灌溉变量 = 0，`initialize_irr_var()` 就是这么给的），
   并且**问一句冷启动第一年替这个插件做了什么**（坝：攒 12 个月入流历史）。
3. **结构从跑过该插件的真实 state 抄**（用 H5 末态做模板），不从源码重建。
4. `grep -q` 配 `set -o pipefail` 会因 SIGPIPE 返回 141，**变量存在反而报缺**；
   用 `grep -c`。这个又白丢了一次提交。

→ [spin-up 执行与收敛](HumanImpact_Hline_spinup执行与收敛_20260902.md) §9b、§9e

### 5.12 BC 爆点：病灶在蒸散路径，不是热容（2026-08-31）

`50.5417°N / −124.3750°W`，2003-12。取该格点逐月序列后定位到：
**`OUT_EVAP = 8.849e7 mm`（一个月内八千八百万毫米）**，其潜热
（约 8.5e7 W m⁻²）与观测到的能量误差 1.19e8 W m⁻² 同量级
——**能量误差就是这团虚假蒸散的潜热**。

这解释了 `8fb04973` 与 `48f4fa69` 两道热容守卫为何打偏：
它们守的是 `snow_pack_capacity == 0` 那一支。
**负责人 2026-08-31 决定不再追查**；若日后立项，起点是蒸散/升华路径，
且不应在未定位的情况下再加守卫。

## 6. 已知的遗留缺陷（不阻断，但要记着）

1. `dam_put_data` 按 `iDam` 索引而插件 outvar 的 `nelem` 恒为 1
   （`dam_output.c:316` vs `plugin_output.c:50`）——同格双坝会**越界写**。
   参数侧已用 v2 回避，**代码侧未修**。
2. `dam_operate` 的自检用**整数 `abs`** 取 double 实参（`dam_run.c:64`），
   小于 1 hm³ 的记账误差永远触发不了那条 `log_err`——该自检目前形同虚设。
3. 50.5417°N / −124.3750°W（BC 海岸山）单格点 12 月爆点：与 landuse、dams
   均无关；全年 1 次，剔除后统计正常。→ H3 §6.3。
   **2026-08-31 更新：病灶已定位在蒸散路径，不是热容**——该格点 2003-12 的
   `OUT_EVAP = 8.849e7 mm`，其潜热（~8.5e7 W/m²）与实测的 1.19e8 W/m² 能量
   误差同量级。这解释了为什么两处热容 guard（`8fb04973`、`48f4fa69`，均已
   确认是 `e083c9f3` 的祖先）碰不到它：它们守的是 `snow_pack_capacity == 0`，
   不是蒸散路径。详见 §5.12。**负责人决定暂不深究**，此条留作起点。
4. 分解 v1.1.0 丢弃的 5,549 条链接**聚集在咸海、墨西哥湾沿岸、华北平原**——
   这三个区域的区域性结论必须先查 `dropped_links_manifest`。
5. 零丢失分解 `v2.0.0_20260825` 已就绪未采用（并行度掉到 5.88）。
6. **H 阶梯的判据全是差分与守恒检查，抓不到"两臂同错"的配置错误**——
   `BASEFLOW` 这个错误横跨 6 次全球运行约 6,000 SBU 无人察觉。
   **已补**：`scripts/check_baseflow_fraction.py` 随 `run_gate.slurm` 每次跑完自动执行，
   **按 GWM 分支**——`GWM FALSE` 查占比是否在 0.2–0.7，`GWM TRUE` 查 baseflow 是否恰好为 0；
   脚本同样只在 `GWM FALSE` 时**拒跑** `BASEFLOW ARNO`。
7. ~~**state 往返不无损，根因未查明**~~ **已查明并已修复（2026-08-28/29）。**
   根因：重启第 0 步 `lu_apply()` 被无条件调用（`lu_force.c` ←
   `plugin_forcing_utils.c:174` 的 `current == 0`），其中
   `lu_apply.c:1063` → `lu_support.c:265-279` 用日期窗口启发式覆写刚从
   state 恢复的 `snow.MELTING`，翻转 `snow_albedo()` 的衰减分支。
   关掉 `LANDUSE_FORCE` 可消除 99.4% 的受影响格点。
   修复走三次提交：`bbc60550`（跳过年中重启的 `lu_apply`，新增
   `STATE_SNOW_TMP_INT_STORAGE`/`STATE_VEG_LAI`）、`00901b95`
   （`STATE_SNOW_DEPTH`——`DENS_BRAS` 下深度才是预报量，反推不逐位）、
   `e083c9f3`（`STATE_ENERGY_GRND_FLUX`/`DELTAH`/`FUSION`——`CLOSE_ENERGY`
   的迭代初值）。**验收**：冷启动 19/19 逐位一致，S1/S2 18/19 逐位一致
   （仅 `OUT_WATER_ERROR` 在 2⁻³⁶/2⁻³⁰ 量级）。
   → [修复说明](HumanImpact_重启luapply覆写snow状态修复_20260828.md)、§5.9。
   附带发现（`veg_var` 播种取 `veg_lib` 气候态而 H 线跑 `FROM_VEGHIST`）
   一并由 `STATE_VEG_LAI` 解决；**但注意它当初被列为"主嫌"是错的**，
   实测其解释不了差异量级，专文 §3c 保留了这段证伪。
8. 全球坝首年净放空 543,199 hm³——**已查明不是缺陷**：所有水库从
   `DAM_ALPHA = 0.85` 起步（2004-01 逐坝充蓄率 p10=中位=p90=**0.850**），
   首年是向真实运行水位弛豫。问题改写为**要几年收敛**，判据与载体见
   [算例设计](HumanImpact_A对B根因与水库spinup_算例设计_20260827.md) §2。
9. H2 的巴塔哥尼亚水量误差尾点（52.7083°S / 73.2917°W，`WE=2.039932`）
   与基流、与新雪盖守卫**均无关**，两轮逐位相同。监测项。

## 7. 待负责人定

**未决**

1. 其余三个坝分级（T1/T2/T4）是否也出 v2（各有 1/7/296 个双坝格点）。
   纯参数侧收尾，只有将来想换水库筛选档次做敏感性试验才需要。
2. **`GWM=TRUE` 臂缺 `OUT_GWRECHARGE`**（2026-09-06 落实决定时发现）：
   该臂被定为 offline coupling 的输入，但 43 个输出变量里没有地下水补给量——
   而那正是要喂给 MODFLOW 的通量。全球总量可由水量残差推出（41 年均约 167 mm/yr，
   与自然线 G 轨的 161 mm/yr 相符），**逐格逐月的分布没存下来**。
   建议先做反算（`P + APPLIED − E − Rs − Δ土壤水 − ΔSWE`，一天出结果，误差来自缺冠层截留），
   量化误差后再决定是否值当为一个变量重跑两天（约 12.8k SBU）。
   → [验收](HumanImpact_生产41年验收_20260906.md) §10a
3. **scratch 的长期归属**：2026-09-06 已把 `/scratch-shared/sliu` 全部 2,210 个文件
   （1.1 TB）touch 一遍，期限推到约 09-20。**这是缓兵之计**——要么每两周重做，
   要么决定哪些提升到 project space（配额 3 TB，现用约 93 GB）。

**已定**

0. ~~十年过渡段若不够，是否再来十年~~ **已定（2026-09-04）：够，不加。**
   依据是尾段趋势检验（库存/容量 1994–98 斜率仅为年际波动的 0.14 倍），
   **§2c 四判据字面上未通过**——判据 2/4 在真实气象下测不出收敛，
   这是对设计文档的更正。→ [spin-up 执行与收敛](HumanImpact_Hline_spinup执行与收敛_20260902.md) §9c
0b. ~~生产第一年的水库调度~~ 问题已改写：入流历史已由 `seed_dam_history.py`
   从 c3 真实径流补满五年，调度器从生产第一步起就有入流气候态；
   `history_demand` 仍为 0，`demand_avg <= 0` 走 `release = inflow_avg` 的安全支路，
   生产第一年顺带成为需求历史的自旋年。**接受。**
0c. ~~**41 年生产已于 2026-09-04 起跑**~~ **已完成（2026-09-06）**：八段全部 exit 0、
   per-rank 日志 0 ERROR、492 月整；**F 臂（GWM=FALSE）验收通过**
   （余项 −0.89%、基流占比 0.5221、41 年逐年过 A/B 线、无漂移、接口无跳变），
   T 臂跑通但带 20% 开口。全程 ≈26.1k SBU。末态与验收产物已归档
   `archive/hprod_41yr_v1/`（31 GB，`MD5SUMS` 143 条）。
   → [**41 年生产验收**](HumanImpact_生产41年验收_20260906.md)、运行日志
   `20260904-snel-hprod` + `20260906-snel-hprod-accept`
0d. **负责人 2026-09-06 就验收的四点决定**：① GWM=TRUE 臂只作耦合前基准、存档保留，
   可作 offline coupling 输入（**但缺 `OUT_GWRECHARGE`，见未决 2**）；② 爆点暂搁置，
   已出任务书交代码侧尝试修复
   （[`prompts/prompt_snowseason_blowup_two_signatures_20260906.md`](prompts/prompt_snowseason_blowup_two_signatures_20260906.md)，
   收窄为两个独立失效模式）；③ 1979–1998 坝群按 1998 年状态运行——**接受，不重跑**；
   ④ scratch 全部 touch 一遍（已完成，期限到约 09-20）。

4. ~~spin-up 依赖链是否提交~~ **已定（2026-08-31）：提交**，七作业链
   `26247300`–`26247307`，全链估 ~21k SBU。执行记录见上引文档。
5. H 生产两个 GWM 模式都跑（已定：是；H4/H5 排期按双臂算）。
6. ~~H1–H3 是否重跑~~ **已定（2026-08-26）：H1–H4 全部重跑，已完成并全部通过**
   → [重跑计划](HumanImpact_全阶梯重跑计划_20260826.md) 与四份重跑验收。
7. **41 年生产** 已获同意（2026-08-31），排在 spin-up 收敛之后。

## 8. 文档索引（H 线全部，按主题）

上面各节引用的是**当前在跑的东西**；这里是 H 线从建参数到跑 gate 的完整文档表。

### 8.1 阶梯与运行

| 文档 | 内容 |
|---|---|
| [`HumanImpact_smoke测试设计_20260823.md`](HumanImpact_smoke测试设计_20260823.md) | H0–H5 判据与排期理由 |
| [`HumanImpact_H0_preflight结果_20260824.md`](HumanImpact_H0_preflight结果_20260824.md) | 离线契约 preflight |
| [`HumanImpact_H1_WATERUSE验收_20260824.md`](HumanImpact_H1_WATERUSE验收_20260824.md) | H1 |
| [`HumanImpact_H2_16class底座验收_20260825.md`](HumanImpact_H2_16class底座验收_20260825.md) | H2 |
| [`HumanImpact_H3_IRRIGATION验收_20260825.md`](HumanImpact_H3_IRRIGATION验收_20260825.md) | H3 |
| [`HumanImpact_H4_DAMS验收_20260825.md`](HumanImpact_H4_DAMS验收_20260825.md) | H4 首轮 |
| [`HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md`](HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md) | 重跑① 的中止分析 |
| [`HumanImpact_luapply死区修复_20260826.md`](HumanImpact_luapply死区修复_20260826.md) | `0ff3e996` 修复说明 |
| [`HumanImpact_BASEFLOW配置错误_20260826.md`](HumanImpact_BASEFLOW配置错误_20260826.md) | **`BASEFLOW` 配置错误与已跑结果的可用性** |
| [`HumanImpact_全阶梯重跑计划_20260826.md`](HumanImpact_全阶梯重跑计划_20260826.md) | **H1–H4 全线重跑的 11 个作业与判据** |
| [`HumanImpact_H1_WATERUSE重跑验收_20260826.md`](HumanImpact_H1_WATERUSE重跑验收_20260826.md) | **H1 重跑（Anunna，NIJSSEN2001）验收** |
| [`HumanImpact_H2_16class底座重跑验收_20260826.md`](HumanImpact_H2_16class底座重跑验收_20260826.md) | **H2 重跑验收**（需求逐位不变；尾点逐位不变） |
| [`HumanImpact_H3_IRRIGATION重跑验收_20260826.md`](HumanImpact_H3_IRRIGATION重跑验收_20260826.md) | **H3 单月重跑验收**（取水从地下水转向地表水；§1 单月满足率**不可引用**） |
| [`HumanImpact_H3_全年重跑验收_20260827.md`](HumanImpact_H3_全年重跑验收_20260827.md) | **H3 全年重跑验收**（可引用的满足率 5.22%→5.73%；纠正单月的机制解释） |
| [`HumanImpact_H4_DAMS重跑验收_20260827.md`](HumanImpact_H4_DAMS重跑验收_20260827.md) | **H4 重跑验收**（5,695 座全球坝运行；两个"违例"是 float32 判据错） |
| [`HumanImpact_state往返无损性_A对B_20260827.md`](HumanImpact_state往返无损性_A对B_20260827.md) | **state 往返不无损**（实测）；根因未确定，§3c 记录了一个被否掉的候选 |
| [`HumanImpact_A对B根因与水库spinup_算例设计_20260827.md`](HumanImpact_A对B根因与水库spinup_算例设计_20260827.md) | **算例设计**：A/B 根因定位阶梯 + 水库 spin-up 判据；§0 用现有数据免掉两组实验 |
| [`HumanImpact_H5_全配置五年验收_20260831.md`](HumanImpact_H5_全配置五年验收_20260831.md) | **H5 验收**：五年无漂移；GWM=TRUE 水量平衡开口 20%；`OUT_DISCHARGE` 单位更正 |
| [`HumanImpact_Hline_spinup设计_20260826.md`](HumanImpact_Hline_spinup设计_20260826.md) | spin-up 四段设计 |
| [`HumanImpact_Hline_spinup执行与收敛_20260902.md`](HumanImpact_Hline_spinup执行与收敛_20260902.md) | **spin-up 执行记录**：c1/c2 完成；c1→c2 与自然线逐场吻合；水库五年四判据全不满足 |
| [`HumanImpact_重启luapply覆写snow状态修复_20260828.md`](HumanImpact_重启luapply覆写snow状态修复_20260828.md) | **重启无损性修复说明**（`bbc60550`→`00901b95`→`e083c9f3` 三次提交与逐轮验收） |
| [`prompts/prompt_hprod_handover_20260905.md`](prompts/prompt_hprod_handover_20260905.md) | **41 年生产交接书**（接手 agent 的入口：作业链、路径、验收步骤、教训、未决项） |
| [**`HumanImpact_生产41年验收_20260906.md`**](HumanImpact_生产41年验收_20260906.md) | **41 年生产全程验收**（两臂 1979–2019）：逐年通量与稳定性、段间接口、爆点两种签名、水库两个口径与趋势检验、两臂对比、告警与部门顺序两处更正、归档与五个未决项 |

### 8.2 16 类底座（VersionA）

| 文档 | 内容 |
|---|---|
| [`HumanImpact_VersionA_16class_schema.md`](HumanImpact_VersionA_16class_schema.md) | 16 类的定义与字段 |
| [`HumanImpact_VersionA_16class接口契约.md`](HumanImpact_VersionA_16class接口契约.md) | 与 VIC 的接口约定 |
| [`HumanImpact_VersionA_16class_QA清单.md`](HumanImpact_VersionA_16class_QA清单.md) | QA 判据 |
| [`HumanImpact_VersionA_Option1_最终验收报告_20260818.md`](HumanImpact_VersionA_Option1_最终验收报告_20260818.md) | Option1（3 crop 类年内恒定 Cv）验收 |
| [`HumanImpact_VersionA源码接口审计_阶段1.md`](HumanImpact_VersionA源码接口审计_阶段1.md) | 源码接口审计 |
| [`HumanImpact_VersionA_dynamic_landuse源码接口审计.md`](HumanImpact_VersionA_dynamic_landuse源码接口审计.md) | 动态 landuse 接口 |
| [`HumanImpact_VersionA_monthly_landuse_Option2设计.md`](HumanImpact_VersionA_monthly_landuse_Option2设计.md) | Option2（未采用） |
| [`HumanImpact_synthetic_natural敏感性版说明.md`](HumanImpact_synthetic_natural敏感性版说明.md) | 合成 natural 敏感性版底座的说明 |

### 8.3 作物参数

| 文档 | 内容 |
|---|---|
| [`HumanImpact_crop_vegetation参数计划.md`](HumanImpact_crop_vegetation参数计划.md) | 总体计划 |
| [`HumanImpact_crop_MODIS_MIRCA与crop_calendar设计.md`](HumanImpact_crop_MODIS_MIRCA与crop_calendar设计.md) | MODIS/MIRCA 与作物历 |
| [`HumanImpact_MIRCA时间映射options.md`](HumanImpact_MIRCA时间映射options.md) | MIRCA 时间映射选项 |
| [`HumanImpact_A3_crop静态参数源审计.md`](HumanImpact_A3_crop静态参数源审计.md) | 静态参数源 |
| [`HumanImpact_A3_crop_height_root候选与建议.md`](HumanImpact_A3_crop_height_root候选与建议.md) | 株高/根系候选 |
| [`HumanImpact_crop后续实施计划_等待albedo.md`](HumanImpact_crop后续实施计划_等待albedo.md) | 后续计划 |

### 8.4 灌溉与水资源利用

| 文档 | 内容 |
|---|---|
| [`HumanImpact_irrigation_phase1_audit_20260813.md`](HumanImpact_irrigation_phase1_audit_20260813.md) | 灌溉参数审计 |
| [`HumanImpact_irrigation_wateruse当前实施范围.md`](HumanImpact_irrigation_wateruse当前实施范围.md) | 实施范围界定 |
| [`WaterUse_生产线验收总表.md`](WaterUse_生产线验收总表.md) | water-use 生产线验收总表 |
| [`WaterUse_完整forcing_smoke验收.md`](WaterUse_完整forcing_smoke验收.md) | 完整 forcing 的 smoke |

### 8.5 坝参数

| 文档 | 内容 |
|---|---|
| [`HumanImpact_Dam参数分级重建_20260819.md`](HumanImpact_Dam参数分级重建_20260819.md) | T1–T4 分级重建 |
| [`HumanImpact_Dam参数分级对比表.md`](HumanImpact_Dam参数分级对比表.md) | 分级对比 |
| [`HumanImpact_Dam参数v2_双坝格点合并_20260825.md`](HumanImpact_Dam参数v2_双坝格点合并_20260825.md) | **v2 合并同格双坝** |

### 8.6 植被 forcing 与分解

| 文档 | 内容 |
|---|---|
| [`HumanImpact_veghist_fcanopy_floor修复_20260824.md`](HumanImpact_veghist_fcanopy_floor修复_20260824.md) | 16 类月度 veghist 的 fcanopy floor |
| [`Decomposition_wateruse_dams_v1.1.0_20260825.md`](Decomposition_wateruse_dams_v1.1.0_20260825.md) | **wateruse+dams 分解 v1.1.0** |

### 8.7 自然线里 H 线要引用的两份

| 文档 | 为什么 H 线要看 |
|---|---|
| [`Natural_luapply切换单格点爆点机制分析_20260823.md`](Natural_luapply切换单格点爆点机制分析_20260823.md) | BC 单格点爆点的最初分析；**其"由 lu_apply 年际切换触发"的归因已被 H3 §6.3 推翻** |
| [`Natural_monthly_veghist_forcing_1979_2019转换.md`](Natural_monthly_veghist_forcing_1979_2019转换.md) | 月度 veghist 的转换配方，16 类版沿用同一套 |

## 9. 交付位置约定

- 分析文档 → `vic_global/vic_parameter/docs/`（中文，带日期后缀）
- 运行/事件日志 → `vic_infra/runs/YYYY-MM.md`（表格行中文、叙述节英文，
  `### date — title`）
- 任务书 → `vic_parameter/docs/prompts/`（2026-09-02 从 `vic_coupled/prompts/` 迁入；
  那个目录不在任何仓库里，12 份任务书只有本地一份）
- ADR-0003：**不就地改 VIC 源码**，修复走新 SHA

### 9.1 Anunna 工作区已退役（2026-08-31）

H1–H4 的 BASEFLOW 重跑、以及 state 往返无损性的 S1/S2/N1/N2/N3
单因子诊断阶梯，2026-08-26 起因 Snellius 资源紧张临时挪到 Anunna 执行。
**2026-08-31 负责人删除了 Anunna 的 `vic_code/` 与 `vic_runs/`（共 216 GB）。**

因此 H1r–H4r、A/B 诊断各份验收文档里出现的
`/lustre/nobackup/WUR/ESG/liu297/vic_runs/...` 路径**已不存在**，
读到时按下表换到 Snellius：

| Anunna 原路径 | Snellius 现路径 |
|---|---|
| `vic_runs/{h1r,h2r,h3r,h4r,abdiag,abdiag_e083}/result_*` | `/scratch-shared/sliu/<同名>/result_*` |
| `vic_runs/<臂>/{配置,日志,验收 JSON,manifest}` | `/scratch-shared/sliu/<臂>/_meta/` |
| `vic_runs/*.py`、`*.sh` | `/projects/0/prjs2087/vic/scripts/` |
| `vic_code/VIC-<sha>` | `/projects/0/prjs2087/vic/code/VIC-<sha>`（Snellius 独立构建） |

删除前核对过：六个臂的 netCDF 文件数与总字节数两端逐字节一致；
全部非 .nc 产物（1,992 个文件）打包为
`/scratch-shared/sliu/anunna_rerun/anunna_vicruns_meta.tgz`
（sha256 `5f28cc72c9006710bd82ef07d0e309ce44f672536aa8d4fda0c960e1b3ab9151`），
同目录 `README_anunna_retirement.md` 有完整清单。

两点提醒：

- `/projects/0/prjs2087/vic/scripts/` 下这批脚本（`make_*_configs.py`、
  `compare_*diag.py`、`port_config_to_snellius.py` 等）**内含 Anunna 路径**，
  是诊断阶梯怎么生成的记录，复用前必须改路径。
- Anunna 二进制是 netCDF 4.6.1 串行 + mpich 3.1.3 构建，与 Snellius 的
  netCDF 4.9.2 并行 + OpenMPI **不可逐位比较**（见 §5.6b 的跨站说明），
  删掉不损失任何可比性。五个 SHA 全部已推到
  `origin/fix-restart-luapply-snow-state`，源可随时重建。
