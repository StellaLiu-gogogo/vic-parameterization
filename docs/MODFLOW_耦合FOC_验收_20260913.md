# VIC-WUR × MODFLOW 全球耦合 FOC：毛管参数处理、smoke、重启验证与 POC 对比（2026-09-13）

任务书 `docs/prompts/prompt_coupled_global_handover.md`；前置状态文档
`MODFLOW_耦合全球运行_状态与交接_20260913.md`。本文件记录 FOC（全耦合，多一条
MODFLOW EVT 毛管上升 → 回写 VIC 土壤状态的通路）开跑前对毛管参数的处理、
单月 smoke、重启验证，以及与 POC 同期的对比。生产的年限与时段由负责人定，本文不涉及。

---

## 0. 结论摘要

- **负责人的 `capillary_rise_benchmark.nc` 一半能用**：`cprate`/`cpdistinct` 量级合理、偏保守，逐格照抄；
  `cpsurface`/`max_moist` 来自 2025 参数文件且在 23 万格被置 0，不能喂给 `update_statefile`，
  由生产 bundle 重算（§1.3–1.4）。
- **smoke 暴露两个插件问题**：EVT 速率没按 DIS 方格缩放（高纬放大 6.7 倍，输入侧预乘因子绕过，v3，§1.5）；
  `update_statefile` 每 tile 乘 Cv 导致 22–23% 的水消失（负责人指示直接修，`64ea9129`，§2.2）。
- **修复后四条 smoke 判据全部通过**：EVT 注册、量级 ≤ 参数上限、状态可读且除土壤水外逐位不变、守恒差 3e-9。
- **FOC 重启逐位一致**（§3）：第 3 个月 18 个 VIC 变量、水头、毛管导出、27 个状态变量最大绝对差全为 0。**分段生产可开。**
- **FOC 相对 POC 改变很小**（§4）：三个月内毛管上升给第 3 层加了每月 1.5–2.1 mm（有毛管上升的格），
  其中绝大部分当月又作为补给回到含水层；蒸发、径流、流量、水头的差都在千分之一以下。
- **2026-09-15 补充：插件五条缺陷全部修完（`39e21ff5`）后又做了一轮完整验证**（§2.3、§3.1、§4.1）：
  单月四条判据全过（守恒差 2e-8）、重启逐位一致（47 项）、与 POC 同期差异量级不变。
- **可以开始生产**：代码 `wur-wsg/VIC` **`39e21ff5`**，毛管文件 **`capillary_rise_oc_v2.nc`**（物理速率），
  启动脚本 `mf_coupled_nat_foc_snellius.slurm`，`CPL_SIM` 指向新树。负责人 09-15 定为 **nat FOC 41 年**；
  开跑前待负责人确认机时（约 23 万 SBU）与 MODFLOW 中间文件是否滚动清理。
- **2026-09-29 补充：nat FOC 10 年（1979–1988）生产完成并通过验收**（§7）：四段 exit 0、120 个月齐全、
  62.8k SBU；毛管上升全球 166 km³/yr、始终在参数上限内；相对 POC 十年，地表通量差 1e-4 量级，
  毛管水在第 3 层与含水层之间循环。**续 41 年可开**（改 2 年一段），由负责人定。

---

## 1. 毛管参数：负责人的 `capillary_rise_benchmark.nc` 能不能直接用

负责人指向的文件：
`/lustre/nobackup/WUR/ESG/becke042/0_thesis/caprise_param/02_mfEVTinput/capillary_rise_benchmark.nc`
（md5 `cc4a3c22…`，2026-07-09）。生成它的 notebook 是同目录
`01_scripts/01CapillaryRiseParameterization_Eileen_cleanqc.ipynb`；同目录下还有
`parameter_sets_for_coupled/caprise_param_set01..07.nc`（`cprate`/`cpdistinct` 不同，
`cpsurface`/`max_moist` 与 benchmark 逐格相同）。

插件对这个文件读四个变量，分两处用：

| 变量 | 谁读 | 用途 |
| --- | --- | --- |
| `cpsurface`、`cprate`、`cpdistinct` | `config_module.get_cpr_param()` | MODFLOW EVT 包：面、最大速率、消光深度；`rate==0` 或任一 NaN 的格不注册 |
| `max_moist(nlayer)` | `vic_runner.update_statefile()` | 把 `cpr_mm_month × Cv` 加进第 3 层后按此上限查饱和、逐层上溢 |

### 1.1 网格与覆盖

- 网格与 `vic_global_5min_domain_nogl.nc` 完全相同（lat/lon 逐值相等，1680 × 4320），
  domain 2,188,551 格，与插件 `landmask_oc_nogl.nc` 一致。
- 按 `get_cpr_param` 的过滤规则，**会注册 EVT 的格 1,728,678 个（domain 的 79.0%）**；
  对比在用的 `capillary_rise_oc.nc` 514,928、`_updated.nc` 531,773。多出来的格来自
  benchmark 用 `Ksat 均值 < 860 mm/d` 做掩膜，而不是旧文件的掩膜。
