# Natural：lu_apply 年际切换单格点 EE/WE 爆点机制分析（E5c，2026-08-23）

对象：Gate E5c-r2（job 25969481，binary `f2f2dbde`）中 50.5417°N/−124.3750°W
（BC 海岸山脉）在首次 dynamic Cv 年际切换出现的 `OUT_ENERGY_ERROR = −1.206e8
W/m²`、`OUT_WATER_ERROR = −2.871e6 mm` 单月非物理值（2003-12 记录，次月恢复，
后续三次切换零复发）。任务书：`vic_coupled/prompts/prompt_luapply_transition_cell_blowup.md`。
本分析在 WUR 侧对 `f2f2dbde` 源码做的纯代码取证（Snellius 数据本地不可达），
结论按 **已确定 / 已排除 / 候选（无法判定）** 分级。

## 0. 结论摘要

1. **时序（已确定）**：切换发生在 **2004-01-01 的第一个时步**，且该时步的
   诊断量**归入 2003-12 月记录**——不是 12 月内发生了什么，而是月聚合的
   桶边界把新年第一步算进上月。异常就是这一个时步。
2. **机制入口（已确定，函数/分支级）**：`lu_apply` 状态迁移中**唯一**能产生
   无界数值的运算是 `distribute_energy_balance_terms` 把混合后的雪 pack 能量
   除以**近零的 pack 热容**（`get_heat_capacities` 中
   `snow_pack_capacity = CONST_VCPICE_WQ × (snow_ice − SNOW_MAX_SURFACE_SWE)⁺`）。
   当迁移把阈值（0.125 m SWE）上下两侧的瓦片混合、混合后 `snow_ice` 恰落在
   `0.125 + ε`（ε 可小到 1e-9 m 量级）时，捐出方的整段 pack 冷含量被记到一个
   近零质量的 pack 层上 → `pack_temp` 达 −1e7…−1e9 °C 量级的非物理强度量。
   其余一切重分配都是有界凸组合，已逐项排除（§2）。
3. **是纯记账，不是水/能量真实穿越（已确定）**：`OUT_*_ERROR` 是 `put_data`
   的残差诊断，不回写状态。−2.9e6 mm 不对应任何真实 2,871 m 水柱：所有
   广延量（swq、moist、ice 等）的迁移逐项有界（≤ 捐出方最大状态值），格元
   总储量守恒到告警级。巨值来自"病态强度量 × 后续被重算的质量"进入单步
   通量诊断（§3）。真实状态损伤上界为该瓦片实际雪储量/冷含量（格元均值
   ≲ 10 mm / 数十 W/m² 一步),且雪模块每步从"能量/质量"重导温度并带多个
   钳制分支,状态一日内自愈——与"次月完全恢复"一致。
4. **只此一格、只在首次（已确定为测度问题,非结构问题）**：需要同时满足
   (a) 某接收瓦片混合后 snow_ice 落进阈值上方 ~1e-9…1e-6 m 的窄带,
   (b) 捐出方带深厚冷 pack,(c) 当步有液态水/降雪供质量重算放大。E5c 4 次
   切换 × 219 万格点共 ~876 万次抽签,命中 1 次。t0 的静态→动态首跳
   （2003-01-01,`current==0` 也触发 `lu_apply`）因冷启动无雪而零风险,
   后续三次未复发是概率,不是免疫。
5. **生产判定：可容忍,不必为此阻塞 41 年提交**;但需三件配套：切换步
   监测（§5）、生产 2003-01-01 静态→动态跳变的专项检查（spun-up 深雪 +
   最大 ΔCv,单次暴露最高）、以及 Snellius 侧两项廉价验证（§6,其一
   只读现有输出,零成本）。加固补丁设计见 §5.3,建议随下一个 SHA 走,
   不动 `f2f2dbde`。

## 1. 时序判定（任务书 §1.4，已确定）

- 触发步：`plugin_start_forcing`（`plugin_forcing_utils.c:229-233,251-255`）
  在 `dmy[current].year != dmy[current-1].year` 的**新年第一步**置
  `forcerun[FORCING_CV]`；`vic_force()`（每步物理之前）→ `plugin_force()` →
  `lu_forcing()` → `lu_apply()`。即状态迁移发生在 2004-01-01 首步的物理
  计算**之前**，该步物理随后就在迁移后的状态上运行。
