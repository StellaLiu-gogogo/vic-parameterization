# Human-impact H0 离线 preflight 执行结果

> 日期：2026-08-24
> 依据：[`HumanImpact_smoke测试设计_20260823.md`](HumanImpact_smoke测试设计_20260823.md) §2 H0
> 执行环境：Anunna（全部交付物本地可达，0 SBU）
> 脚本：会话 scratchpad `h0_data_checks.py` / `h0_decomp_check.py` / `h0_fcanopy_exposure.py`
> 被检对象：
> - bundle：`outputs/human_impact/version_a/v1/…16class_soil-v10_root-b_v3.nc`
> - 动态 Cv：`work/human_impact/landuse_forcing_v5/coverage_VersionA_v5_{2003..2022}.nc`（20 年）
> - 月度管理植被：`outputs/human_impact/version_a/monthly_veghist/v1/…_{2003..2022}.nc`（20 年）
> - water-use：`outputs/water_use/receiving_network/v1.0.0_20260817/`（params + decomposition）
> - irrigation：`outputs/human_impact/irrigation_parameter_candidate_v2_efficiency_corrected/`
> - dams：`outputs/human_impact/dam_parameter_candidate_v1/T3_extended/`

## 结论总览

| # | 检查项 | 结果 | 处置 |
|---|---|---|---|
| A | 16-class bundle Nveg 规则 | **通过**（2,188,551 活动格点，0 违例） | — |
| B | crop dynCv ∪ bundle 瓦片 | **通过**（20 年 × 逐类，∪ 违例 = 0） | — |
| C | monthly veghist fcanopy > 1e-4 | **不通过**（未做 floor，含 fcanopy=0） | 阻塞项，修复见 §C |
| D | 按年分文件 + 时轴首步 | 见 §D | — |
| E | coverage 逐年归一 | **通过**（20 年 |Σ−1|>1e-3 格点数全为 0） | — |
| F | decomposition 相容性 | **判定完成：直接用 wateruse-aware 版** | 开放问题 #1 关闭 |
| G | 参数变量名契约（wu/irr/dam） | **通过**（1 个条件变量见 §G） | 配置约束 1 条 |

## A. bundle Nveg 规则

对 v3 bundle 全部 2,188,551 个 `run_cell==1` 格点检验
`Nveg <= count(Cv>0) <= Nveg+1`（Nbare=1，class 16 barren）：
`count_lt_Nveg = 0`，`count_gt_Nveg_plus_1 = 0`。natural 线 E1 前两次误写的坑不存在。

## B. crop dynCv ∪ 检查（lu_force.c:86 风险）

逐年（2003–2022）检验 `coverage>0` 但 bundle `Cv==0` 的（类,格点）组合：
**每年都是 0，并集也是 0**。natural bundle v3 重制的根因（187k 格点缺瓦片）
在 HI 线不存在——Version-A bundle 与 coverage forcing 由同一 v5 源联合生成，契约自洽。

## C. monthly veghist fcanopy 下限 — **不通过（阻塞 FROM_VEGHIST 类 H-run）**

20 个文件均未做下限处理。全 20 年（2003–2022）全量扫描完成，逐年计数
逐字节相同（固定空间模式）；JSON 归档：`qa/human_impact/h0_data_checks_report.json`
与 `h0_decomp_check_report.json`：

- 每年 `min(fcanopy) = 0.0`，`n(≤1e-4) = 7,735,524`（含未分配瓦片）。
- **真实暴露**（当年 `coverage>0` 的已分配瓦片上）：全部集中在
  **class 16 (barren)、且全部是 fcanopy=0**，其余 15 类零暴露：
  2003 年 6,814,296 瓦片-月、2010 年 6,594,936、2022 年 6,484,068。
  与 natural 线 E5a 的 barren 陷阱同源同签名（当时 5,900 万 WARN/8.6 GB 日志）。

修复要求（与 natural 线 7b3eaaa9 完全一致）：对全部 20 个文件的 `fcanopy`
有限值取 `max(v, 1.001e-4)`（float32 下严格大于 VIC double 阈值 1e-4），
重算 md5/SHA256 清单。已写交办 prompt：
`vic_coupled/prompts/prompt_hi_veghist_fcanopy_floor.md`。

