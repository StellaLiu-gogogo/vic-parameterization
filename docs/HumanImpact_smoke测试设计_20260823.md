# Human-impact 线 smoke 测试设计（H-gates）

> **全线现状与交付物索引见
> [`HumanImpact_H线总览_20260826.md`](HumanImpact_H线总览_20260826.md)。**
> 本文是设计稿，记录各 gate 的判据与排期理由。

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
| water-use forcing/params/receiving network/专用 decomposition | **已验收，含全球 5′ 32-MPI VIC smoke（两种 GWM 模式均过）** | WATERUSE 单件最成熟 |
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

### H1 — WATERUSE（+routing），全球 1979-01 一个月　【✅ 已通过，2026-08-24】

> 验收：[`HumanImpact_H1_WATERUSE验收_20260824.md`](HumanImpact_H1_WATERUSE验收_20260824.md)（job 26006279）
> remote withdrawal 占取水量 17.25%/193,310 格点；EE/WE 与 E6 对照逐位相同；
> 遗留 GWM=TRUE 臂待跑。

**2026-08-24 修订：改用 14 类自然 bundle、时段对齐 E6，以取得严格单变量对照。**
原设计写的是「E4b 基线 + 2003-01」。改动理由：E6 的配置与输出都还在 Snellius
（`/scratch-shared/sliu/e6/result_smoke/e6_smoke.1979-01.nc`），直接沿用 E6 配置、
同时段、同 bundle，**只开水资源利用这一件事**，就得到现成的严格单变量对照；
一旦出问题责任方唯一。16 类 bundle + 月度管理植被 + 动态 Cv 整体后移到 H2。

- 站点：**Snellius**（负责人 2026-08-24 定：所有 smoke 只在 Snellius 跑，
  即使 Anunna 数据齐全零传输——已过的 water-use 全球 smoke 当初跑在 Anunna，
  但那里的二进制停在 2025-03 的 `23445ee3`，缺 `1b0597b9` 与 `f2f2dbde` 两个修复）。
- 配置：`/projects/0/prjs2087/vic/simulations/h1/global_h1.txt`
  作业：`run_h1.slurm`（32 MPI rank + 整节点内存，见脚本内说明）
- 关键开关：**`REMOTE_WITHDRAWAL TRUE` 必须显式写**。它默认 `FALSE`
  （`plugin_init_library.c:61`），不写则 remote withdrawal 关闭且
  `wu_init()` 根本不读 receiving network（`wu_init.c:348` 拿它当门）——
  整套 wateruse-aware decomposition 的工作全部落空，且不报错。
- 部门映射（沿用已过 smoke）：domestic→`MUN_*`、industrial→`MAN_*`、
  livestock→`LIV_*`；industrial 是 manufacturing+energy 合并，故 `ENE_*` 不挂载。
  注意 `wu_nonrenewable.c:45` 把 `WU_ENERGY` 排除在化石地下水取水之外，
  因此能源用水在 MAN 流里继承了制造业的非可再生取水权限（H1 无影响，
  `NONRENEWABLE_WITHDRAWAL` 保持 FALSE）。
- 验收：0 ERROR/NaN；**部门预算闭合**：withdrawal ≤ demand、
  consumption ≤ withdrawal、`LOCAL/REMOTE_WITH` 逐部门量级 vs forcing 对账；
  EE/WE 走 A/B 双线；**与 E6 对照**证明 forcing 真被应用（河道流量变化格点占比
  与量级，比照已过 smoke 的 78.1% / mean −0.019 m³/s）。
- 三个必须为零的告警签名（它们是 warning 不是 error，会被静默吞掉）：
  `No receiving cells were found`、`wu_set_routing_order made no progress`、
  `WU remote withdrawal skipped`。已写进 `run_h1.slurm` 的收尾扫描。
- 通过后同配置跑整年看季节性。

### H2 — 切换 16 类 bundle + 月度管理植被 + 动态 crop Cv　【✅ 已通过，2026-08-25】

