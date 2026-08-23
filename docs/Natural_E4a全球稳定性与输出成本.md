# Natural Gate E4a：全球稳定性与输出配置成本

> 日期：2026-08-20
> 站点：Snellius
> 源码：`wur-wsg/VIC` `dd2a2ebe`（诊断基线）→ `1b0597b9`（错误打印器 NULL-deref 修复，
> 分支 `fix-surf-eb-errorprint-canoplayerbnd`，从 `dd2a2ebe` 分出，clean）
> 参数：`vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v1.nc`
> 域：`vic_global_5min_domain_nogl.nc`，**2,188,551 active cells**（全球，E2 的 8.9×）
> 方案：legacy-fast（`QUICK_FLUX TRUE`/`QUICK_SOLVE FALSE`/`NODES 3`），
> `FULL_ENERGY`+`CLOSE_ENERGY`+**`TFALLBACK FALSE`**，`FROZEN_SOIL FALSE`，
> `SNOW_BAND TRUE`，static vegetation（`FROM_VEGPARAM`），冷启动，无插件，日步长。
> 状态：**全球 1 个月 smoke 通过；修复错误打印器后全球 1 年跑通（`1b0597b9`）。
> 全年仅 1 个格点地表能量平衡不收敛，已定位并归因。** 只覆盖 land-surface，
> 无 routing、无 MODFLOW、static vegetation。

E4a 是 E1（5 格点）→ E2（7 流域）之后唯一没验证过的量级跳跃：全球。它暴露了一个
只在全年、初冬、单个高纬格点才触发的失败——起初表现为 segfault，定位后发现是
**一次真实的雨夹雪/复冻事件在日步长下把雪包积分推成负 SWE，导致能量平衡无解，
外加错误打印器自身的一个 NULL-deref bug 把"本该受控报告"变成了崩溃。**

## 1. 运行矩阵

| 运行 | job | 二进制 | 结果 |
|---|---|---|---|
| smoke（1 月，月/13 变量，192c） | 25837380 | dd2a2ebe | ok，稳定性通过（§2） |
| yearA r1（全年，月/13，192c） | 25845699 | dd2a2ebe | SIGSEGV @ ts320 / 17-Nov |
| yearA r2（重跑，192c） | 25852358 | dd2a2ebe | **同点 SIGSEGV**，确定性 |
| build 1b0597b9 | — | — | 修复 NULL-deref，clean 构建 |
| yearAfix（全年，月/13，72c，`TFALLBACK` 仍 FALSE） | 25857032 | **1b0597b9** | **跑完全年，无崩溃**；仅 1 格点不收敛 |
| config B（日/31 变量） | — | — | 按负责人决定推迟 |

## 2. 已确定：全球稳定（smoke，1 个月）与全年可完成（修复后）

- 1 个月 smoke：exit 0，**0 `[ERROR]`**、**0 NaN/Inf**（2,188,551 格点全变量扫描）、
  `TFALLBACK FALSE` 未触发、面积加权 \|WE\| 均值 4.3e−5 mm。能量误差与 E2 同量级
  （均值 0.090、p99 1.93、max 8.35；>0.1 占 10.7%、>1 占 3.06%），完全由已知的
  **冠层-积雪结构残差**主导（随 overstory 单调缩放，见 E1/E2 文档），非新问题。
- 修复后全年 `yearAfix`：**跑通到 12-31，无崩溃**，全球一年仅 **1** 个格点不收敛。

### 2.1 [WARN] 真相（更正 E2/E3）
smoke/config A 各有 590,387 条 `[WARN]`，全部两类且既有、均在 timestep 0 一次性打出：
`fcanopy<min` 钳制（随格点数线性放大，E2/E3 各有数万条）与 1 条 `NODES` 多趟解析
catch-all（`NODES 3` 实际在 `get_global_param.c:76` 生效）。**"E1–E3 零 WARN"不属实；
可用判据是"无新增 WARN 类别"，E4a 满足。**