- domain 内 `cprate` NaN 228,999 格（Clapp–Hornberger 的 b 或饱和基质势为 0 → 通量 NaN，
  60°N 以北 92,318 格、中纬 130,805 格）；`cprate == 0` 230,874 格（掩膜关闭，其中 230,608 格
  是旧文件 Ksat 均值 ≥ 860 mm/d 的砂质格）。这两类格安静地没有 EVT。

### 1.2 `cprate` 与 `cpdistinct`：量级合理、偏保守

| 量 | EVT 格内统计 |
| --- | --- |
| `cprate` | 中位 0.023 mm/d，均值 0.075，p95 = 最大 0.276 mm/d（notebook 按箱线图上须截顶）→ 满速率最多 **8.3 mm/月** |
| `cpdistinct` | 中位 1.71 m，范围 1.12–4.57 m |

对比 `_updated.nc` 的 `cprate` 中位 2.4 mm/d、最大 100 mm/d，benchmark 低两个量级。
按 `gv2p41` 初始水头套 MODFLOW EVT 的线性规则（水头 ≥ 面则满速率，低于面减消光深度则 0）：

| | benchmark 原样 | 用 bundle 重算 `cpsurface` 后 |
| --- | --- | --- |
| EVT > 0 的格 | 132,861 | 67,026 |
| 满速率的格 | 88,611 | 37,058 |
| 活跃格 mm/月 中位 / 均值 / 最大 | 1.43 / 3.17 / 8.29 | 1.21 / 2.85 / 8.29 |
| 全球 EVT | 8.9e8 m³/d（domain 平均 2.4 mm/yr） | 4.2e8 m³/d（1.1 mm/yr） |

都在「几 mm/月」的量级，没有一个格超过 50 mm/月。作为对照，41 年生产线的补给是
158 mm/yr，EVT 约为其 1%。**这两个变量是负责人的参数，本次逐格照抄，不改。**
但要说明：它们由 2025 参数文件的 `Ksat` 算出（掩膜与速率都是），而生产在用的
`soil-v10` bundle 的 `Ksat` 中位只有旧值的 0.86 倍（p5 0.30、p95 1.59，仅 51 格相同）；
若按 bundle 的 Ksat 重做，掩膜关闭的格会从 230,608 降到 92,292。这是负责人的决定，本次未动。

### 1.3 `cpsurface` 与 `max_moist`：来自 2025 参数文件，不能用

notebook 的来源是 `03_inputdata/vic_global_5min_params_nogl.nc`（2025-10-20），
即已被 `natural_v1` bundle 取代的那份。benchmark 的 `max_moist` 与由它推出的
`depth × (1 − bulk_density/soil_density) × 1000` **三层逐格差 0**，`cpsurface` 与它的
`elev − Σdepth` 逐格差 0。`elev` 新旧相同（最大差 4.4e-16 m），差的是 `depth`：

| 层 | 旧 depth 中位 | bundle depth 中位 | bundle/旧 | benchmark `max_moist` 中位 | bundle 推出 | benchmark − bundle（EVT 格） |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 0.30 m | 0.30 m | 1.00 | 129.4 mm | 130.0 mm | 中位 −1.0，范围 −38…+21，76% 格 >1 mm（孔隙度变了） |
| 2 | **5.0 m** | **1.7 m** | **0.39** | 2099 mm | 720.5 mm | **中位 +1,103，范围 −1,327…+2,142，100% 格** |
| 3 | 0.233 m | 0.230 m | 0.99 | 100.0 mm | 100.0 mm | 中位 +0.007，最大 0.74，0 格 >1 mm |

状态文档 §6.2 的假设「第 2 层差异来自 depth」**成立**：孔隙度中位 0.430 对 0.434 几乎不变，
第 2 层 `max_moist` 差就是 depth 差。总土柱旧 5.5 m 对 bundle 2.24 m，所以 benchmark 的
`cpsurface` 比 bundle 土柱底面**低中位 2.5 m（范围 −4.6…+2.9 m）**：EVT 会在水头还在真实土柱底下
2.5 m 时就以满速率抽水，活跃格数因此翻倍（上表 132,861 对 67,026）。

**更要紧的一条：benchmark 把 `max_moist` 在掩膜关闭的 230,608 个 domain 格置 0**
（三层都是 0，占 domain 面积 12.8%）。`update_statefile` 对整个网格查饱和，不只查 EVT 格：
`Cv 加权土壤水 > max_moist` 即判饱和，把该层写成 `max_moist`（= 0）、超出部分推给上一层；
第 1 层无处可推则丢弃。也就是说这 23 万格**每个月都会被清空三层土壤水**。这不是参数取舍，
是文件不能直接喂给 `update_statefile`。

### 1.4 处理：`capillary_rise_oc_v2.nc`

`scripts/modflow_steadystate/build_coupled_capillary.py`（commit `152048ed`）：

- `cprate`、`cpdistinct`：逐格照抄 benchmark，domain 外置 NaN；
- `cpsurface = elev − Σdepth`、`max_moist = depth × (1 − bulk_density/soil_density) × 1000`：
  由 `natural_v1/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc` 在**每个 domain 格**重算
  （VIC 内部 `soil_con.max_moist` 就是这个定义），不做任何掩膜置零；