- 归属：月聚合闹钟 `reset_alarm`（`alarms.c:52-84`，FREQ_NMONTHS 分支）把
  下次写出定在 `月初 + 整月`，即**下月第一条记录**；而 `agg_stream_data`
  （`agg_data.c`）先把当前步累进桶再触发写出。所以"2003-12"月记录覆盖
  记录序列 `12-02 … 01-01`（日步长时 31 条），**末条恰是切换步**；
  "2004-01"桶从 01-02 起。异常落在 12 月、1 月干净，与"单步异常 + 一日内
  自愈"完全自洽。
- 幅值反推：`OUT_WATER_ERROR`/`OUT_ENERGY_ERROR` 默认 `AGG_TYPE_AVG`
  （`vic_history.c:get_default_outvar_aggtype`）。按日步长 31 条平均，
  单步值 ≈ EE −3.7e9 W/m²、WE −8.9e7 mm（若 3 小时步长则 ×248，
  −3.0e10 / −7.1e8）。

## 2. 机制：入口定位与排除清单

### 2.1 已排除

- **广延量重分配失界**：`distribute_water/carbon/energy_balance_terms` 的
  set 公式 `new = own×red_frac + pool×add_frac`，接收方 `red_frac =
  Cv_old/Cv_new < 1`，`pool×add_frac ≤ max(捐出方状态)`（因 Cv_avail =
  总增量 = 总减量）。任何 swq/moist/Wdew/ice/能量的**量**都有界，储量
  不能跳变。
- **土壤节点温度**：`node_capacity = Cs_node×dz_node`，Cs_node 有下界
  （干土热容 ~1e6 J/m³/K），混合比值上界 ~3×，温度有界。
- **雪表层（surface）温度直接失界**：surf 热容 = `VCPICE×min(snow_ice,
  0.125)`。分子（surf 能量混合）与分母（质量混合）是同权线性组合，
  min() 截断只会让分母相对偏大（捐出方深雪时能量被 0.125 截断而质量不
  截断）→ 混合温度有界于捐出方温度范围。
- **雪密度/深度、eff_sat、zwt 等派生量**：`calculate_derived_water_states`
  里全部有界（密度 ≤0 时重置为新雪密度）。
- **`Cv_new`/`Cv_avail` 除法**：受 `MINCOVERAGECHANGE=1e-5` 与
  "总增=总减"约束，放大系数有界。

### 2.2 已确定的唯一入口：pack 热容 ε 除法

`vic/plugins/landuse/src/lu_support.c:60-89`（`get_heat_capacities`）+
`vic/plugins/landuse/src/lu_apply.c:710-714`：

```
snow_ice  = swq − surf_water − pack_water            （水量迁移后的新值）
pack_cap  = CONST_VCPICE_WQ × (snow_ice − 0.125)⁺    （≈2.1e6 × ε，可任意小）
pack_temp = new_pack_tempEnergy / pack_cap           （lu_apply.c:712-713）
```

pack 能量按瓦片分层混合：深雪捐出方的 pack 冷含量（可达 −1e5…−1e7 J/m²
级）不随混合后总冰量跨过 0.125 阈值而消失,但 pack 热容随 `(snow_ice−0.125)⁺`
可**催化式相消**到近零。ε = 1e-9 m 时 `pack_temp ~ −1e7…−1e9 °C`。
两层雪方案的 0.125 m 固定阈值是**非线性点**,整个迁移里只有这里能把有界
能量变成无界强度量。surf 侧对称分支（`lu_apply.c:721-724`）经 §2.1 论证
安全;热容为 0 时的负能量分支（`lu_apply.c:715-719, 725-729`）会**静默
丢弃冷含量**——有界、纯泄漏,是日志里 7,790 条 "Energy balance error
[… J m-3]"（`lu_apply.c:1127`）的主要来源。

### 2.3 放大与注入（候选路径,精确序列无法判定）

强度量本身不进出账;爆点需要"病态温度 × **重算后的质量**"。同步
`snow_melt`（`vic/vic_run/src/snow_melt.c`）内至少三条具体路径：

- **冷含量重乘**（`snow_melt.c:411-426`）：pack 液态水全部重冻分支把
  `PackSwq += pack_water` 后按 `PackCC = PackSwq_new × VCPICE × pack_temp`
  重算——ε 质量长成实质量,能量被放大 `pack_water/ε` 倍（1e5–1e7×）。
- **层间重划分**（`snow_melt.c:456-477`）：步末 surface/pack 重划分把
  pack CC 按质量比转移;其中 `snow_melt.c:467-473` 在 `PackSwq <
  (0.125 − SurfaceSwq)` 时**超额转移**（转移比 >1,PackSwq 可变负、
  CC 变号）,可把病态冷含量灌进 surf_temp。