**fcanopy 钳制普查（`scripts/fcanopy_census.py`）**：590,387 条**全部**是 **veg_class 13
（裸地/barren 类：全 12 月 LAI=fcanopy=0、overstory=0、无根）**，即每个含裸地瓦片的格点
在初始化时把该瓦片 fcanopy 从 0 钳到下限 1e-4，各报一次。覆盖 590,387 个格点（全球
active 的 27%），跨所有纬度。**纯装饰性，非数据问题、非 albedo**——是裸地瓦片没有冠层
的必然结果。若要消音，可在参数侧把裸地类 fcanopy 直接给成 1e-4，或提高 `LOG_LVL`。

## 3. 已确定：全年 segfault 的双重根因，已修复

`dd2a2ebe` 下 config A 两次都在**完全相同的 timestep 320（1979-11-17）、rank 142**
崩溃，且**换节点复现**（fcn116→fcn85）→ 确定性软件问题。日志内 backtrace 直接定位：

```
error_print_surf_energy_bal()  calc_surf_energy_bal.c:1126   ← 段错误
error_calc_surf_energy_bal()   calc_surf_energy_bal.c:792
Caught signal 11 ... at address (nil)
```

两件事叠加：
1. **真实的地表能量平衡不收敛。** `root_brent`（`:303/424`）在一个格点解不出地表温度，
   `TFALLBACK FALSE` 下（`:334/457`）转入错误处理（`:341/463`）——这正是设计文档要
   `TFALLBACK FALSE` 暴露的"不收敛"。7 个代表流域从没碰到。
2. **错误打印器的 NULL-deref。** `error_print_surf_energy_bal:1126` 无条件解引用
   `*CanopLayerBnd`（carbon-only，未开 CARBON 时为 NULL）。前面 `*Wcr/*Wpwp/*depth/`
   `*resid_moist/*root`（`:1120–1125`）都正常打印，唯独 `:1126` 段错误。**本该"受控
   报告不收敛并继续/停止"变成了崩溃。**

**修复（`1b0597b9`）**：给该行加 `if (options.CARBON)` 守卫。不改任何计算结果，只让诊断
不再崩。已 push 到 `wur-wsg/VIC` 分支 `fix-surf-eb-errorprint-canoplayerbnd`，
Snellius 上按 SHA 构建（binary sha256 `6b0619ee…`，dirty=0）。**验证**：`yearAfix`
用修复二进制**跑完全年**，那个格点以受控诊断 + `CONTINUEONERROR` 继续，不再崩。

## 4. 已确定：唯一不收敛格点的位置与成因

全球一年仅 **1** 个格点触发（`CONTINUEONERROR` 下它的 `OUT_ENERGY_ERROR` 并不突出，
只有 5.1；靠诊断里打印的 soil 参数唯一反查定位）：

**位置：62.875°N, 149.375°W，band 高程 667 m —— 阿拉斯加内陆（阿拉斯加山脉北麓）。**
iveg=2（有植被），事件在 **11 月 15 日**。

诊断态：`Ts_old=−7.2°C`、`T1_old=−4.2°C`、饱和（`moist≈max_moist=0.447`）、
`ice0=0`（`FROZEN_SOIL FALSE`，饱和土在零下仍为液态）、**`snow_swq=−0.027`、
`snow_water=−0.0012`（负 SWE）**、`store_error=−1724`；伴随 `calc_atmos_energy_bal`
的 `root_brent` 在 [−60, +42] 宽区间"failed to bracket the root"。

该格点 11 月 WFDE5 强迫（实读）：

| 日 | 310 | 311 | 312 | 313 | 314 | 315 | 316 | 317 | 318 |
|---|---|---|---|---|---|---|---|---|---|
| Tair °C | 0.1 | 2.8 | 3.7 | 2.6 | 3.5 | 3.3 | −0.1 | −5.8 | −6.4 |
| prec mm/d | 40 | 31 | 16 | 20 | **52** | 33 | 14 | 0 | 14 |

**这是一次雨夹雪融雪 + 硬复冻事件**：310–315 日回暖到 +3.7°C 且大雨（40–52 mm/d，
落在雪面上），316 日起气温骤降到 −6~−9°C 复冻——恰好卡在失败日 15 号。

### 4.1 成因判定：forcing / parameter / 无解？

- **不是坏 forcing。** WFDE5 值物理上合理（阿拉斯加内陆 11 月的真实雨夹雪+复冻，
  不是坏点/极端值）。solver 拿到的 `Tair/wind/vp/psurf/短波/长波` 都在正常范围。