- 自带十项验证并写 `.qa.json`（网格、`max_moist` domain 内全为有限正值、`cpsurface < elev`、
  `cprate ≥ 0`、EVT 格 `cpdistinct > 0`、按插件自己的调用读回一致、`cprate`/`cpdistinct` 与源逐格相同），
  失败非零退出；`--initial-head` 给出上表右列的预期 EVT。

产物：`vic_coupled/Data/MODFLOW/static/global/capillary_rise_oc_v2.nc`（md5 `015677f6…`，77 MB）
与 `.qa.json`；Snellius 同路径，md5 相同。通过 `VIC_MF_CAPILLARY_FILE` 挂接，插件源码未动。
三个 EVT 场与三层 `max_moist` 的图、以及 v2 − benchmark 的差图：
`docs/figures/modflow_foc/capillary_v2_fields.png`、`capillary_v2_diff.png`
（`plot_coupled_capillary.py`）。看图的结论：`cprate` 稀疏、量级小；`cpdistinct` 1–4 m；
`cpsurface` 就是 DEM 减两米多；第 2 层 `max_moist` 的块状结构是 bundle 自己的 depth 分区。

新旧四版 `max_moist` domain 内中位（mm），最右列是 VIC 实际用的：

| 层 | `capillary_rise_oc.nc`（插件默认） | `_updated.nc` | benchmark | **v2 = bundle** |
| --- | --- | --- | --- | --- |
| 1 | 170.6 | 129.4 | 129.4（23 万格为 0） | 130.0 |
| 2 | 2804.0 | 2098.7 | 2099（同上） | 720.5 |
| 3 | 132.6 | 100.0 | 100.0（同上） | 100.0 |

### 1.5 smoke 暴露的第二个问题：EVT 速率没有按 DIS 方格缩放 → v3

v2 的单月 smoke（§2）跑通了，但毛管导出最大 57.5 mm/月，超过参数允许的上限 8.6 mm/月
（`cprate` 最大 0.276 mm/d × 31），9 格 > 50 mm/月，全在 80–82°N。原因在插件的网格约定：

- `config_module.py:239` 把 DIS 的 `delr = delc` 设成 clonemap 像元 × 111 km = **9,250 m**，每格一样
  （85.6 km²，只在赤道等于真实面积）；
- 补给交给 MODFLOW 前乘了 `cellarea/(delrow×delcol)`（`recharge_inp`），体积按真实面积算是对的；
- **`get_cpr_param` 把 EVT 速率原样交出**，MODFLOW 按 85.6 km² 抽水，`get_cpr_array` 再除以真实面积换算深度，
  返还给 VIC 的毛管上升 = 物理速率 × 85.6 km² / 真实面积 = **1/cos(纬度)**，81°N 放大 6.7 倍。
  实测导出/(cprate × 31) 在有 EVT 的格中位 1.01、最大 6.72。

路径本身守恒：listing 的 EVT 收支 5.364e8 m³/d（累计 1.663e10 m³）与驱动导出的体积 1.6629e10 m³
一致到 5 位。错的只是每格的量。按 `vic_coupled/AGENTS.md`「改输入不改源码」，
`build_coupled_capillary.py --scale-rate-to-dis-cell --cell-area --clonemap` 用与插件完全相同的算式
（像元 × 111 × 1000）把 `cprate` 预乘 `cellarea/(delrow×delcol)`（EVT 格中位 0.754，范围 0.133–0.999），
写成 **`capillary_rise_oc_v3.nc`**（md5 `86eba96c…`），物理速率保留为 `cprate_physical`（插件不读）。
这样 EVT 体积 = 物理速率 × 真实面积，返还深度 = 物理速率。启动脚本默认 v3，`CPL_CAPILLARY` 可换。
用 v2 投出的重启验证三作业在 2:48 取消（约 30 SBU），按 v3 重投；A 的第 1 个月兼作 v3 的 smoke。
**插件侧的正确修法**是在 `get_cpr_param` 里做同样的缩放，与 `recharge_inp` 对称——交代码侧 agent（§5）。

### 1.6 顺带澄清一处矛盾

`vic_infra/runs/2026-09.md` 2026-09-13 的叙述说「耦合 baseflow forcing 小 28–31 倍，
Snellius 的 POC 会继承」。那条针对的是 Anunna 上 `01oc_natural/01script/mf_run.py:321`
（`/86400 / self.end_date.day`）。Snellius 生产检出 `VIC-e083c9f3` 的 `mf_run.py`
（md5 `2a663a45…`，与本地 `vic_coupled/VIC` 相同）已含 `5515998e` 的修复：
RIV+DRN 走 `modflow_rate_to_vic_discharge = −q / 86400`，不再除月天数；EVT 走
`daily_volume_rate_to_monthly_depth = q × 月天数 / 面积 × 1000`。**正在跑的 POC 与本次 FOC 都没有那个 bug。**

---

## 2. FOC 单月 smoke（v2 文件，作业 26645008）

