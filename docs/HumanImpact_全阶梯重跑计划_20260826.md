# H 阶梯全线重跑计划（BASEFLOW 修正后）

> 日期：2026-08-26
> 负责人决定：**H1–H4 全部重跑**
> 缘由：[`HumanImpact_BASEFLOW配置错误_20260826.md`](HumanImpact_BASEFLOW配置错误_20260826.md)
> 生成器：`scripts/make_baseflow_rerun_configs.py`（8 份配置，自检全过）
> 作业脚本：`simulations/run_gate.slurm`（一份通吃四个 gate）
> 状态：**全部就绪，未提交**

## 1. 这一轮相对上一轮改了什么

| 项 | 旧 | 新 | 理由 |
|---|---|---|---|
| `BASEFLOW` | `ARNO` | **`NIJSSEN2001`** | bundle 存的是 d1–d4；写 ARNO 时 baseflow 只有产流的 0.0785% |
| 二进制 | H1–H3 用 `f2f2dbde` | **`0ff3e996`** | 含 `lu_apply` 死区修复 + 两个此前未部署的加固提交 |
| 分解 | H1–H3 用 wateruse v1.0.0 | **wateruse+dams v1.1.0** | 让 H1–H4 与生产落在**同一个分解**上，绝对量才可互比 |
| H1 对照臂 | 借用自然线 E6 的输出 | **自建 `global_h1rctl.txt`** | E6 也是 ARNO 跑的，不再可比；H 线不该依赖别人的产物 |

**分解换版的代价说明**：v1.1.0 相对 v1.0.0 多丢 4,662 条 water-use 链接
（占 0.187%），换来的是坝链接少丢 1,575 条。H1–H3 没有坝，本可以继续用 v1.0.0
拿到略好的 wu 链接保留率；选 v1.1.0 是为了**整条阶梯口径统一**——
这一轮重跑的目的正是产出可引用的绝对量，口径不统一就白跑。

## 2. 11 个作业

| # | gate | 配置 | 时段 | 被测变量 | 对照 |
|---|---|---|---|---|---|
| 1 | H1 | `h1r/global_h1r.txt` | 1979-01 | WATERUSE ON | ↓ |
| 2 | H1 | `h1r/global_h1rctl.txt` | 1979-01 | WATERUSE OFF | 与 #1 成对 |
| 3 | H2 | `h2r/global_h2r.txt` | 2003-01 | 16 类底座（bundle v3 + FROM_VEGHIST + 动态 Cv） | ↓ |
| 4 | H2 | `h2r/global_h2rctl.txt` | 2003-01 | 14 类自然 bundle + FROM_VEGPARAM | 与 #3 成对 |
| 5 | H3 | `h3r/global_h3r.txt` | 2003-07 | IRRIGATION ON | ↓ |
| 6 | H3 | `h3r/global_h3rctl.txt` | 2003-07 | IRRIGATION OFF | 与 #5 成对 |
| 7 | H3 | `h3r/global_h3ryr.txt` | 2003 全年 | IRRIGATION ON | ↓ |
| 8 | H3 | `h3r/global_h3ryrctl.txt` | 2003 全年 | IRRIGATION OFF | 与 #7 成对 |
| 9 | H4 | `h4r/global_h4e.txt` | 2003–2004 | DAMS ON（B 路），中途写 2004-01-01 state | ↓ |
| 10 | H4 | `h4r/global_h4ectl.txt` | 2003–2004 | DAMS OFF | 与 #9 成对 |
| 11 | H4 | `h4r/global_h4d.txt` | 2004 | DAMS ON，从 #9 的 state 重启（A 路） | 与 #9 的后 12 条比 |

每一对的**时段与被测变量都与已验收的那一轮完全一致**，所以新旧结果可以逐项对照，
既拿到可引用的绝对量，又能量化"BASEFLOW 修正改变了什么"。

## 3. 作业脚本：`simulations/run_gate.slurm`

一份脚本通吃：`sbatch run_gate.slurm <gate_dir> <kind>`。
32 MPI rank × 6 线程（整节点 192 core，因为 `max_usable_ntasks ≈ 31.41`），
cap 14 h。相对旧脚本新增三样：

1. **ARNO 守门（按 GWM 分支）**：见 §3a。
2. `INIT_STATE` 存在性预检（h4d 用得上）。
3. **baseflow 量级检查（按 GWM 分支）**：见 §4。

### 3a. 两道闸都必须按 GWM 分支，否则会误伤 GWM=TRUE

**GWM=TRUE 时这四个 baseflow 参数根本不参与产流。**
`runoff_GWM()`（`runoff.c:446-820`）通篇**没有 `cell->baseflow` 赋值、没有
`dt_baseflow`、也没用 `Dsmax * Ds / Ws` 那套公式**（第 600 行虽算了个 `Dsmax`
但不进产流）——baseflow 移交给 MODFLOW，`OUT_BASEFLOW` **恒为 0**，
自然线 GWM smoke（job 25984512）实测全部 2,188,551 个格点确认。

所以：

| 闸 | GWM FALSE | GWM TRUE |
|---|---|---|
| `BASEFLOW ARNO` | **拒跑** | **放行**，只打一条 `NOTE: inert` |
| baseflow 量级 | 占比须在 0.20–0.70 | **改判"必须恰好为 0"**——非零说明移交没发生 |