- **不是坏 parameter。** 该格点 soil 热参数（`Cs/kappa/depth/bubble/expt/dp`）、
  veg、雪带都正常，无异常值。
- **是数值/模型配置问题（主因）。** **日步长**（`MODEL_STEPS_PER_DAY=1`、
  `SNOW_STEPS_PER_DAY=1`）用一个 86400 s 的大步跨过刚性的融雪→复冻+雨上雪转换，
  雪包质量平衡**过冲成负 SWE**；再叠加 `FROZEN_SOIL FALSE`（饱和土在零下无相变潜热
  缓冲），使地表/大气能量平衡在宽温区内无根。**是真实但困难的强迫事件遇上日步长的
  刚性，不是无解，也不是数据错。** VIC 自带提示 "increase param.SURF_DT" 是同一征兆。

**常规解法**：`SNOW_STEPS_PER_DAY>1`（次日雪步）；或加大 `SURF_DT`；或开 `TFALLBACK`
（多数 VIC 生产配置如此）。发生率极低（全球一年 1 格点），但生产 41 年会反复遇到
类似的高纬雨夹雪格点。

### 4.2 两条路线的实测结论与最终决定（2026-08-22）

两个候选都做了 smoke：

| 选项 | 配置 | 结果 |
|---|---|---|
| **Option 1** | `FROZEN_SOIL TRUE`（驱动自动置 `QUICK_FLUX FALSE`）、`NODES 10`、`EXP_TRANS TRUE`、`TFALLBACK FALSE`，阿拉斯加小域 8,370 格点（job 25952412） | **只推迟、未消除**：顺利越过 v1 的崩溃点 timestep 320（Nov-17）——该点在 frozen soil 下确实可解——但继续跑到 **step 355 时已累计 14 次非收敛**。结冰潜热平台把问题推迟到更深冬季，并未根除 |
| **Option 2** | `FROZEN_SOIL FALSE` + `TFALLBACK TRUE`（保持 legacy-fast） | **采纳为生产配置** |

**负责人决定（2026-08-22）：生产关闭 frozen soil，使用 `TFALLBACK TRUE`。**
实测证据支持该决定，且比预期更强：
1. **frozen soil 解决不了根本问题**——它把 Nov-15 那个格点救回来了，但深冬又出现 14 次
   非收敛（小域 8,370 格点内）。冷+饱和格点在日步长下的刚性是结构性的。
2. **成本高 50–200 倍**（实测：8.4k 格点/64 核 ≈ 10–36 s/step 且随冬季递增；
   46k/32 核 ≈ 2.5 min/step；924k/192 核 ≈ 4 min/step），全球 41 年不可承受。
3. 而 `TFALLBACK TRUE` 用回退温度吸收这些边缘格点，代价为零。

**推论**：`TFALLBACK TRUE` 下应当**统计并记录 fallback 触发的格点数与分布**（E4b 已列为
验收项）。若 fallback 面积占比过大，才需要回头考虑 `SNOW_STEPS_PER_DAY>1`。

**`NODES 7` 不可用**（避免重复踩）：`QUICK_FLUX FALSE` 时 `EXP_TRANS` 默认 TRUE，
`dp=4 m` 下 VIC 要求 `NODES >= 10`（否则顶部 50 cm 不足 3 节点），会在 init 阶段
`[ERROR]` 退出。要用 7 节点必须同时设 `EXP_TRANS FALSE`。

### 4.3 fcanopy 钳制普查与修正（2026-08-21/22）

590,387 条 `fcanopy<min` WARN **全部**来自 **veg_class 13（裸地/barren，全 12 月
LAI=fcanopy=0、overstory=0、无根）**：每个含裸地瓦片的格点在 init 时把该瓦片 fcanopy
从 0 钳到下限 1e-4，各报一次；覆盖 590,387 格点（全球 active 的 27.0%），跨所有纬度。
**纯装饰性，非 albedo、非数据缺陷。**（脚本：`scripts/fcanopy_census.py`）