1979-01，冷启动，独立目录树 `Simulation_focsmoke/`，192 ranks，**1:37:36，exit 0，约 470 SBU**
（VIC 18 min + 状态写 9 min + MODFLOW 8 min + 毛管提取与状态改写约 1 min）。
量化检查 `check_coupled_foc_smoke.py`（作业 26649448，fat_rome 16 核 60 GB，28 min），
参照树是 POC 的 `Simulation_rstA/`——同一代码、同一输入跑的同一个月，FOC 与它的唯一差别就是
月末对状态文件的那次改写。结果 `coupled/accept/focsmoke_26645008.json`。任务书 §3.3 的四条：

| 条目 | 结果 | 数字 |
| --- | --- | --- |
| EVT 包注册 | **是** | `.evt` 的 `MAXBOUND 1,728,678` = 参数文件会注册的格数；listing 收支出现 `EVT` 项：OUT 5.364e8 m³/d、累计 1.663e10 m³；`PERCENT DISCREPANCY −0.00` |
| `cpr_mm_month` 量级 | 中位合理，**高纬偏大**（→ §1.5） | 59,955 格 > 0（都在注册格内）；中位 2.57、均值 4.70、p95 15.5、**最大 57.5 mm/月**，9 格 > 50，全在 80–82°N。驱动导出体积 1.6629e10 m³ 与 listing 一致到 5.5e-5 |
| 状态文件 | 可读、可继续 | 2,545,860,452 B（POC 同月 2,540,193,901 B）；`STATE_SOIL_MOISTURE` 以外的全部 `STATE_*` 变量逐位相同；snow band 1–4 逐位相同；驱动打印「layer 3 saturated / layer 2 not saturated / updated the state file」 |
| 守恒 | **不守恒，差 23.4%** | 加进 VIC 土柱（Cv 加权，band 0，三层合计）1.274e10 m³，导出 1.663e10 m³。逐格看：`加入/导出 = ΣCv²`，59,955 格里 59,935 格严格成立（其余 20 格是被封顶的）；只有 11,586 个单 tile 格（ΣCv² = 1）拿到全额 |

守恒差的来源在 `update_statefile`：`cpr_mm_month_input = cpr × Cv`，然后加到**每个植被 tile** 上。
VIC 状态里的 tile 土壤水是 tile 自己的 mm，格平均是 Σ Cv × tile，所以格平均只加了 cpr × ΣCv²。
正确做法是每个 tile 加 cpr（不乘 Cv）。这是插件的事（§5）。

其他观察：

- 月内 VIC 输出 17 个变量与 POC 同月**最大绝对差全为 0**——FOC 在第 1 个月的 VIC 运行里什么都没改，
  改的只有月末状态；这也是「A 树的第 1 个月可以当 smoke」的依据。
- 改写后的状态有 **9,441 个数组元素的 NaN/填充模式与 POC 不同**。饱和封顶把 `max_moist` 写进了
  被封顶格里所有 14 个 tile，包括 Cv = 0、原本是填充值的 tile（方向与所在层在 v3 检查里量化）。
  VIC 不读 Cv = 0 的 tile，本身无害；重启能不能读、下个月能不能算，由 §3 回答。
- 改写后仍有 83 格第 1 层、49 格第 3 层的 Cv 加权土壤水 > `max_moist`；有 213 个没有毛管上升的格
  也被改了——它们是 VIC 自己的状态本来就超过 `max_moist` 的格（含冰），被封顶并把「超出」推到了上一层。
  这一步也改变了没有毛管上升的格，是 `update_statefile` 全网格查饱和的副作用。
- `AreaFract` band 0 在有毛管上升的格中位 1.0、最小 0.9：只改 band 0 在实践中影响很小
  （毛管上升发生在低地，几乎都是单雪带格）。

### 2.1 v3 文件的第 1 个月（重启验证 A 树，作业 26649755，检查作业 26651765）

同样的检查换成 v3 文件跑的 1979-01（`Simulation_focrstA/`，1:37，与 v2 一样快）。
结果 `coupled/accept/focsmoke_v3_26649755.json`：

| 条目 | v2（26645008） | **v3（26649755）** |
| --- | --- | --- |
| EVT 注册格 | 1,728,678 | 1,728,678 |
| listing EVT OUT | 5.364e8 m³/d | **4.130e8 m³/d**（累计 1.280e10 m³；§1.2 按初始水头预估 4.18e8） |
| `PERCENT DISCREPANCY` | −0.00 | −0.00 |
| 导出与 listing 体积差 | 5.5e-5 | 7.3e-5 |
| 导出 > 0 的格 | 59,955 | 59,733 |
| 导出 mm/月 中位 / 均值 / p95 / 最大 | 2.57 / 4.70 / 15.5 / **57.5** | 1.75 / 3.26 / 8.57 / **8.57** |
| > 50 mm/月 | 9 | **0** |
| 月内 VIC 输出与 POC | 17 变量全 0 差 | 17 变量全 0 差 |
| 其他 `STATE_*` 与 band 1–4 | 逐位相同 | 逐位相同 |
| 状态文件大小 | 2.546 GB | 2.547 GB（POC 2.540 GB） |
| NaN 模式变化 | 9,441 | 8,333，**全部**是 Cv = 0 的缺席 tile 从填充变成数值、全在第 3 层；没有一个存在的 tile 变成填充 |
| 加入 / 导出 | 0.766（差 23.4%） | 0.776（差 22.4%）；逐格 = ΣCv² 在 59,713/59,733 格成立 |

