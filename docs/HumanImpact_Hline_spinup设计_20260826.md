# H 线 spin-up 设计 — 16 类 static Cv，三轮十年 + 一年 DAMS 过渡段

> 日期：2026-08-26
> 负责人决定：2026-08-26。**三轮十年用 16 类 bundle 的 static Cv、natural 配置**；
> **末尾追加一年开 DAMS 的过渡段**。
> 配置：`simulations/hspin/global_hspin_{c1,c2,c3,trans}.txt`
> 生成器：`scripts/make_hspin_configs.py`（四份配置一次生成，带 12 项自检）
> 作业：`simulations/hspin/run_hspin.slurm`、`conv_hspin.slurm`
> 工具：`vic_parameter/tools/seed_dam_state.py`
> 收敛评估：`scripts/hspin_converge.py`
> 二进制：`VIC-0ff3e996`（sha256 `78dfb834…`）
> 状态：**已就绪，未提交**

## 0. 为什么 H 线必须自己 spin-up

16 类 state 的 `veg_class` 维是 16，自然线是 14，**任何自然线末态都无法 restore
到这里**。自然线那三轮（`archive/spinup_states_natural/`）对 H 线一点用都没有。

## 1. 四段的总体安排

| 段 | 配置 | 时段 | 起点 | 插件 | 分解 | rank |
|---|---|---|---|---|---|---|
| cycle 1 | `global_hspin_c1.txt` | 1979-01-01…1988-12-31 | **冷启动** | 全关 | groups256 | 192 |
| cycle 2 | `global_hspin_c2.txt` | 同上 | cycle1 末态 | 全关 | groups256 | 192 |
| cycle 3 | `global_hspin_c3.txt` | 同上 | cycle2 末态 | 全关 | groups256 | 192 |
| **trans** | `global_hspin_trans.txt` | **1989 全年** | **cycle3 末态（补种坝状态）** | **仅 DAMS** | **v1.1.0** | 32 |

三轮各写一份 1989-01-01 的 state；过渡段写一份 1990-01-01 的 state，
**那份才是 H 生产线的起点**。

## 2. 三轮十年：与自然线同纪律，只换底座

配置**不是**从自然线的 spin-up 配置派生，而是从 `simulations/h4r/global_h4e.txt`
派生——因为自然线那份大量依赖默认值，而 H 线的规矩是**所有 VIC 选项写全、
默认值也显式写出并标 `# default`**，便于负责人逐项查验。被禁插件的
**路径类**选项一律注释掉（写实值会触发路径校验）。

相对 h4e 的改动：

| 项 | h4e | hspin cycle |
|---|---|---|
| 时段 | 2003–2004 | **1979-01-01…1988-12-31** |
| `STATEYEAR` | 2004 | **1989** |
| `LANDUSE_FORCE` | TRUE（动态 Cv） | **FALSE —— static Cv，无年际切换** |
| `WATERUSE` / `IRRIGATION` / `DAMS` | TRUE | **FALSE**（参数路径全部注释） |
| `REMOTE_WITHDRAWAL` | TRUE | FALSE（WATERUSE 关时本就无效） |
| 分解 | wateruse+dams v1.1.0 | **routing groups256** |
| `OUTVAR` | 15 核心 + 插件变量 | **只留自然线那 15 个** |
| `PARAMETERS` | 16 类 bundle v3 | 同（不变） |
| `LAI/FCAN/ALB_SRC` | `FROM_VEGHIST` + 16 类月度管理植被 | 同（不变） |
| `ROUTING` / `ROUT_STEPS_PER_DAY` | TRUE / 24 | 同（不变） |

### 2a. 为什么分解用 groups256 而不是 v1.1.0

`wateruse-decomposition-constraint` 那条铁律（WATERUSE run 必须用
wateruse-aware 分解）**只约束开了 WATERUSE 的运行**。三轮 spin-up 里
WATERUSE 与 DAMS 都关着，**没有任何跨 rank 的取水链接或坝服务链接可丢**。
而 v1.1.0 的 `max_usable_ntasks` 只有 **31.41**，用它会把一轮从约 19 小时
拖成好几天。groups256 允许 192 rank 整节点，与自然线三轮同规格。