**已修正**：参数 bundle 与 monthly veghist forcing 生成流程均把 fcanopy 下限设为 1e-4
（`generate_monthly_veghist.py` 的 `add_var` 与 climatology 两处）。该修正**行为中性**
——VIC 运行时本就把 0 钳成 1e-4，日/月等价性此前已验证 bitwise 一致——目的仅是消除
这批 WARN（约占全球一年日志量的 89%），从而**保留 `LOG_LVL` 不变、不牺牲其他 warning
的可见性**（负责人要求）。

### 4.4 参数 bundle v1 → v2（2026-08-22 核实）

Anunna 上存在更新的 bundle v2（2026-08-18，v1 为 08-13）。逐变量核实结论：

| 项 | 核实结果 |
|---|---|
| soil / root 科学值 | **完全未变**（同 `soil-v10` + `root-b-zeng2001`，逐值相同） |
| **活跃格点**所有科学场 | **max\|v1−v2\| = 0**（overstory、Cv、LAI、albedo、fcanopy、elev、soil 全部字段） |
| `overstory` inactive cells | v1 写成普通数值 **−15.0** 且**无任何 fill 标记**（count(−9999)=0、NaN=0）；v2 正确写 `−9999`（= 其 `_FillValue`），70,966,686 个 |
| `avg_T` fill | v1 `_FillValue` **缺失**、只有 `missing_value=−9999`，并带畸形属性 **`eulaVlliF_`**（`_FillValue` 字符反转，坐实写入 bug）；v2 已正确补 `_FillValue=−9999` |
| `Cv` fill | v1 无 `_FillValue`（raw inactive 为 netCDF 默认 `9.969e+36`）；v2 明确 `_FillValue=NaN` |
| `eulaVlliF_` 残留 | v2 中**仍残留**（avg_T、Cv），但已不影响读取 |

**结论：差异全部位于 inactive 格点与 metadata，VIC 只读 active cells，故 v1/v2 数值结果
应当一致**——这解释了 E1–E4a 用 v1 从未出问题。**但生产改用 v2**：v1 的 `overstory`
在 inactive 处是 `−15` 且无 fill 标记，任何按 `_FillValue`/NaN 掩膜的下游工具
（分析脚本、dynamic Cv、耦合层）都可能把 `−15` 当真实数据。

## 4.5 Gate E4b：生产配置全球全年验收（2026-08-22，**通过**）

用最终生产配置跑通全球 1979 全年（job 25955813，192 核，3 h 13 m，~927 SBU）：
legacy-fast + `FROZEN_SOIL FALSE` + **`TFALLBACK TRUE`** + monthly/13-var +
**bundle v2 + fcanopy floor** + 冷启动。

| 验收项 | 结果 | 判定 |
|---|---|---|
| `[ERROR]` | **0** | 通过 |
| NaN/Inf（全变量、2,188,551 格点） | **0** | 通过 |
| `[WARN]` | **231**（此前 590,387） | 通过；floor 生效 |
| 其中 TFALLBACK 回退 | **230 次/全球一年** | 通过；占比可忽略 |
| 面积加权 \|EE\| 均值 / p95 / p99 / max | **0.0502** / 0.366 / 0.973 / 12.5 | 通过（优于 E2 的 0.0765） |
| 面积占比 \|EE\|>0.1 / >1 W/m² | 9.73% / **0.92%** | 通过（E2 为 10.9% / 2.86%） |
| 面积加权 \|WE\| 均值 / max | 3.9e−5 / 0.241 mm | 通过 |
| 输出 / state 体积 | 1.26 GB/年 / 1.41 GB | — |
| 峰值内存 | 3.41 GB/task | — |

**冠层-积雪残差**依旧随 overstory 单调缩放（有雪：0.0004 → 0.085 → 0.301 → 0.485 →
0.708；无雪各档 ≤0.005），与 E1/E2/E4a 一致，是已知结构项，非本 gate 引入。

### 4.5.1 关键收获：日志 I/O 曾污染全部成本测量

fcanopy floor 把日志从 ~600 MB 降到近零后，**吞吐达到 7.47 模拟年/天、约
165 pe-hrs/模拟年**，且不再有此前 ~100× 的运行间波动。对照：同配置族在 floor 之前，
smoke 曾 331 s/step、yearAfix 需 3 h 26 m。**结论：之前所有"成本异常"都是 590k 条
WARN 经 srun 转发写单个 GPFS 文件造成的 I/O 竞争，而非物理成本。**