v3 的最大值 8.57 mm/月正好是 `cprate` 上限 0.276 mm/d × 31 天，说明 §1.5 的缩放把量级压回了参数允许的范围。
剩下的两项不通过（守恒差 22%、封顶写进缺席 tile）都是插件的事（§5 第 1、3 条），与参数文件无关。
月内 VIC 输出与 POC 逐位相同、状态里除土壤水外全部逐位相同，是「FOC 只多了这一条通路」的直接证据。

### 2.2 修复 `update_statefile` 之后的第 1 个月（VIC `64ea9129`，作业 26653925，检查作业 26656839）

负责人 2026-09-13 22:20 指示直接修插件的守恒缺陷（§5 第 1 条），不再等代码侧。修在
`fix-restart-luapply-snow-state` 分支（Snellius 生产线所在的分支）：每个存在的植被 tile 加全额 `cpr`，
封顶与上溢只碰 Cv > 0 的 tile；附单元测试 `vic/plugins/modflow/tests/test_update_statefile.py`
（守恒、封顶、缺席 tile、其他雪带；修复前失败、修复后通过）。提交 `64ea9129`，已推送 `wur-wsg/VIC`；
Snellius 按 SHA 部署 `code/VIC-64ea9129`（只改 Python，C 源码 `git diff` 为空，二进制沿用 `e083c9f3` 构建，
fingerprint 写明）。在它上面重投的重启验证 A 树第 1 个月（v3 文件）：

| 条目 | v3 + `e083c9f3` | **v3 + `64ea9129`** |
| --- | --- | --- |
| listing EVT OUT | 4.130e8 m³/d | 4.130e8 m³/d（MODFLOW 侧不变，应当如此） |
| 导出 > 0 的格 / 最大 mm/月 | 59,733 / 8.57 | 59,733 / 8.57 |
| **加入 / 导出** | 0.776 | **1 − 2.8e-9**（1.28018110e10 对 1.28018110e10 m³） |
| 逐格加入 = 导出 | 11,555 格 | **59,713 格**（其余 20 格是被封顶、水推到了上层的，总量仍守恒） |
| NaN 模式变化 | 8,333（缺席 tile） | **0** |
| 月内 VIC 输出与 POC；其他 `STATE_*`；band 1–4 | 逐位相同 | 逐位相同 |
| 仍未通过 | 守恒、NaN、`max_moist` 上限 | 只剩 `state_no_layer_above_max_moist`：83 格第 1 层、少数第 3 层的 Cv 加权含水（含冰）本来就超过 `max_moist`，213 个无毛管上升的格因此被封顶推水——§5 第 3 条余下的部分，不影响守恒 |

**任务书 §3.3 的四条至此全部有数字、全部通过**：EVT 注册且 listing 收支闭合；量级在参数上限以内；
状态文件可读、除土壤水外逐位不变；抽走的水等于加进的水（差 3e-9）。

### 2.3 插件五条全部修完后的第 1 个月（VIC `39e21ff5` + 物理速率 v2；作业 26728611，检查作业 26730958）

负责人 2026-09-15 指示「先修了再推生产」，§5 剩下的四条修在 `39e21ff5`（同一分支）：`get_cpr_param` 把 EVT 速率乘
`cellarea/(delrow×delcol)`（与补给对称）；`update_statefile` 逐雪带写入、只封顶本月有毛管上升的格、不碰缺席 tile 与缺席带；
`get_cpr_array` 浮点累加。毛管文件因此换回**物理速率**的 v2（v3 会缩放两次）。单元测试 3 项（逐带守恒、封顶范围、填充模式）。

| 条目 | `64ea9129` + v3 | **`39e21ff5` + v2** | 读法 |
| --- | --- | --- | --- |
| listing EVT OUT | 4.130e8 m³/d | **4.130e8 m³/d（逐位相同）** | 插件内缩放与 v3 文件预乘完全等价 |
| 导出最大 mm/月 | 8.566 | 8.566 | = 参数上限 |
| 导出 > 0 的格 | 59,733 | 64,904 | 浮点累加后 < 1 m³/d 的小流量不再被截成 0 |
| 导出与 listing 体积差 | 7.3e-5 | **2.1e-8** | 整型截断消失 |
| 加入 / 导出 | 1 − 2.8e-9 | **1 − 2.1e-8** | 守恒 |
| 雪带 1–4 被改的元素 | 0 | 844,036 | 现在每个带都加全额深度（应当如此） |
| 无毛管上升却被改的格 | 213 | **0** | 封顶只碰本月有毛管上升的格 |
| NaN 模式变化 | 0 | 0 | |
| 月内 VIC 输出与 POC；其他 `STATE_*` | 逐位相同 | 逐位相同 | |
| 未通过 | `state_no_layer_above_max_moist` | 同 | 83 格第 1 层是 VIC 自己含冰超上限，现在不再动它们，正是预期 |