## 3. 过渡段：为什么必须有，以及为什么它不能直接接上

### 3a. 为什么必须有

Gate H4 的结论（[`HumanImpact_H4_DAMS验收_20260825.md`](HumanImpact_H4_DAMS验收_20260825.md) §2、§8）：

- 全球坝的激活写在 `if (dmy[current].month == dam_var->op_month)` 内
  （`dam_register.c:349-353`）；
- `op_month` 只由 `dam_register_operation_start()` 赋值，而它只在**年变更**
  时被调（`dam_register.c:344-348`），初值是 `NODATA_DAM = -1`；
- 于是**一次不跨年的冷启动，全球坝一步都不会动**——H4 首轮 6,294 座全球坝
  整年 storage 逐位不变，就是这么来的。

所以若生产直接从"natural spin-up 末态"起跑，**生产的第一年就是坝的空转年**。
过渡段就是把这一年提前付掉。

### 3b. 为什么不能直接 restore

`plugin_restore()` 只要 `DAMS` 为真就调 `dam_restore()`（`plugin_setup.c:260`），
而 `dam_restore()` 用 `nc_inq_varid` + `check_nc_status` 逐个取坝状态变量
（`dam_state.c:373-376`）——**缺一个就报错退出**。三轮 spin-up 是 DAMS 关着跑的，
末态里**一个坝变量都没有**（实测一份 DAMS 开着写出的 state 含 13 个）：

| 变量 | 维度 |
|---|---|
| `STATE_DAM_ACTIVE` / `OP_MONTH` / `STORAGE` / `TOTAL_INFLOW` / `TOTAL_DEMAND` / `TOTAL_EFR` / `REGISTER_STEPS` / `MONTHS_RUNNING` | `(dam_class)` |
| `STATE_DAM_HISTORY_INFLOW` / `HISTORY_DEMAND` / `HISTORY_EFR` | `(dam_class, dam_hist=60)` |
| `STATE_DAM_OP_RELEASE` / `OP_STORAGE` | `(dam_class, dam_month=12)` |

全部 `float64`；`dam_class` = 坝记录数（v2 下 7,925），`dam_hist` =
`MONTHS_PER_YEAR × DAM_HIST_YEARS` = 60。

### 3c. 补种：`tools/seed_dam_state.py`

把 cycle3 末态复制一份，补上这 13 个变量，取值**与冷启动完全一致**
（`dam_populate.c:45-49` + `dam_init_library.c:34-61`）：

```
storage        = capacity × DAM_ALPHA (0.85)
op_month       = NODATA_DAM = -1
active         = 0
其余（三个 totals、register_steps、months_running、三个 history、
      op_release、op_storage）= 0
```

**索引约定**：`dam_restore` 读一个长度 `NDAMTYPES` 的平坦缓冲，再经
`dam_con_map[i].didx[j]` 落到格点，`j` 就是**参数文件里的坝记录序号**。
所以补种数组的第 j 个元素必须对应 `DAMS_PARAMETERS` 的第 j 条记录。
工具会拒绝同格双坝的参数文件（必须用合并后的 v2，见
[`HumanImpact_Dam参数v2_双坝格点合并_20260825.md`](HumanImpact_Dam参数v2_双坝格点合并_20260825.md)），
并在写完后重新读盘自检 storage / op_month / months_running 三项。

产物：`/scratch-shared/sliu/hspin/cycle3_state_damseed.19890101_00000.nc`
（原 `cycle3_state.19890101_00000.nc` 不动）。

### 3d. 过渡段跑起来会发生什么

`INIT_STATE` 为真时，`current == 0` 那一支会同时置 `new_month` 与 `new_year`
（`dam_register.c:331-340`）：