第一版两道闸都没分支，会**拒跑所有 GWM=TRUE 配置**，而且量级检查会
**把每一个 GWM=TRUE 运行判失败**（baseflow 本来就是 0）。已修正并双向测试通过。
GWM 选项缺省时按 `FALSE` 处理（`initialize_options.c:62`）。

**这条与生产直接相关**：负责人已定 H 生产两个 GWM 模式都跑。

## 4. 新增的标准检查：baseflow 占比

`scripts/check_baseflow_fraction.py`，跑完自动执行：

```
GWM FALSE，≥6 条记录：  占比应在 0.20 – 0.70
GWM FALSE，单月：       占比应在 0.20 – 0.90
GWM TRUE：              baseflow 必须恰好为 0（移交 MODFLOW）
```

**判据的校准依据（2026-08-26，不是拍脑袋）**：自然线在他们修完 BASEFLOW 之后
跑的 `bfsmoke`（全球 1979 全年、14 类 bundle、`NIJSSEN2001`）给出：

| 月 | 1 | 2–12 | 全年合计 |
|---|---|---|---|
| 占比 | **0.8294** | 0.40–0.51 | **0.5293** |

**1 月是冷启动首月**，初始土壤水集中排放，baseflow 约为其他月份的 4.5 倍——
与 H3 记录的"冷启动 1 月灌溉伪信号"同族。H1 重跑（Anunna，1979-01）实测
**0.8291**，与该参照三位小数吻合。

第一版判据把为全年校准的 0.20–0.70 直接套到单月上，**误判了一个完全正常的
冷启动 1 月**。已按上表分档，并在输出里打印逐记录占比供人工核查。

**为什么加这条**：BASEFLOW 这个错误横跨 6 次全球运行、约 6,000 SBU，
**没有任何一条判据抓到**——因为 H 阶梯的判据全是"两臂差分"或"守恒残差"，
两臂用同一个错设置时它们照样全过。`OUT_BASEFLOW` 一直在输出表里，
从来没人看过它的量级。这是差分判据的结构性盲区，必须用**绝对量级合理性**
补上。ARNO 那一轮实测 0.0785%，会被这条判据当场拦下。

## 5. 成本

| gate | 作业数 | 单个墙钟 | SBU |
|---|---|---|---|
| H1 | 2 × 1 月 | ~35 min | ~336 |
| H2 | 2 × 1 月 | ~36 min | ~346 |
| H3 单月 | 2 × 1 月 | ~36 min | ~350 |
| H3 全年 | 2 × 1 年 | ~2.2 h | ~1,270 |
| H4 | 5 个模拟年 | 4 h + 4 h + 2.2 h | ~3,200 |
| **合计** | **11** | | **约 5,500 SBU** |

余额 639,207 SBU（H4 重跑②的约 2,300 尚未结算），占比不到 1%。

## 6. 提交顺序

H1/H2/H3 的六个单月/全年作业**互不依赖，可并行**（受节点数限制，实际会排队）。
H4 的三个有依赖：h4d 等 h4e。

```bash
cd /projects/0/prjs2087/vic/simulations
sbatch run_gate.slurm h1r h1r      ; sbatch run_gate.slurm h1r h1rctl
sbatch run_gate.slurm h2r h2r      ; sbatch run_gate.slurm h2r h2rctl
sbatch run_gate.slurm h3r h3r      ; sbatch run_gate.slurm h3r h3rctl
sbatch run_gate.slurm h3r h3ryr    ; sbatch run_gate.slurm h3r h3ryrctl
E=$(sbatch --parsable run_gate.slurm h4r h4e)
sbatch run_gate.slurm h4r h4ectl
sbatch --dependency=afterok:$E run_gate.slurm h4r h4d
```

建议**先跑一对单月的（h1r + h1rctl）**确认 baseflow 占比回到正常区间，
再放其余九个——否则若还有别的配置问题，会一次性浪费 5,500 SBU。

## 7. 验收

各 gate 沿用原验收脚本与判据（`accept_h1.py` / `accept_h2.py` / `accept_h3.py`
/ `accept_h3yr.py` / `accept_h4r.py`），另加两条**本轮特有**的：

1. **baseflow 占比**在 0.20–0.70（每个作业自动检查）；
2. **与旧结果对照**：同一 gate 的新旧输出相减，量化 BASEFLOW 修正的影响。
   预期方向：baseflow 大幅上升 → 河道流量上升 → 地表可用水上升 →
   取水与灌溉满足率上升。**H3 那个 18.2% 的满足率预计明显抬高**，
   这正是重跑要拿的数。

## 8. 上一轮（H4 重跑②）的处置

`26052299`（h4e）/ `26052300`（h4ectl）跑在 `BASEFLOW ARNO` 上，
**科学产出作废，但保留**：它们完成了 `lu_apply` 死区修复的跨年际切换验收
（h4ectl exit=0、24 条月记录、零告警，见
[修复文档](HumanImpact_luapply死区修复_20260826.md) §6），
并作为"错误 baseflow"的对照留档。
`26052302`（h4d）在未启动时取消，未产生费用。
它们用的配置留档为 `h4r/global_h4*.txt.baseflow_arno`。