2026-08-24 修复已落地并验证，见 [`HumanImpact_veghist_fcanopy_floor修复_20260824.md`](HumanImpact_veghist_fcanopy_floor修复_20260824.md)。

## D. 按年分文件与时轴

- 文件名均为 `<prefix><YYYY>.nc` 形态，匹配 VIC `"%s%4d.nc"` 约定 ✓
- coverage：`time = "days since YYYY-01-01", first = 0.0`（20 年一致）✓
- veghist：`time = "days since YYYY-01-01 00:00:00", first = 0, n = 12`
  （抽查 2003/2010/2015/2022 + 全量扫描确认）✓ 首时刻与气象强迫年首对齐

## E. coverage 归一性

活动格点上逐年 `|Σ_class coverage − 1| > 1e-3` 的格点数：20 年全为 0 ✓

## F. decomposition 相容性判定（设计稿开放问题 #1，已关闭）

源码事实（本次核实）：
1. `wu_set_receiving()`（wu_init.c:75-127）只在**本 rank 内**匹配 `receiving_id`；
   跨 rank 链接**不是崩溃而是 `log_warn` 后静默移除**——用错 decomposition
   不会报错，remote withdrawal 悄悄归零。这比设计稿预估的更危险。
2. routing FILE decomposition 读取变量名 `basin`（rout_decomposition.c:235）；
   wateruse-aware decomposition 文件的组变量恰好就叫 `basin` → **即插即用**。

定量结果（wateruse params v1.0.0_20260817 全部 2,498,451 条 receiving 链接）：

| decomposition | 跨组链接（会被静默丢弃） | 占比 |
|---|---|---|
| wateruse-aware v1.0.0_20260817（128 组） | **0** | 0% |
| routing groups256（natural 线用） | **338,124** | **13.5%** |

其余约束：
- routing basin 原子性：wateruse 版下 79,461 个 routing basin **0 个被拆**
  → routing FILE 分解的上下游同 rank 要求自动满足；
- 活动掩膜与 groups256 完全一致（2,188,551，0 差异）；
- 负载：128 组，最大组 69,678 格点，`max_usable_ntasks = 31.41`
  → 与 E6 实测最优 32 ranks 匹配，无额外性能损失。

**判定：H1–H4 全部使用
`vic_global_5min_file_decomposition_wateruse_v1.0.0_20260817.nc`
作为 `DECOMPOSITION_PARAMETERS`，无需重制合并版。groups256 严禁用于任何
开 WATERUSE 的 run（13.5% 链接静默丢失=错误结果而非崩溃）。**

## G. 参数变量名契约（源码读取名 vs 文件变量逐一比对）

| 插件 | 源码读取 | 文件 | 结果 |
|---|---|---|---|
| wateruse | `receiving_id`, `Nreceiving`, `receiving` | params v1.0.0_20260817 | 3/3 ✓ |
| dams | `id_map`, `id`, `type`, `year`, `capacity`, `inflow_fraction`, `Nservice`, `service`, `service_fraction` | T3_extended | 9/9 ✓ |
| irrigation | `groundwater_fraction`, `irrigation_efficiency`, `paddy`, `veg_class`（必读）；`irrigation_offset`（仅 `OFFSET_IRRIGATION TRUE` 时读，默认 FALSE） | candidate_v2 | 必读 4/4 ✓；`irrigation_offset` **缺失** |

**配置约束（写入 H2 配置头）**：candidate_v2 不含 `irrigation_offset`，
H-run 配置必须保持 `OFFSET_IRRIGATION FALSE`（默认即 FALSE，不写亦可，
但显式写 FALSE + 注释防误开）。

## H0 总判定

**除 C 外全部通过。**

- **C 是 H1 排期的唯一数据侧阻塞项**（H1 起配置即含 FROM_VEGHIST 的
  16-class 月度管理植被）；修复已交办，方案与 natural 线完全一致，风险低。
- decomposition 判定关闭了设计稿开放问题 #1：H 线配置直接写
  `DECOMPOSITION_PARAMETERS = …file_decomposition_wateruse_v1.0.0_20260817.nc`。
- 新增配置约束一条：`OFFSET_IRRIGATION FALSE`（显式写入 + 注释）。
- veghist floor 落地后，H1（WATERUSE 单月全球 smoke）即可提交，无其他前置。