1. 首步就调 `dam_register_operation_start()`。此时历史全零 →
   `inflow_avg = 0` → 没有月份满足 `inflow[month] > inflow_avg` →
   `month_max` 落到 **1 月** → 所有全球坝 1989 年 1 月即激活；
2. 但 `years_running = months_running / 12 = 0`，而 `array_average()` 在
   `repetitions == 0` 时**显式返回 0.0**（`array_average.c:44-46`，不是 NaN），
   于是 `dam_register_operation()` 算出的 `op_release` 恒为 **0** → 整个 1989 年出库只由
   `dam_corr_release()` 的库容偏差修正项驱动（`dam_operation.c:231-264`），
   即"把库存拉回 0.85×库容"；
3. 逐月 `dam_register_history()` 照常累积，到 1989 年底
   **`months_running = 12`、`history_inflow` 是真实的一年入流**；
4. 生产运行从 `trans_state.19900101` 起跑，它自己的首步（同样 `INIT_STATE`）
   便用这一年真实历史算出 `op_month` 与非零 `op_release`——**生产第一天起
   坝就按季节性调度运行**。

**第 4 点已有经验佐证（2026-08-27 补）**：Gate H4 重跑的 2004 走的正是
非退化分支（2003 累积 11 个月 → 跨年时推到 12 → `years_running = 1`），
实测首运行月**分散在全年**——2 月 1,349、11 月 713、1 月仅 169，
不是全球同步。这正是「由真实入流季节性导出」应有的形态。
→ [`HumanImpact_H4_DAMS重跑验收_20260827.md`](HumanImpact_H4_DAMS重跑验收_20260827.md) §2

**引用禁令**：**1989 过渡段的库容轨迹不可单独引用为水库运行结果。**
该年 `op_release` 恒为 0（上文第 2 点），出库纯由「把库存拉回 0.85×库容」的
修正项驱动，不反映任何调度决策。过渡段的作用是**积累一年入流历史**，
不是产出有意义的水库轨迹。

### 3e. 已知局限（必须写下来，避免以后重新发现）

**过渡段只开 DAMS，WATERUSE 是关的**，因此
`dam_register_demand()` 从不被调（`dam_register.c:360-362`），
`history_demand` 全年保持 **0**。生产运行首步据此算出的调度计划是
**纯入流驱动、不含需求项**的；需求历史要到生产第一年才建起来。

要消除这一项，过渡段就得同时开 WATERUSE 与 IRRIGATION——但那样
`irr_restore()`（`plugin_setup.c:263`）也会因为 cycle3 末态里没有
`STATE_IRR_*` 而报错，补种范围要从 13 个坝变量扩到灌溉状态，
本轮不做。

## 4. 另一条更省事的路（本轮未采用，记下备查）

**三轮 spin-up 直接开 DAMS**，则完全不需要补种：cycle1 是冷启动但跑
1979–1988，中间**跨 9 次年变更**，全球坝从 1980-01-01 起就带着 1979 的真实
历史正常运行；cycle2/3 restore 的末态自带坝变量。

而且这**不会污染 land-surface 的收敛**：WATERUSE 关时坝只改
`out_data[OUT_RUNOFF]`（`dam_run.c:87-89`）和 `rout_var.dt_discharge`
（`dam_run.c:114-116`），**没有任何回写土壤水或能量状态的路径**，
土壤/雪/能量的收敛与 natural 配置一致；变的只有 discharge/routing 状态与坝状态。

未采用的理由：负责人 2026-08-26 明确要"三轮 natural + 末尾一年过渡段"。
若改主意，改动量是每份 cycle 配置的一行（`DAMS FALSE` → `TRUE` 加上
参数路径解注释），并可省掉补种这一步。

## 5. 提交顺序

