# Gate H1 验收 — WATERUSE（local + remote withdrawal）全球 smoke

> 日期：2026-08-24　　Snellius job `26006279`（前三次失败见 §5）
> 配置：`/projects/0/prjs2087/vic/simulations/h1/global_h1.txt`
> 作业：`run_h1.slurm`　　分析：`scripts/accept_h1.py` →
> `simulations/h1/accept_h1_report.json`
> 二进制：`VIC-f2f2dbde`（sha256 `7f208ca5…defee18`）
> 时段：1979-01-01…31，全球 5′，32 MPI rank
> **对照组**：Gate E6 smoke `e6_smoke.1979-01.nc`（同时段、同 14 类自然
> bundle、同物理设置；唯一实质差异是本次开启 water-use 栈并换用其所需的
> water-use-aware decomposition）

## 结论：**通过**

> ⚠️ **2026-08-26：本次运行的 `BASEFLOW` 设成了 `ARNO`，应为 `NIJSSEN2001`**——
> 土壤 bundle 把 Nijssen2001 的 d1–d4 存在 ARNO 的变量名下，写 ARNO 会跳过转换，
> 实测 baseflow 只占产流的 0.0785%。**差分与守恒类结论仍然成立，绝对量不可引用**，
> 逐条见 [`HumanImpact_BASEFLOW配置错误_20260826.md`](HumanImpact_BASEFLOW配置错误_20260826.md) §4。

| 项 | 结果 | 判据 |
|---|---|---|
| 退出码 / 运行时长 | **0** / 34 min 35 s | — |
| `[ERROR]` | **0** | 必须 0 |
| 活动格点 NaN（EE/WE/DEMAND/WITHDRAWN/CONSUMED/DISCHARGE） | **全 0** | 必须 0 |
| 三个静默告警签名 | **全 0** | 必须 0，见 §2 |
| 能量误差 EE | **A 线通过**（B 线跨越但与对照组逐位相同，见 §3） | A |
| 水量误差 WE | 与对照组**逐位相同** | 不劣于对照 |
| 部门水预算 | **0 违例** | §4 |
| 取水分量闭合 | **精确闭合** | §4 |
| 全局回流闭合 | 相对残差 **1.7e-10** | §4 |
| **remote withdrawal 实际发生** | **17.25% 的取水量，193,310 格点** | §4，H1 的核心目的 |
| **GWM=TRUE 臂闭环** | **净效应转负（−0.055 m³/s，max=0.00），机制证实** | §5b |

## 1. 部门激活与配置完全一致

VIC 的部门枚举顺序是 `MUNICIPAL, ENERGY, MANUFACTURING, LIVESTOCK, IRRIGATION`
（`plugin_def.h:244-248`）——**不是**配置里 forcing 的书写顺序，输出的
`wu_class` 维必须按此解读。

| 部门 | SURF | GW | REM | DAM | 期望 |
|---|---|---|---|---|---|
| MUNICIPAL | 125,829.7 | 106,935.5 | 29,250.7 | 0 | 挂载 domestic ✓ |
| ENERGY | 0 | 0 | 0 | 0 | **未挂载**（industrial 已并入 MAN）✓ |
| MANUFACTURING | 293,003.1 | 311,648.5 | 144,025.2 | 0 | 挂载 industrial ✓ |
| LIVESTOCK | 32,509.6 | 0 | 8,109.4 | 0 | 挂载 livestock ✓ |
| IRRIGATION | 0 | 0 | 0 | 0 | `IRRIGATION FALSE` ✓ |
| DAM 列 | 全 0 | | | | `DAMS FALSE` ✓ |

三个挂载部门全部非零、两个未挂载部门全部为零——**部门映射与开关状态得到实证**，
不是靠读配置推断。

## 2. 三个静默告警签名（warning 不是 error，不扫就被吞掉）

`No receiving cells were found` = 0、`wu_set_routing_order made no progress` = 0、
`WU remote withdrawal skipped` = 0。第一项为 0 直接证明 H0 §F 的 decomposition
判定成立：wateruse-aware 分解下没有任何 receiving 链接因跨 rank 被丢弃。

## 3. 能量 / 水量误差 —— 与对照组逐位相同

|  | EE mean | EE p99 | EE max | EE frac>1 W/m² | WE mean | WE max | WE n>1e-6 |
|---|---|---|---|---|---|---|---|
| H1 | 0.10798 | 2.0400 | 8.355 | 3.6928% | 4.595e-5 | 0.05792 | 105,028 |
| E6（对照） | 0.10798 | 2.0400 | 8.355 | 3.6928% | 4.595e-5 | 0.05792 | 105,028 |