> 验收：[`HumanImpact_H2_16class底座验收_20260825.md`](HumanImpact_H2_16class底座验收_20260825.md)
> （job 26011953 + 对照 26011954）三个作物类瓦片全部承载；有作物处状态变化是
> 无作物处的 6.9 倍；EE/WE 优于同期对照；water-use 闭合残差 2.1e-10。

H1 之后、灌溉之前的独立一级：只换参数底座，插件组合不变。这样"水资源利用
是否正常"与"16 类底座是否正常"两件事互不掩盖。

- 配置：H1 配置 + `PARAMETERS` 换 16 类 bundle v3 + `FCAN/LAI/ALB_SRC FROM_VEGHIST`
  + 月度管理植被 forcing + `LANDUSE_FORCE TRUE` + 动态 crop Cv（按年分文件）。
  时段改 2003-01（动态 Cv 最早年份）。
- 前置：**monthly veghist 的 fcanopy floor 必须已落地并通过 12 项验收**
  （见 `HumanImpact_veghist_fcanopy_floor修复_20260824.md`）。
- 验收：0 ERROR/NaN；`Nveg<=count(Cv>0)<=Nveg+Nbare` 运行期无报错；
  水/能量预算不劣于 H1；作物类瓦片确实被分配（逐类活动瓦片计数）。

### H3 — +IRRIGATION（关键 gate：从未集成过）　【✅ 单月已通过，2026-08-25】

> 验收：[`HumanImpact_H3_IRRIGATION验收_20260825.md`](HumanImpact_H3_IRRIGATION验收_20260825.md)
> （job 26012282 + 对照 26012283）灌溉严格局限于 class 14/15；**非灌溉格点与对照逐位相同**；
> 三级链条打通（IRR 部门取水 SURF/GW/REM 全部非零、对照全零），闭合残差 2.95e-11；
> EE 首次 A/B 双线均过。全年一对 26012528/26012529 进行中。
> **解读约束**：`OUT_REQUIREMENT` 可为负（土壤盈余），不可直接求和当需求，详见验收 §2b。

- 先 **2003-07 单月**（北半球灌溉峰）再 2003 全年。
- 验收：灌溉只发生在 class 14/15 瓦片；paddy 蓄水在物理界内；
  `IRR demand → WU withdrawal → 消耗` 三级预算闭合；灌区土壤水异于 H1
  而非灌区 bitwise 接近 H2（隔离性检查）；EE/WE 双线。
- 前置：irrigation forcing 拆年文件；建议 lu_apply 加固补丁已合入。

### H4 — +DAMS，全球 2003 全年　【❌ 首轮不通过，2026-08-25；需重跑】

> 验收：[`HumanImpact_H4_DAMS验收_20260825.md`](HumanImpact_H4_DAMS验收_20260825.md)
> （job 26017073 + 对照 26017074，2 h 18 m / 2 h 11 m，合计约 1,296 SBU）
> **6,294 个全球坝整年一步未运行**——冷启动 + 不跨年 ⇒ `op_month` 永远是
> `NODATA_DAM`，全球坝的激活条件 `month == op_month` 永不成立
> （`dam_register.c:324-353`、`dam_init_library.c:60`）。12 个月 GDAM
> storage 逐位不变、inflow/release 恒 0；**1 月两臂逐位相同**（本地坝也要到
> 2 月才激活）。测到的只有 1,640 个本地坝（占坝库容 1.4%）。
> 本地坝部分全部通过：库容边界 0 违例、出库非负、坝量零泄漏、
> 预算逐格点闭合到 float32 精度、下游归属成立（闭包内 max|ΔQ| 142 m³/s vs
> 闭包外 5.22）。
> 另查出**参数缺陷**：T3_extended 有 57 个格点各含两座坝，第二座在
> `dam_put_data` 里越界写且输出不可见（`nelem = 1`），需出 v2 合并。

- 验收：库容全程 ∈ [0, cap]；出库非负；**有坝/无坝对照**下游 discharge
  差异空间上局限于坝下游（用 routing_basin 变量做归属检查）；
  年末库容不漂移出合理带。