**41 年成本外推（基于干净实测）**：165 pe-hrs/yr × 41 × 1.5 SBU/core-hr ≈
**10,100 SBU，占预算 1.5%**。与 E3 原估（8–10k）吻合。存储：输出 ~52 GB（月/13 变量）
+ state 1.41 GB/次。

**Gate E4b 通过，land-surface 生产配置就此锁定。**

## 5. 已确定：成本是 ~E3 量级，此前的"预算警报"系误报

- **全球是可承受的。** `yearAfix`（72c）TIMING PROFILE：Init 526 s、Run 11838 s、
  Write 502 s、Force 285 s、Total 12366 s → **247 pe-hrs/模拟年**（72 核实测）。
- **计时被日志 I/O 污染。** `LOG_LVL=5` 编译进二进制，每步每 rank 都写 DEBUG 到单个
  srun 转发的 GPFS 文件；该开销落在 Run Time 内、随文件系统竞争在**同节点同配置下
  波动约 100×**（r1 192c 实测 ~3.6 s/step；smoke 192c 却 331 s/step）。去掉逐步 DEBUG
  的"干净"速率约 ~85–96 pe-hrs/模拟年。
- **41 年估算**：按 ~90–250 pe-hrs/yr → 41×(90–250)×1.5 ≈ **5,500–15,000 SBU
  （预算 <2.5%）**。与 E3 原估（8–10k）同量级。**先前基于慢 smoke 得出的
  "物理主导、53×、200–290k SBU（预算 30–44%）"是计时异常造成的误报，已撤回。**
- **对生产的可执行建议**：用更高 `LOG_LVL` 重建关掉逐步 DEBUG，既提速又稳定计时；
  这也会大幅缩小 log 体积。
- 体积（月/13 变量、`COMPRESS 9`）：输出 1.26 GB/年，state 1.41 GB/次。
  （日/31 变量 config B 未测。）

## 6. 已排除
- **不是负载不均**：round-robin 分解（`vic_mpi_support.c:1698`），每 rank 均衡 ~11k 格点。
- **不是硬件**：换节点确定性复现。
- **不是随机内存损坏**：是确定性 NULL-deref（carbon-only 指针），已定位到行。
- **不是数值精度/发散**：0 NaN、水量闭合 4e−5 mm；能量残差是已知冠层-积雪结构项。
- **不是坏数据/坏参数**：见 §4.1。
- **不是成本量级问题**：见 §5。

## 7. 无法判定 / 待负责人
1. **不收敛格点的生产处理策略**：`SNOW_STEPS_PER_DAY>1` vs `SURF_DT` vs `TFALLBACK`。
   物理/配置决策（设计文档 §2、§9）。本任务保持 `TFALLBACK FALSE`，只给证据。
2. **修复合入**：`1b0597b9` 是否合入主线（PR 待建）。纯健壮性修复，不动结果。
3. **输出配置 A/B 全球成本差**：config B 已推迟；全球物理相对便宜、输出 I/O 占比小，
   预计 A/B 差异远小于 E2/E3 的 8×，但未实测。
4. **energy-error 验收阈值**：仍未锁定（设计文档七项之一）。E4a 给分布，不锁阈值。
5. **全球 spin-up / dynamic Cv**：E4a 是冷启动 static，未覆盖。

## 8. 复现
- 配置：`scripts/write_e4a_cfg.py {smoke|yearA|yearB}`；修复运行用 `global_yearAfix.txt`
- 提交：`simulations/e4a/run_e4a.slurm`（dd2a2ebe）/ `run_e4a_fix.slurm`（1b0597b9）
- 构建修复：`scripts/build_vic.sh 1b0597b9`
- 验收分析：`scripts/analyse_e4a.py <result_dir> <label>`（面积加权 EE/WE、NaN/Inf、冠层分箱）
- 定位格点：`scripts/locate_e4a_cell.py`
- 崩溃日志：`simulations/e4a/log_yearA_run1_crash.txt`
- run log：`vic_infra/runs/2026-08.md`