驱动日志逐带打印：「band 1: layer 3 saturated / band 1 layer 2 not saturated / band 2–5 layer 3 not saturated」。

---

## 3. FOC 重启验证（`64ea9129` + v3；作业 26653925 / 26653926 → 26653927）

POC 的逐位一致不能推广到 FOC：FOC 每月改写状态文件，重启读的是被改过的状态。做法照 POC：
A 树连续跑 1979-01..03（5:15:30）；B 树跑 01..02（3:26:36）后 `CPL_RESTART=1` 跑 03（1:49:58）。
三作业 exit 0，约 3,030 SBU。比对 `compare_coupled_restart.py`（作业 26659869，fat_rome 120 GB，55 min，
第一次 60 GB 被 OOM 杀掉后改成逐片比对），结果 `coupled/accept/focrst_26653925_26653927.json`：

| 比对项 | 变量数 | 最大绝对差 | 有差异格数 |
| --- | --- | --- | --- |
| 1979-03 VIC 月输出 | 18（17 个 OUTVAR + `time_bnds`） | **0** | 0 |
| 1979-03 MODFLOW 水头 `gwl` | 1 | **0** | 0 |
| 1979-03 毛管导出 `capillary_rise` | 1 | **0** | 0 |
| 1979-04-01 状态文件（被 `update_statefile` 改写过的） | 27 个 `STATE_*` | **0** | 0 |

**结论：FOC 的重启与连续运行逐位一致，分段生产可以开。**

### 3.1 第三轮：生产代码 `39e21ff5` + v2（作业 26728611 / 26728612 → 26728613；比对 26740751）

插件五条修完后重做一遍，同样的 A/B 设计。A 5:20:09、B1 3:29:33、B2 1:51:30，exit 0，约 3,080 SBU。
比对（120 GB，55 min）：第 3 个月 18 个 VIC 变量、`gwl`、毛管导出、27 个状态变量，**最大绝对差全为 0**（47 项）。
结果 `coupled/accept/focrst_26728611_26728613.json`。生产用的正是这套代码与文件。

---

## 4. 与 POC 的同期对比（1979-01..03）

参照必须是**同一套静态输入**的 POC。`Simulation_rstA`（09-07）用的还是 legacy 的 `Z0_floodplain`/`min_dem`，
拿它比会把面产品的差异算到 FOC 头上（第一次比对：流量差 15 倍、水头差 2.6 m，全是那个原因）。
改用生产树 `Simulation_10yr/` 的头三个月（v2clamped 面，与 FOC 除 EVT 外逐项相同）。
`compare_coupled_foc_poc.py`（作业 26659871），结果 `coupled/accept/foc_vs_poc10yr_197901_03.json`，
数值为 domain 面积加权平均，「毛管格」指该月毛管上升 > 0 的约 6 万格：

| 变量 | 1979-01 | 1979-02：FOC − POC 全域 / 毛管格 / 最大 | 1979-03：全域 / 毛管格 / 最大 |
| --- | --- | --- | --- |
| 第 3 层土壤水 mm | 0（逐位相同） | +0.044 / **+1.48** / 8.6 | +0.062 / **+2.07** / 16.3 |
| 第 2 层土壤水 mm | 0 | −0.0002 / −0.006 / 2.3 | −0.0004 / −0.015 / 2.6 |
| 第 1 层土壤水 mm | 0 | −0.0001 / −0.002 / 0.6 | −0.0001 / −0.002 / 0.6 |
| 蒸发 mm | 0 | +0.00007 / +0.002 / 2.0 | +0.00005 / +0.002 / 2.9 |
| 径流 mm | 0 | +0.0006 / +0.020 / 6.4 | +0.0012 / +0.039 / 5.4 |
| 补给 `OUT_GWRECHARGE` mm | 0 | +0.049 / **+1.65** / 8.6 | +0.068 / **+2.29** / 15.6 |
| 流量 m³/s（格平均） | 0 | −0.038（100.35 对 100.39）/ −0.10 / 38 | −0.024（82.21 对 82.23）/ −0.15 / 125 |
| 水头 m | −0.0003（最大 0.069，80,319 格） | −0.0004（最大 0.23） | −0.0004（最大 0.18） |
| 水量误差 mm | 0 | +3e-10 | +2e-12 |

读法：

- 第 1 个月 VIC 输出逐位相同、水头只差 EVT 抽走的那点（−0.3 mm 平均），再次证明 FOC 只多了这一条通路。
- 毛管上升进了第 3 层（毛管格 +1.5 到 +2.1 mm，与导出量级一致），**当月大部分又作为补给回到含水层**
  （毛管格补给 +1.65 / +2.29 mm）——水在第 3 层与含水层之间打转，蒸发只多了 0.002 mm/月，
  流量与水头几乎不动。这是当前参数（速率上限 0.28 mm/d、只加进最底层）下的物理结果，
  要不要让毛管水到得了根区（例如加进第 2 层或按根系分配）是负责人的科学决定，不在本次范围。
