# 任务：修 MODFLOW 耦合插件 FOC 通路的五个缺陷（代码侧）

背景：全球 VIC-WUR × MODFLOW 全耦合（FOC）2026-09-13 在 Snellius 首次跑通单月 smoke
（作业 26645008）并做了逐格量化（`docs/MODFLOW_耦合FOC_验收_20260913.md` §2、§5）。
通路能跑，但五处代码问题使回写 VIC 的毛管上升在量上不对。按 ADR-0003，运行侧 agent
不改 VIC 源码，只量化并写本任务书；请在 `wur-wsg/VIC` 仓库 `vic/plugins/modflow/`
修复、加测试、给出新 SHA，运行侧按 SHA 部署。

基线：`e083c9f3`（Snellius 生产检出 `code/VIC-e083c9f3`）。EVT 的时间单位换算
`5515998e` 已在其中，**不要动** `daily_volume_rate_to_monthly_depth` 与 `modflow_rate_to_vic_discharge`。

> **2026-09-13 22:30 更新**：第 1 条（含第 3 条里「封顶写进缺席 tile」的部分）已由负责人指示在
> `fix-restart-luapply-snow-state` 分支修复并推送：`64ea9129`，附单元测试
> `vic/plugins/modflow/tests/test_update_statefile.py`（守恒、封顶、缺席 tile、其他雪带）。
> Snellius 已按 SHA 部署为 `code/VIC-64ea9129`（只改 Python，二进制沿用 `e083c9f3` 的构建，
> fingerprint 里写明）。
>
> **2026-09-15 更新**：负责人指示「先修了再推生产」，第 2、3（其余部分）、4、5 条也已修：**`39e21ff5`**
> （同一分支；`get_cpr_param` 乘 `cellarea/(delrow×delcol)`；`update_statefile` 逐雪带、只封顶本月有毛管上升的格、
> 不碰缺席 tile/带；`get_cpr_array` 浮点）。单元测试扩到逐带守恒、封顶范围、填充模式。Snellius `code/VIC-39e21ff5`。
> **毛管文件换回物理速率的 v2**（v3 与修后插件同用会缩放两次）。本任务书的五条至此全部关闭，仅留作记录。

## 1. `update_statefile`：每个 tile 加了 `cpr × Cv`，格平均只加了 `cpr × ΣCv²`（已修，`64ea9129`）

`vic_runner.py:403`：`cpr_mm_month_input = np.expand_dims(cpr_mm_month, 0) * cv`，
然后 `state_new[:, 2] = state[:, 2] + cpr_mm_month_input`。VIC 状态里
`STATE_SOIL_MOISTURE(veg, band, layer, lat, lon)` 是 **tile 自己的 mm**，格平均 = Σ Cv × tile。
所以格平均只加了 `cpr × ΣCv²`。实测（smoke 月）：加进土柱 1.274e10 m³，EVT 抽走 1.663e10 m³，
差 23.4%；逐格 `加入/抽走 = ΣCv²` 在 59,935/59,955 格严格成立，最小 0.177。
**修法**：每个存在的 tile（Cv > 0）加 `cpr`，不乘 Cv。

## 2. `get_cpr_param`：EVT 速率没按 DIS 方格缩放（必修）

`config_module.py:239` 的 DIS 是每格一致的 `clonemap 像元 × 111 km = 9,250 m` 方格。
补给在 `recharge_inp = rch × cellarea/(delcol×delrow)` 里做了缩放，
`get_cpr_param()`（`config_module.py:592`）把 `cprate` 原样交给 EVT 包。MODFLOW 按 85.6 km² 抽水，
`get_cpr_array` 再按真实面积换算深度，返还 VIC 的毛管上升 = 物理速率 × 85.6 km²/真实面积
= 1/cos(纬度)，81°N 放大 6.7 倍（实测导出/(cprate×31) 最大 6.72，最大 57.5 mm/月，参数上限 8.6）。
**修法**：`rate × self.paths.cellarea/(self.delcol×self.delrow)`，与 `recharge_inp` 对称。
运行侧临时用 `capillary_rise_oc_v3.nc` 在输入里预乘了同一因子（`build_coupled_capillary.py
--scale-rate-to-dis-cell`）；插件修好后**要换回未缩放的 `cprate`**（v3 里的 `cprate_physical`），
否则会缩放两次。请在修复说明里写明这一点。

## 3. `update_statefile` 的封顶写进了不存在的 tile，并且对没有毛管上升的格也动手

`vic_runner.py:434-438`：`for i in range(cv.shape[0]): state_new[i, layer][check] = max_moist[layer][check]`
对全部 14 个 veg 索引赋值，包括 Cv = 0、状态里是 `_FillValue` 的 tile → smoke 月有 9,441 个元素
从填充变成数值。同时 `checksaturation` 是全网格判断：213 个没有毛管上升、但 VIC 自己的
总含水（含冰）超过 `max_moist` 的格也被封顶、把「超出」推到上一层。
**修法**：只对 Cv > 0 的 tile 赋值；只对本月 `cpr_mm_month > 0` 的格做封顶；封顶时应比较
液态水而不是含冰总量（`STATE_SOIL_MOISTURE` 含冰），或者至少不把已有的超出当作本月的溢出。

## 4. 只改 snow band 0

`vic_runner.py:417/447` 用 `[:, 0, :, :, :]`。模板 `SNOW_BAND TRUE`，状态有 5 个带。
实测毛管格的 `AreaFract[0]` 中位 1.0、最小 0.9，所以影响小，但生产前应改成按带处理
（每个带都加，或按 `AreaFract` 分配）。

## 5. `get_cpr_array` 的整型数组

`mf_run.py:458`：`cpr_array = np.full((nrow, ncol), 0)` 是 int64，`flow * -1` 赋值时截断成整数 m³/d。
影响 5.5e-5，改成 `0.0` 即可。

## 验收

- 单元测试：一个 2×2 格、两 tile（Cv 0.7/0.3）、两雪带的合成状态，给定 `cpr`，断言
  格平均增量 = cpr、填充 tile 仍是填充、无毛管上升的格不变。
- 集成：用 `Simulation_focsmoke/`（POC 参照 `Simulation_rstA/`）重跑一个月，
  `scripts/modflow_steadystate/check_coupled_foc_smoke.py` 的 `water_added_equals_water_exported`、
  `state_nan_pattern_unchanged`、`no_cell_above_50_mm_month` 三项应为 true。
