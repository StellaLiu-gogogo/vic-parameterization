# Human-impact 线 smoke 测试设计（H-gates）

> 日期：2026-08-23
> 目的：为 human-impact 生产线（16-class bundle + WATERUSE/IRRIGATION/DAMS）
> 设计与 natural E-gates 同纪律的验证阶梯。natural 线（E1–E6/E5c）踩过的坑
> 在此全部前置为检查项，避免重付学费。
> 状态：设计稿，待负责人确认后排期。
> **2026-08-24 更新**：H0 已执行完毕，结果见
> [`HumanImpact_H0_preflight结果_20260824.md`](HumanImpact_H0_preflight结果_20260824.md)。
> 要点：A/B/E/G 通过；**C（veghist fcanopy floor）不通过**，修复已交办
> （`vic_coupled/prompts/prompt_hi_veghist_fcanopy_floor.md`）；
> 开放问题 #1 关闭——H1–H4 直接用 wateruse-aware decomposition
> （groups256 下 13.5% remote 链接会被**静默丢弃**，严禁用于 WATERUSE run）。

## 0. 组件现状（设计前提，来自各验收文档）

| 组件 | 状态 | 含义 |
|---|---|---|
| 16-class VersionA Option1 bundle（3 crop 类年内恒定 Cv + 月度管理植被） | **已验收** | H 线的参数底座 |
| water-use forcing/params/receiving network/专用 decomposition | **已验收，含小尺度 VIC smoke（两种 GWM 模式）** | WATERUSE 单件最成熟 |
| irrigation parameters `candidate_v1` | QA 过，**integration smoke 未做** | H 线最大的未知数 |
| dam parameter tiers v1 | 参数重建完成 | 未经运行验证 |
| dynamic crop Cv（Option1，2003–2022） | 已验收 | 年际切换与 natural dynCv 同机制 |

## 1. 与 natural 线的三个结构性差异（决定设计）

1. **16 类 ≠ 14 类**：state 的 veg_class 维不同 → **natural 的任何 spin-up 末态
   都不能 restore**。H 线 smokes 一律冷启动；H 生产需要自己的 spin-up。
2. **作物 Cv 年际切换幅度远大于 natural**（轮作/灌溉面积变化 vs 自然演替）→
   `lu_apply` 年际迁移被更用力地抽签。**natural E5c 发现的雪 pack 热容近零
   除法记账爆点**（`Natural_luapply…机制分析_20260823.md`）在 H 线命中概率
   显著升高。**强烈建议其 §5.3 加固补丁随下一个 SHA 落地后再跑 H2+**。
3. **多插件耦合顺序**：irrigation 产生需求 → wateruse 取水满足 → dams 改变
   可用水。逐级开启才能把失败定位到单一插件。

## 2. Gate 阶梯

### H0 — 离线契约 preflight（0 SBU，全部可现在做）

每一条都对应 natural 线一次实际失败：

| 检查 | 对应的坑 |
|---|---|
| 16-class bundle 过 `check_parameter_bundle.py`（Nveg 规则按 `Nveg<=count(Cv>0)<=Nveg+Nbare`） | E1 前的两次误写 |
| **crop dynCv ∪ 检查**：任一年 `dynCv>0` 但 bundle 未分配瓦片 → 必炸 `lu_force.c:86`（工具：`check_dyncv_compat.py` 改 16 类） | bundle v3 的由来（原 187k 格点） |
| 月度管理植被 `fcanopy` 下限 **严格 >1e-4（用 1.001e-4）** | E5a 首跑 5,900 万 WARN |
| 所有 plugin forcing **按年分文件** `%s%4d.nc` 且首时刻=气象强迫 | E5b 两次秒败 |
| `PLUGIN_FORCE_TYPE` 5-token（TYPE ncvar FREQ path） | E5b 首败 |
| **decomposition 相容性**：routing 要 FILE/groups256，water-use 有自己的专用 decomposition（v1.0.0_20260817）——`DECOMPOSITION` 是全局唯一选项，需确认 groups256 是否满足 remote-withdrawal 的 receiving-network 约束（供-受格点跨 rank 时 `wu_remote` 的 MPI 行为），或需要合并两约束重制分解文件 | 新风险，H 线特有，**必须先离线判定** |
| dam/irrigation/wateruse 参数文件的变量名与插件读取名逐一比对 | — |

### H1 — WATERUSE（+routing），全球 2003-01 一个月

- 配置：E4b 生产基线 + routing(FILE) + `WATERUSE TRUE`（先 `GWM FALSE`，
  与已过的小尺度 smoke 同构放大）。
- 验收：0 ERROR/NaN；**部门预算闭合**：withdrawal ≤ demand、
  consumption ≤ withdrawal、`LOCAL/REMOTE_WITH` 逐部门量级 vs forcing 对账；
  EE/WE 走 A/B 双线。
- 通过后同配置跑 2003 全年看季节性。

### H2 — +IRRIGATION（关键 gate：从未集成过）

- 先 **2003-07 单月**（北半球灌溉峰）再 2003 全年。
- 验收：灌溉只发生在 class 14/15 瓦片；paddy 蓄水在物理界内；
  `IRR demand → WU withdrawal → 消耗` 三级预算闭合；灌区土壤水异于 H1
  而非灌区 bitwise 接近 H1（隔离性检查）；EE/WE 双线。
- 前置：irrigation forcing 拆年文件；建议 lu_apply 加固补丁已合入。

### H3 — +DAMS，全球 2003 全年

- 验收：库容全程 ∈ [0, cap]；出库非负；**有坝/无坝对照**下游 discharge
  差异空间上局限于坝下游（用 routing_basin 变量做归属检查）；
  年末库容不漂移出合理带。

### H4 — 全配置 human-impact 组合年（=H 线的 E5c）

- 16-class bundle + 月度管理植被(FROM_VEGHIST) + crop dynCv(LANDUSE) +
  routing + WATERUSE + IRRIGATION + DAMS，2003–2007 五年，冷启动。
- 验收：A/B 双线逐年无漂移；年际 Cv 切换步的 lu_apply 告警计数/幅度监测
  （natural 的教训固化为标准监测项）；全部门水预算年表；成本/体积记录。
- **通过 = H 线锁定生产候选配置**，之后才谈 H spin-up 与生产。

## 3. 成本量级（按 natural 实测外推）

| 项 | 估计 |
|---|---|
| H0 | 0 SBU（离线） |
| H1/H2/H3 单月 smoke | 各 ~200 SBU |
| H1–H3 全年 | 各 ~350–500 SBU |
| H4 五年 | ~2,000 SBU |
| 合计到 H4 | **< 5,000 SBU（预算 <1%）** |

## 4. 开放问题（负责人/参数侧）

1. wateruse 专用 decomposition 与 routing groups256 的合并策略（H0 判定后定）。
2. H 线生产是否 GWM=TRUE（与耦合路线联动；wateruse smoke 已验证两种模式）。
3. dams 的 EFR 联动（`EFR` 插件本轮是否入列，还是留待生产后）。
4. crop 灌溉需求与 MIRCA 月历的年份覆盖 vs 生产时段。