- **重跑经过**：重跑①（26043908 等，`f2f2dbde`）被 `lu_apply` 死区不对称中止
  （[分析](HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md)）；
  修复 `0ff3e996`（[文档](HumanImpact_luapply死区修复_20260826.md)）后
  重跑②（26052299/26052300/26052302）进行中。
- **重跑方案（见验收文档 §9）**：A = 从本次 2004-01-01 的 state
  `INIT_STATE` 重启跑 2004 全年（state 里已存有完整 12 个月的坝入流历史，
  `INIT_STATE` 会在首步触发 new_year → 全球坝按真实运行月激活），约 1,300 SBU；
  B = 2003–2004 两年冷启动只验收 2004，约 2,600 SBU。
- **预算口径**：坝的水量恒等式是
  `S(m) = S(m−1) + inflow − release − water-use 从坝取水`。
  漏掉最后一项会在约 1,540 个格点上报出虚假违例。

### H5 — 全配置 human-impact 组合年（=H 线的 E5c）

- 16-class bundle + 月度管理植被(FROM_VEGHIST) + crop dynCv(LANDUSE) +
  routing + WATERUSE + IRRIGATION + DAMS，2003–2007 五年，冷启动。
- 验收：A/B 双线逐年无漂移；年际 Cv 切换步的 lu_apply 告警计数/幅度监测
  （natural 的教训固化为标准监测项）；全部门水预算年表；成本/体积记录。
- **通过 = H 线锁定生产候选配置**，之后才谈 H spin-up 与生产。
- **⚠️ H4 查出的结构性约束（2026-08-25）**：冷启动的**第一年全球坝不工作**，
  第二年年初才凭第一年的入流历史算出 `op_month` 并激活。因此 H5 的 2003
  是坝的 spin-up 年而非被测年——要么按此解读逐年结果，要么把 H5 也改成从
  带坝历史的 state 重启。**H 生产线的 spin-up 必须开 DAMS**，否则生产首年同样空转；
  16 类 state 与自然线不互通，这份坝历史只能 H 线自己攒。

## 3. 成本量级（按 natural 实测外推）

| 项 | 估计 |
|---|---|
| H0 | 0 SBU（离线） |
| H1–H4 单月 smoke | 各 ~200 SBU |
| H1–H4 全年 | 各 ~350–500 SBU |
| H5 五年 | ~2,000 SBU |
| 合计到 H5 | **< 5,500 SBU（预算 ~1%）** |

## 3b. 配置文件约定（负责人 2026-08-24 定）

所有 smoke 的配置文件必须把 VIC 的**全部** simulation 选项写完整，
默认值也要显式写出并标 `# default`，便于逐项查验。
理由见 H1 的 `REMOTE_WITHDRAWAL`：依赖默认值会让一个决定性开关悄悄关闭。
选项与默认值来源：核心 `drivers/image/src/get_global_param.c` +
`drivers/shared_all/src/initialize_options.c` / `initialize_global.c`；
插件 `plugins/*/src/*_get_global_param.c` + `plugin_initialize_options()`。
禁用插件的**文件路径类**选项写成注释（写实值会触发路径校验）。

## 4. 开放问题（负责人/参数侧）

1. ~~wateruse 专用 decomposition 与 routing groups256 的合并策略~~
   **已关闭（H0 §F）**：直接用 wateruse-aware 版，无需合并重制。
2. H 线生产是否 GWM=TRUE（与耦合路线联动；wateruse smoke 已验证两种模式）。
3. dams 的 EFR 联动（`EFR` 插件本轮是否入列，还是留待生产后）。
   H4 首轮已按负责人决定保持 FALSE（`dam_register.c:361-363` 证实非必需）。
5. **H4 重跑取 A 案还是 B 案**（见 H4 节），以及 T3_extended v2（57 个双坝格点合并）
   是否作为重跑的前置。
4. crop 灌溉需求与 MIRCA 月历的年份覆盖 vs 生产时段。