- **A 线（正式验收）通过**：mean 0.108 < 0.5、p99 2.04 < 5、>1 W/m² 面积
  3.69% < 5%、NaN = 0。
- **B 线（警戒线）跨越**：mean > 0.1、p99 > 2、面积 > 2%。按既定规则跨 B 触发
  人工复核而非判失败。**复核结论：与对照组逐位相同，因此这是既有的陆面基线特征，
  不是 water-use 引入的回归**，无需处置。

## 4. 水预算闭合

**部门级不等式，0 违例**（2,047,759 个有需求的格点）：
`withdrawn ≤ demand`、`consumed ≤ withdrawn`、无负值。

**取水分量闭合（一个易错点）**：
`SURF + GW + REM + DAM = OUT_WITHDRAWN` **精确成立**。
注意 `WI_TREM` 与 `WI_REM` 数值近乎相同（如 MUNICIPAL 29250.747232 vs
29250.747238），它是同一笔远程取水的**镜像记账**，**不可与 REM 一起求和**——
误加会得到 17.25% 的虚假不闭合（恰好等于 REM 占比）。

**全局回流闭合**：
```
withdrawn 1,051,311.813   consumed 175,291.594   returned 876,020.218
R − (W − C) = −1.79e-4      相对残差 1.7e-10（机器精度）
消耗率 C/W = 16.67%
```

**remote withdrawal 实证生效**：`WI_REM` 合计 181,385.4，占全部取水的
**17.25%**，分布在 **193,310** 个格点。这是 `REMOTE_WITHDRAWAL TRUE`
真正起作用的直接证据（该选项默认 FALSE，见 §5）。

## 5. 与对照组的水文差异，以及一个需要在 GWM=TRUE 臂复核的现象

河道流量（`OUT_DISCHARGE`）与 E6 对照：
- 发生变化的格点：**2,011,146 / 2,188,551 = 91.9%**
- mean **+0.217 m³/s**，min −45.77，max +634.92

**净效应为正**（全球加总 +474,180 m³/s），与参照 smoke 的 −0.019 m³/s 反号。
机制解释：本次是 `GWM FALSE`，此模式下地下水取水由
`calculate_availability_local`（`wu_run_local.c:96-137`）从**最深土壤层**支取，
而未消耗的 83.3% 经回流进入河道 —— 等于把水从土柱搬进河网，河道净增。
本次 GW 取水合计 418,584（占取水量 39.8%），量级与之相符。参照 smoke 是
`GWM TRUE`，地下水不从土柱支取，故净效应为负。

**这不是失败项**，但**必须在 H1 的 GWM=TRUE 臂复核**：若该臂净效应转负、
且量级与参照 smoke 一致，则本条得到闭环确认。

### 5b. GWM=TRUE 臂 —— 闭环完成，机制假设被证实（2026-08-24 补）

对照组问题：拿 GWM=TRUE 结果去比 E6 会**同时混入 GWM 模式与 water-use 两个变量**。
既有的 `global_gwmsmoke.txt` 也不能用——它是 `LAI_SRC FROM_VEGHIST`，与本线的
`FROM_VEGPARAM` 差一个植被源。故本臂跑**成对**两个作业：

- `26007299`　`global_h1gwm.txt`　　　GWM TRUE + water-use 全开（32min33s，exit 0）
- `26007300`　`global_h1gwmctl.txt`　GWM TRUE + `WATERUSE FALSE`（30min21s，exit 0）

两者仅差 water-use 一件事，相减即该模式下 water-use 的净效应。

**结果：净效应转负，且比预期更干净。**

| | GWM=FALSE 臂（vs E6） | **GWM=TRUE 臂（vs 自身对照）** |
|---|---|---|
| 变化格点 | 91.9% | 58.2% |
| mean | **+0.217 m³/s** | **−0.055 m³/s** |
| **max** | +634.92 | **0.00** |
| min | −45.77 | −53.79 |
| 全球净 | **+474,180 m³/s** | **−120,424 m³/s** |

`max = 0.00` 是决定性的：**GWM=TRUE 下 water-use 在任何一个格点都不会增加河道流量**，
全部变化都是减少。water-use 在此模式下是纯粹的汇。

**机制得到直接证实**（不是推断）：

| | GW 取水 | baseflow |
|---|---|---|
| GWM=FALSE + wu | **418,584** | 26,071 |
| GWM=TRUE + wu | **0.0** | **0.000** |
| GWM=TRUE 对照 | — | **0.000** |
| E6 | — | 26,149 |

