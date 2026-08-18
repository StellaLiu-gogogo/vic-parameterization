# Natural run：VIC 严格能量平衡源码审计与 smoke-test 设计

## 1. 可移植性基线

本审计针对当前实际 VIC-WUR 源码：

- repository: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- branch: `modflow_coupled`
- commit: `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
- audit date: 2026-08-12

另一台 HPC 必须先 checkout 同一 commit 并记录编译器、MPI、NetCDF/HDF5 版本。若源码 commit 不同，下面的选项语义不能默认成立，必须重新运行源码审计。

## 2. baseline 的边界

首个 natural baseline 是 standalone VIC：

- `GWM FALSE`，不调用 MODFLOW；
- `DAMS FALSE`、`WATERUSE FALSE`、`IRRIGATION FALSE`、`EFR FALSE`；
- 不提供 routing external discharge forcing，`ROUTING_FORCE FALSE`；
- 第一层 land-surface smoke test 使用 `ROUTING FALSE`，先隔离 VIC 能水量问题；
- land-surface 通过后才做 `ROUTING TRUE` 的 routing-integration smoke；仍保持 `ROUTING_FORCE FALSE`。

这两个 smoke 是不同 gate，不允许一次性把 routing、MODFLOW 和 energy-balance 问题混在一起。

## 3. 源码确认的 simulation-option 语义

### FULL_ENERGY

`FULL_ENERGY TRUE` 启用完整能量模式，并使 `put_data.c` 计算可输出的 `OUT_ENERGY_ERROR`：

`net radiation - latent - sensible - ground/soil heat terms + snow terms`

因此验收必须显式输出 `OUT_ENERGY_ERROR`；只看程序是否结束不算能量守恒验收。

### CLOSE_ENERGY

源码注释明确：

- `TRUE`：迭代 canopy/ground 等温度以最小化整柱能量误差；
- `FALSE`：不做总柱闭合迭代，使用前一步通量估计并报告误差。

`vic_init.c` 在 `CLOSE_ENERGY FALSE` 时直接将 `MAX_ITER_GRND_CANOPY=0`。因此“严格闭合试验”必须包含 `CLOSE_ENERGY TRUE`。但 TRUE 可能暴露温度求根不收敛，不能用 `TFALLBACK TRUE` 静默掩盖后直接宣布通过。

### QUICK_FLUX / QUICK_SOLVE / EXP_TRANS / NOFLUX

- `QUICK_FLUX TRUE` 使用 Liang et al. (1999) 近似地表热通量，并强制 3 个 thermal nodes；不能同时使用 `IMPLICIT TRUE` 或 `EXP_TRANS TRUE`。
- `QUICK_FLUX FALSE` 使用显式有限差分 soil thermal solution，是严格候选路线。
- `QUICK_SOLVE TRUE` 是迭代阶段近似、最终步显式的折中；当 `QUICK_FLUX FALSE` 时要求 `NOFLUX FALSE` 且 `EXP_TRANS FALSE`。
- `EXP_TRANS TRUE` 使用指数 thermal-node grid；需要参数 `dp` 与 node 几何满足源码初始化约束。
- `NOFLUX` 控制 soil thermal column 底边界。它不是“能量是否守恒”的开关，必须作为边界条件选择单独记录。

第一轮 smoke 不应凭偏好锁死这些组合，而应比较：

1. legacy-fast：`QUICK_FLUX TRUE`；
2. strict-explicit：`QUICK_FLUX FALSE`, `QUICK_SOLVE FALSE`；
3. 如果稳定性/耗时需要，再测 `QUICK_SOLVE TRUE` 的折中组合。

### FROZEN_SOIL 与 fs_active

`FROZEN_SOIL TRUE` 只有在 cell 的 `fs_active` 为真时才激活冻结土壤物理。旧参数文件的 `fs_active` 是 0，因此仅在配置里打开 `FROZEN_SOIL` 不会得到全球冻土模拟。

在生成科学合理的 `fs_active` 规则与验证图以前：

- baseline smoke 暂用 `FROZEN_SOIL FALSE`；
- frozen-soil 必须成为独立 sensitivity/gate；
- 不得把“开关 TRUE 但所有 cell inactive”写成已启用 frozen soil。

## 4. forcing 对时间步的硬约束

现有 5′ WFDE5 文件（例如 1979 precipitation）每年只有 365 个 time records，global attribute 明确为 hourly values 聚合后的 daily forcing。七个变量 `tair/prec/psurf/swdown/lwdown/vp/wind` 均有 1979 文件，但完整年份、时间轴和值域仍需统一 inventory。

这意味着：

- 当前 forcing 原生支持 `MODEL_STEPS_PER_DAY 1`；
- 不能把 daily mean/total 简单复制成 3-hourly forcing，并宣称得到更严格的能量模拟；这会伪造日变化循环；
- `SNOW_STEPS_PER_DAY` 可在 daily land step 内子步进，但不能恢复已丢失的 shortwave、temperature 等日变化；
- 若 strict-energy 对日变化敏感，真正的解决方案是另建 subdaily WFDE5 forcing 产品，而不是配置层插值伪造。

因此首轮 smoke 的目的，是评价“daily forcing + full energy + closure iteration”在当前资料条件下能否数值稳定及其闭合误差；它不是 subdaily energy simulation 的替代品。

## 5. smoke-test 矩阵（顺序执行）

### Gate E0：preflight（不运行 VIC）

- 源码 commit、build features、MPI/NetCDF 版本记录；
- parameter/domain/forcing 的 schema、坐标、mask、calendar、time coverage；
- `avg_T`, `dp`, thermal nodes 所需 soil variables 全部有效；
- 输出配置中明确请求 water/energy balance 与温度 fallback diagnostics；
- 确认无 MODFLOW plugin、无 external discharge forcing。

### Gate E1：极小空间、短时间启动

- 选择热带湿润、干旱、寒区、高山、积雪区的代表 cell/tile；
- 每组先跑 10–31 天；
- `FULL_ENERGY TRUE`, `CLOSE_ENERGY TRUE`；
- 比较 legacy-fast 与 strict-explicit；
- 第一轮 `TFALLBACK FALSE`，让不收敛直接暴露；调试分支才可临时 TRUE，并必须统计 fallback count。

### Gate E2：代表流域全年

- 至少包含 Amazon、Nile、Rhine、Mississippi、Ganges/Indus、Yangtze、Mackenzie 或同等气候区；
- 运行完整 1979 年，检查季节性、雪季和极端 forcing；
- 同时统计运行时间与内存，为全球生产估算成本。

### Gate E3：1979–1983 spinup cycle

- 以 1979-01-01 至 1983-12-31 为一个循环；
- cycle 1 的末状态作为 cycle 2 初状态，必要时进入 cycle 3；
- 比较每个 soil layer 的 storage、SWE、soil temperature，而不是只看全局平均 soil moisture；
- 达到预先锁定阈值才停止，不能硬编码“跑两遍必然收敛”。

### Gate E4：全球短期，再进入正式 spinup

- 先全球 1 个月与 1 年；
- 只有在失败 cell、energy error、fallback、NaN/Inf、water balance 全部通过后，才提交全球 5 年循环。

## 6. 必须输出和汇总的诊断

- `OUT_ENERGY_ERROR`；
- `OUT_WATER_ERROR`；
- net shortwave/longwave、latent、latent sublimation、sensible、ground flux；
- snow flux、refreeze energy、advection、storage-change terms；
- surface/canopy/soil-node temperature；
- soil liquid/ice moisture、SWE；
- temperature fallback flags/counts（若 driver 支持历史输出；否则解析 log 并补 manifest）；
- 每次运行的 exit code、wall time、peak memory、失败 cell 坐标。

报告至少给出 mean、median、p95、p99、max absolute error、超过阈值面积比例和空间图。面积统计必须按 grid-cell area 加权。

## 7. 当前不能提前锁定的项目

以下内容必须等 E1/E2 证据后选择，不能由另一台 HPC 的 agent 自行猜测：

- strict-explicit 是否使用 `EXP_TRANS TRUE`；
- thermal node 数量与 `dp` 组合；
- `NOFLUX` 底边界选择；
- 是否允许 `TFALLBACK TRUE` 进入正式生产；
- energy-error 和 spinup convergence 的最终数值阈值；
- 是否值得另建 subdaily forcing 产品；
- frozen-soil 的 `fs_active` 规则。

执行 agent 到达这些决策点时，必须提交对比表和地图并等待项目负责人确认。