- 全域水量误差没有变化，FOC 没有引入新的不守恒。

### 4.1 第三轮（`39e21ff5` + v2）对 `Simulation_10yr`

`coupled/accept/foc_vs_poc10yr_fix2_197901_03.json`（作业 26740756）。量级与上表一致：毛管格第 3 层
+1.38 / +1.93 mm（02 / 03 月），补给 +1.54 / +2.13 mm，蒸发 +0.002 mm，流量 −0.04 / −0.02 m³/s，
水头 −0.0004 m，水量误差差 < 1e-10。逐带写入与封顶范围的改动没有改变这个结论。

---

## 5. 插件里本次量化到、但按 ADR-0003 不在此修的问题

任务书交代码侧 agent：`docs/prompts/prompt_modflow_foc_plugin_fixes.md`。按影响排序：

| # | 位置 | 问题 | 量化 | 本次怎么绕 |
| --- | --- | --- | --- | --- |
| 1 | `vic_runner.update_statefile` | 每个 tile 加 `cpr × Cv`，格平均只加 `cpr × ΣCv²` | 全球少加 23.4%；单格最多少 82%（ΣCv² 最小 0.177） | **已修**：`64ea9129`（负责人指示），§2.2 实测守恒差 3e-9 |
| 2 | `config_module.get_cpr_param` | EVT 速率不按 `cellarea/(delrow×delcol)` 缩放，与 `recharge_inp` 不对称 | 返还深度放大 1/cos(纬度)，81°N 6.7 倍 | 先由 v3 在输入里预乘；**`39e21ff5` 修在插件里**，文件换回物理速率 v2 |
| 3 | `update_statefile` 封顶 | 把 `max_moist` 写进 Cv = 0 的填充 tile；对没有毛管上升、但 VIC 自己超过 `max_moist` 的格也封顶推水 | 9,441 个元素；213 格 | 前半随 `64ea9129` 修；后半 **`39e21ff5` 修**（只封顶本月有毛管上升的格） |
| 4 | `update_statefile` | 只改 snow band 0 | 毛管格 `AreaFract[0]` 中位 1.0、最小 0.9 | **`39e21ff5` 修**：逐带写入，每带都加全额深度 |
| 5 | `mf_run.get_cpr_array` | `np.full((nrow,ncol), 0)` 是 int64，m³/d 被截断成整数 | 导出与 listing 差 5.5e-5 | **`39e21ff5` 修**：浮点累加 |

---

## 7. nat FOC 10 年生产（1979–1988）验收（2026-09-29）

负责人 09-16 决定先跑 10 年看完再续 41 年。链 `20260916-snel-cplfoc-10yr`：`39e21ff5` + `capillary_rise_oc_v2.nc`，
3+3+3+1 年四段 `afterok`（26778012 → 26778013 → 26778015 → 26778018），滚动清理开、每十年留一个状态检查点。
**四段全部 exit 0、0 错误**，09-25 12:32 结束；实际 218 h ≈ 62.8k SBU；留盘 47 GB。

### 7.1 沿用 POC 验收（`accept_coupled_poc.py`，`coupled/accept/cplfoc10yr_accept.md`）

| 项 | FOC 10 年 | POC 61 个月（状态文档 §5.2） |
| --- | --- | --- |
| VIC 月输出 / 水头 | 120 / 120，连续无重复 | 61 / 60 |
| 状态文件 | 3（滚动清理只留最新 3 个 + 十年检查点 `19890101`）——**预期** | 61 |
| `[ERROR]` 行 / MODFLOW `Normal termination` | 0 / 255（每月一次以上，含重启月的校验） | 0 / 75 |
| 水量误差 > 1 mm 的格 | 120 个月里只有 1982-07 一格 | 60 个月里一格 |
| 单月耗时 中位 / 最大 | 104 / 117 min（脚本按日志算） | 104 / 117 |
| 月间水头变化 > 0.01 m 的格（最小 / 中位） | 1,043,536 / 1,120,003，无静止月 | 1,043,685 / 1,127,835 |
| 平均水头相对稳态（首月 → 末月） | −0.05 → **+0.25 m**（POC 61 个月时 +0.19，趋势一致，末年年内振幅 0.08 m） | −0.05 → +0.19 |
| 水位埋深中位 | 48.58 → 48.37 m | 48.58 → 48.43 |
| 承压格 | 19,802 → 30,286（+13,311 / −2,827；新增格中位海拔 18 m，水头抬升中位 4.65 m） | 20,248 → 27,341 |
| 平均流量季节循环 | 首月 34 → 三个月内进入 85–114 m³/s | 同 |

与 POC 同一套判据、同一量级；承压格增长的归因与 POC 相同（低地填充），十年到 3 万格，比 POC 按线性外推的 4 万少。

### 7.2 FOC 特有：毛管上升 120 个月（`capillary_rise_series.py`，图 `docs/figures/modflow_foc/cplfoc10yr_capillary_series.png`）