- **地表能量平衡引用**：`snow_melt` 之后同步的土壤/雪面能量平衡
  （`calc_surf_energy_bal`,含 `OldTSurf` 差分项
  `DeltaColdContent = VCPICE × SweSurfaceLayer × (TSurf−OldTSurf)/Dt`,
  `SnowPackEnergyBalance.c:252-253`）把病态温度乘在实际雪面质量上 →
  单步 1e9–1e10 W/m² 级通量残差;`svp(T)` 在 T→−∞ 渐近 ~1.9e7 kPa
  （有限,与全程 0 NaN 一致）,经 latent/sublimation 通道给出
  1e7–1e8 mm 级的水量记账残差。

量级核对：`|EE_step| ≈ 3.7e9 W/m²` 需 |T| ~ 1e9 K × 0.125 m 雪面质量;
`|WE_step| ≈ 8.9e7 mm` 与 esat 渐近值驱动的升华通量同量级。两个观测值
可由**同一个**病态温度解释,不需要两个独立巧合。

### 2.4 自愈（已确定存在多重钳制;实际走哪条无法判定）

`snow_melt` 每步从 `CC/质量` 重导温度（:153-163）,并有 pack 温度熟化
钳制（:434、:419-421）、swq=0 全清零（:486-489,`solve_snow.c:466-482`）、
薄雪转地面能量平衡（:322-324）等分支。观测（1 月均值 0.053 W/m² 正常、
TFALLBACK 计数无异常年、无复发）表明病态状态在切换当日内被清除,
残余 ≤ 1.6 W/m²·步。

## 3. "状态污染 vs 纯记账"判定（任务书 §2）

- `OUT_WATER_ERROR`/`OUT_ENERGY_ERROR` 在 `put_data.c:536-577` 是
  通量−储量变化残差,**纯诊断,不回写**。
- 真实损伤三种,全部有界：(a) "soil is full" 丢水（`lu_apply.c:429`,
  49,538 条,单条 mm 级）;(b) 零热容负能量丢弃（§2.2,冷含量级）;
  (c) 病态温度存续期间(≤1 日)的非物理通量对状态的实际改动,上界为
  该瓦片真实雪储量(Cv ~3% × 数百 mm → 格元均值 ≲10 mm)。
- 因此 −2.9e6 mm 不需要"来自某个状态量"——它不是水,是残差诊断被
  单步病态通量污染。**该月该格点的所有输出量均不可用,相邻月可用。**

## 4. 为什么只此一格、只在首次（任务书 §3)

命中条件是三重巧合(§0.4),核心是 ε 窄带的测度:按 ε<1e-6 m 命中即
爆估算,单次"格点×切换"命中率 ~1e-7 量级,E5c 876 万次抽签出 1 次,
数量级自洽。首次(2003→2004)与后续三次没有结构差异——纯抽签。真正
结构上安全的只有 t0 冷启动首跳(无雪)。**推论:生产在任何一个年际
切换步都可能复现,且 2003-01-01 静态→动态跳变(spun-up 深冬雪 + 全序列
最大 |ΔCv|)是单次暴露最高的一步。**

## 5. 生产判定与配套(任务书 §4)

### 5.1 判定

**可容忍,不为此改 `f2f2dbde`、不阻塞 41 年提交。** 理由:单步、自愈、
纯诊断污染、预期发生量小。暴露量:17 次切换 × 2.19M 格点 ≈ 3720 万次
抽签,按 E5c 频率期望 **~4 个格点月**(泊松,95% 区间约 0–10)。每个
事件污染 1 个格点月(切换年前一年 12 月记录,或波及次年 1 月),
掩膜即可,不影响任何流域/全球尺度统计。

### 5.2 监测方案(生产必配)

1. **日志侧(在线)**:每个切换步后统计 `lu_apply` 两类告警的条数与
   **最大幅值**(告警自带数值):
   - `Could not redistribute … since soil is full`:基线 ~12k 条/切换
     (E5c 49,538/4),单条 >100 mm 告警;
   - `Energy balance error [X out of Y J m-3] for cell`:基线 ~2k 条/切换,
     X 超过 Y 的 10 倍或绝对 >1e4 告警。
2. **输出侧(逐年后处理)**:对每个切换年,扫描前一年 12 月与当年
   1 月两条月记录:`|OUT_ENERGY_ERROR| > 5 W/m²` 或 `|OUT_WATER_ERROR|
   > 1 mm` → 记录格点并掩膜;同时扫 `OUT_SNOW_PACK_TEMP`/
   `OUT_SNOW_SURF_TEMP < −100 °C`(病态温度的直接指纹,若这两个量在
   输出列表里)。