GWM=TRUE 下地下水取水分量**恰好为 0**，即"从最深土壤层支取、经回流进入河道"
这条通路被完全切断——正是 §5 提出的机制。baseflow 在两个 GWM=TRUE 作业里
都恒为 0，与 GWM 的设计一致。

**EE/WE 在本臂是 `array_equal` 意义上的逐元素相同**（比 GWM=FALSE 臂的"数字相同"
更强）：`OUT_ENERGY_ERROR` 与 `OUT_WATER_ERROR` 在 water-use 开与关之间**完全相等**。
water-use 不触碰守恒闭合，这一结论在两种 GWM 模式下都成立。

**部门预算在本臂同样 0 违例**，全局回流残差 +5.7e-5（相对 1.1e-10）。

### 5c. 一个必须随结果一起传递的定量事实：需求满足率

| | demand | withdrawn | 满足率 | consumed | returned |
|---|---|---|---|---|---|
| GWM=FALSE | 1,297,100.5 | 1,051,311.8 | **81.1%** | 175,291.6 | 876,020.2 |
| GWM=TRUE | 1,297,100.5 | 498,410.7 | **38.4%** | 85,887.2 | 412,523.4 |

需求相同（同一套 forcing），但 GWM=TRUE 下只能满足 38.4%——地下水源不可用、
且河道无 baseflow，地表可取水量同步下降（SURF 451,342 → 367,482，
REM 181,385 → 130,929）。

**这不代表 GWM=TRUE 配置有问题，但它不是耦合态的取水量。** 真实耦合环里
MODFLOW 经 `ROUTING_FORCE` 回灌 baseflow，河道水量远高于此。这正是生产准备
计划里"三个平衡态"那条的定量体现：
GWM=FALSE ≠ GWM=TRUE 单机 ≠ 完整耦合。**任何引用 H1 取水量的分析都必须注明
它取自哪一种模式。**

## 6. 四次提交才跑通 —— 三个不同层次的真实问题（无一重复）

| # | 失败 | 根因 | 沉淀 |
|---|---|---|---|
| 1 | 19 s，`OUTPUT_FORCE is not a valid option` | `OUTPUT_FORCE` / `ATMOS_STEPS_PER_DAY` 是 image driver 里**仅为报错而存在**的 classic-driver 关键字，写任何值都被拒 | 「全量显式」约定的**唯一两个例外**，已在配置内注明源码行号 |
| 2 | 21 s，`QUICK_FLUX=TRUE cannot have IMPLICIT=TRUE or EXP_TRANS=TRUE` | 解析 `FROZEN_SOIL FALSE` 有**副作用**，强制 `IMPLICIT=EXP_TRANS=FALSE`（`get_global_param.c:127-138`）。E6 从不写这两行故为 FALSE；按 `initialize_options.c` 字面默认值写 TRUE 且**位置在其后**，覆盖了副作用 | **字面默认值 ≠ 有效默认值，且依赖行序**。已扫出全部 6 处跨选项副作用 |
| 3 | 12 min，exit 137 | `RESULT_DIR` 子目录不存在。真正的错误在**各 rank 日志**里而非主日志；VIC 在**初始化阶段**建输出文件，而 water-use 初始化本身约 12 min，故本该秒败的错误拖到 38 核时才暴露 | 作业脚本加入开跑前目录创建 + 可写性探针（自动从配置读路径） |

另查明 VIC 两个路径选项**处理不对称**，易长期踩：
`RESULT_DIR` 由 `vic_init_output.c:243` 以 `"%s/%s…"` 自插分隔符 → 必须是已存在
目录且**不要**尾斜杠；`LOG_DIR` 由 `get_logname()`（`vic_log.c:124`）当**前缀**
直接拼接 → **必须带尾斜杠**，否则日志变成 `…/log_gwmfalsevic.log`。

三次失败合计约 40 核时 + 38 核时，代价可接受，且每次都暴露了一个会在后续
H2–H5 反复出现的真实契约问题。

## 7. 遗留项

1. ~~**GWM=TRUE 臂**：复核 §5 的净流量正负号~~ **已完成，见 §5b：净效应转负、
   GW 取水恰为 0、机制证实。H1 两臂均通过。**
2. 按设计跑整年看季节性（可选，非 H2 的前置）。
3. `NONRENEWABLE_WITHDRAWAL` 分支仍未测（参照 smoke 的遗留项 4，本次保持 FALSE）。
4. 下一级 **H2**：只切 16 类 bundle + 月度管理植被 + 动态 crop Cv，
   数据前置（fcanopy floor）已于同日完成。