| 年 | 全球 km³/月 | 有毛管上升的格 | 最大 mm/月 |
| --- | --- | --- | --- |
| 1979 | 13.0 | 67,658 | 8.57 |
| 1983 | 13.8 | 71,382 | 8.57 |
| 1988 | 14.3 | 73,203 | 8.57 |
| 120 个月 | 均值 13.8（11.8–14.7），≈ **166 km³/yr**，陆地平均 1.1 mm/yr | | 始终 = 参数上限 0.276 mm/d × 31 |

十年内总量缓升 10%（水位在低地缓慢抬升，进到消光深度内的格从 6.8 万增到 7.3 万），分纬度带的份额稳定
（0–10°S 最大，其次 0–10°N、40–50°N）。没有一个格、一个月超过参数允许的上限，没有突变。

### 7.3 与 POC 十年逐月比对（`compare_coupled_foc_poc.py`，`coupled/accept/foc_vs_poc10yr_120months.json`）

全域面积加权均差 / 有毛管上升格的均差（年均）：

| 变量 | 1979 | 1983 | 1988 |
| --- | --- | --- | --- |
| 第 3 层土壤水 mm | +0.08 / **+2.30** | +0.11 / **+3.11** | +0.12 / **+3.21** |
| 第 2 层土壤水 mm | −0.001 / −0.03 | −0.002 / −0.07 | −0.002 / −0.07 |
| 第 1 层土壤水 mm | −0.0002 / −0.005 | −0.0002 / −0.006 | −0.0002 / −0.006 |
| 蒸发 mm/月 | +0.0001 / +0.003 | +0.0003 / +0.007 | +0.0002 / +0.006 |
| 径流 mm/月 | +0.001 / +0.04 | +0.002 / +0.05 | +0.002 / +0.05 |
| 补给 mm/月 | +0.08 / **+2.36** | +0.10 / **+2.87** | +0.10 / **+2.90** |
| 流量 m³/s（格平均） | −0.02 / −0.10 | +0.004 / +0.02 | +0.003 / +0.02 |
| 水头 m | −0.0004 / −0.011 | −0.0003 / −0.008 | −0.0003 / −0.008 |
| 水量误差 | 0 | 0 | 0 |

十年后结论与三个月时一样、只是幅度随水位抬升略增：毛管水进了第 3 层（毛管格 +3.2 mm），几乎同量当月作为补给回到含水层
（+2.9 mm），根区（第 1、2 层）反而略干（−0.006 / −0.07 mm，因为第 3 层更湿使下渗略慢），蒸发多 0.006 mm/月，
流量和水头差在 1e-4 量级。**当前参数下 FOC 是一个第 3 层与含水层之间的小循环，对地表通量几乎没有影响。**
这是 Eileen 参数（速率上限 0.28 mm/d）与「只加进最底层」两个设定共同的结果，要不要改是科学决定。

### 7.4 结论

10 年 FOC 生产**通过**：完整、无静默失败、耦合在动、漂移与 POC 同量级、毛管通路守恒且在参数范围内。

**续跑已投（09-29 12:25）**：负责人指示续 41 年、2 年一段。树改名 `Simulation_foc_41yr`（1979–1988 在内），
从检查点 `19890101` 重启，1989–2019 共 16 段 `afterok`（27349877 … 27349900），估 19.8 万 SBU、约 29 天。
运行记录 `20260929-snel-cplfoc-41yr`。

---

## 6. 产物与路径

| 项 | 路径 |
| --- | --- |
| 毛管文件 **v3**（生产用）+ QA | `vic_coupled/Data/MODFLOW/static/global/capillary_rise_oc_v3.nc{,.qa.json}`（md5 `86eba96c…`）；Snellius `coupled/Data/MODFLOW/static/global/` 同名；v2 保留作对照 |
| VIC 代码 | `wur-wsg/VIC` 分支 `fix-restart-luapply-snow-state` **`64ea9129`**；Snellius `code/VIC-64ea9129` + fingerprint |
| 验收产物 | Snellius `coupled/accept/focsmoke_26645008.json`、`focsmoke_v3_26649755.json`、`focsmoke_fix_26653925.json`、`focrst_26653925_26653927.json`、`foc_vs_poc10yr_197901_03.json` |
| 运行树 | Snellius `coupled/Simulation_focsmoke/`（v2 smoke）、`Simulation_focrstA/`、`Simulation_focrstB/`（`64ea9129` + v3） |
| 生成脚本 | `scripts/modflow_steadystate/build_coupled_capillary.py`、`plot_coupled_capillary.py` |
| FOC 启动脚本 | `slurm/snellius/mf_coupled_nat_foc_snellius.slurm`（Snellius `coupled/` 同名） |
| 检查脚本 | `scripts/modflow_steadystate/check_coupled_foc_smoke.py`、`compare_coupled_restart.py`、`compare_coupled_foc_poc.py` |
| 图 | `docs/figures/modflow_foc/` |
| 运行记录 | `vic_infra/runs/2026-09.md`，`20260913-snel-cplfoc-*` 行 |