3. **专项**:生产过 2003-01-01 切换步后,立刻跑一遍上述两项再放行
   后续队列(切换步在日志里可按 `lu_apply` 告警爆发定位)。

### 5.3 加固补丁设计(可选,走新 SHA,非本次交付)

`get_heat_capacities`:`snow_pack_swq < PACK_MIN_SWQ`(建议 1e-4 m =
0.1 mm SWE)时按 0 处理;同时把 `distribute_energy_balance_terms` 的
零热容分支改为**双向**转移(负能量也并入 surf → 土壤节点 0,而非丢弃,
顺带修掉 §2.2 的冷含量泄漏)。位改动论证:该分支只在
`0 < pack_swq < 阈值` 的瓦片上激活——除病态窄带与极少量良性薄 pack
格点外全域 bitwise 不变;验收照 `prompt_rout_balance_tolerance_fix.md`
模式:E5c 同配置重跑,(1) 目标格点 2003→2004 无异常且守护触发,
(2) 全域 diff 仅限守护触发格点(触发处打印 cell id 以枚举),
(3) 触发格点数 ~1e1–1e3 量级。

## 6. Snellius 侧验证清单(下次上机执行;scratch 清理线 ~2026-09-06)

1. **零成本(只读现有输出,先做)**:从
   `/scratch-shared/sliu/e5/result_e5c/e5c.2003-01.nc` 抽取该格点
   2003-11 / 2003-12 / 2004-01 三条记录的**全部变量**。预期指纹:
   12 月 `OUT_SNOW_PACK_TEMP`(或 SURF_TEMP)出现 ~ −1e5 量级以下的月均、
   `OUT_DELTACC`/`OUT_SNOW_FLUX`/`OUT_DELTAH`/`OUT_LATENT_SUB`/
   `OUT_SUB_SNOW` 中若干项与 EE/WE 同量级爆表,而 `OUT_SWE` 前后连续。
   若 `OUT_SWE` 也爆表,则 §2.1 的有界性结论被证伪,需重查。
   **同时把该格点全 60 月列拷出 scratch 存档。**
2. **单格点小域复现(几分钟)**:照 `simulations/e4a/domain_akmin.nc`
   做法裁 box,E5c 同配置跑 2003-10-01→2004-02-28,在
   `distribute_energy_balance_terms` 的除法前加 3 行 fprintf(iVeg、
   `snow_pack_capacity`、除后温度),预期切换步出现
   `snow_pack_capacity < ~1e-2 J/m²/K` 的接收瓦片。这一步同时确定
   具体瓦片/雪带与 §2.3 的实际分支序列。

## 7. 附带发现(顺手记录,均非本次爆点主因)

- `lu_apply.c:440,571,883`:守恒检查用 `abs()`(int 截断)比较 double,
  <1 mm 的失衡永远过检——内部致命检查形同虚设,守恒实际由外层
  log_warn 兜底。
- `snow_melt.c:467-473`:重划分在 `PackSwq <` 表层亏空时超额转移,
  `PackSwq` 可变负(上游 VIC 既有问题,本机制的放大器之一)。
- `lu_apply.c:298`:`check_alloc_status(Cv_change, …)` 检查了错误指针
  (应为 `Cv_change_tmp`),纯笔误。
- **人类活动配置隐患**(武装条件:`IRRIGATION TRUE` **且**显式设
  `PBARE`(非默认,`lu_apply.c:308-309` 守卫)**且** dynamic Cv):
  paddy 步骤把 paddy+paddy-bare 组的水在组内闭环重分配并将其
  `Cv_change_tmp` 清零,主水量步用 `Cv_change_tmp`,而能量/碳仍用原
  `Cv_change`——水与能量迁移权重不一致,§2.1 的表层温度有界性证明失效
  (可收到能量而不收到对应质量,不再需要 ε 巧合即可产生非物理雪温);
  且当组内只有捐出方无接收方(如 paddy-bare 缩减而当格无 paddy 增长)时,
  组内收集的水**整体丢弃**,经外层守恒检查:差 ≥1 mm 触发 `log_err`
  **致命崩溃**,<1 mm 因 `abs()` int 截断**静默丢失**。NAT 系列无感
  (IRRIGATION 关),当前 HUM 系列 static Cv 也无感(lu_apply 不运行);
  **HUM 开 dynamic Cv 的 gate 之前必须评估**:要么不设 PBARE(paddy
  分支惰性,权重自动一致),要么先修代码(能量/碳同权重 + 无接收方时
  把捐出量退回主重分配)。