```bash
# 0) 三轮 + 两次收敛评估，一条依赖链
C1=$(sbatch --parsable run_hspin.slurm hspin_c1)
C2=$(sbatch --parsable --dependency=afterok:$C1 run_hspin.slurm hspin_c2)
V12=$(sbatch --parsable --dependency=afterok:$C2 conv_hspin.slurm 1 2)
C3=$(sbatch --parsable --dependency=afterok:$C2 run_hspin.slurm hspin_c3)
V23=$(sbatch --parsable --dependency=afterok:$C3 conv_hspin.slurm 2 3)

# 1) 三轮跑完后补种坝状态（登录节点，约几分钟）
python tools/seed_dam_state.py \
    /scratch-shared/sliu/hspin/cycle3_state.19890101_00000.nc \
    /scratch-shared/sliu/hspin/cycle3_state_damseed.19890101_00000.nc \
    /projects/0/prjs2087/vic/data/dams/T3_extended_v2/dam_params_5min_T3_extended_v2.nc

# 2) 过渡段
sbatch run_hspin.slurm hspin_trans
```

过渡段**不挂依赖**，因为中间要人工补种一步。

## 6. 成本与墙钟

| 段 | rank | 单段墙钟（按自然线实测外推） | SBU |
|---|---|---|---|
| cycle 1–3 | 192 | 各约 19 h | 约 **11,000–12,000** 合计 |
| 两次收敛评估 | 1×24 | 各约 8 min | 可忽略 |
| trans（1 年，32 rank） | 192 core | 约 2.2 h | 约 **660** |
| **合计** | | **串行约 2.6 天** | **约 12,000–13,000** |

自然线三轮实测 10,900 SBU（c2 18 h 44 m、c3 19 h 26 m）；16 类比 14 类多两个
瓦片类，按此外推略高。余额 639,207 SBU，占比约 2%。

## 7. 验收判据

**三轮收敛**沿用自然线 E3/spin-up 的方法（`hspin_converge.py`，即
`spinup_converge.py` 换 16 类 bundle 与 hspin 路径）：逐层土壤水、逐节点温度、
SWE（用 p99，mean 有 E3 记录过的离散跳变陷阱）、分流域总柱水，看
**Δ23/Δ12 的衰减比**。自然线停轮时最慢的西西伯利亚是 0.12%，可作参照。

**过渡段**另加：

| 判据 | 要求 |
|---|---|
| 退出码 / `[ERROR]` | 0 / 0 |
| 活动格点 NaN | 0 |
| `months_running` 末态 | **= 12**（读 `trans_state.19900101`） |
| `history_inflow` 末态 | 12 个月**全部非零**（至少在有入流的坝上） |
| 库容边界 | `0 ≤ storage ≤ capacity` 0 违例 |
| 出库 | `release ≥ 0` 0 违例 |
| 坝量泄漏 | 非该类型坝格点上 10 个坝变量恒 0 |
| 1 月即激活 | `OUT_GDAM_INFLOW` 1 月起非零（验证 §3d 第 1 条） |
| `history_demand` | **全 0**（预期如此，见 §3e，写进验收而非当缺陷） |

## 8. 与生产的衔接

生产配置的 `INIT_STATE` 指向
`/scratch-shared/sliu/hspin/trans_state.19900101_00000.nc`（须先促升到
`archive/` 并做 md5 校验，scratch 14 天清除）。

**state 的日期不限制生产的起始年**：`INIT_STATE` 只恢复状态量，VIC
**不校验 state 的日期**——自然线 E3 的 cycle 2 就是拿 1989 的末态回到 1979
重跑的（见 `runs/2026-08.md` 的 `20260819-snel-e3cyc2` 行）。所以生产要从
1979、2003 还是别的年份起跑，都可以直接用这份 1990 的末态，
时段安排不必因此重排。

唯一需要留意的是**坝的建成年**：`dam_register.c:351` 用
`dmy[current].year >= dam_con->year` 判断坝是否已建成。过渡段跑的是 1989，
因此攒下的入流历史只覆盖 1989 年已建成的那批坝（v2 参数下
`year <= 1989` 的部分）；1989 年后才建成的坝在生产运行里首次跨年时才会
拿到自己的 `op_month`，属预期行为，不是缺陷。
