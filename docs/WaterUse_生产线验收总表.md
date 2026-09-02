# Water-use 生产线验收总表

> 日期：2026-08-18
> 范围：全球 5′ water-use forcing、water-use parameters、pumping capacity。
> 本文汇总各组件的状态、证据与遗留，是交接与验收的入口。

---

## 1. 组件状态一览

| 组件 | 版本 | 状态 | 证据 |
|---|---|---|---|
| remote-withdrawal receiving network | `v1.0.0_20260817` | **通过**（含 VIC smoke） | §3.1 |
| water-use 专用 decomposition | `v1.0.0_20260817` | **通过** | §3.1 |
| livestock demand / gwfrac / cons | `v1.1.0_20260818` | **通过** | §3.2 |
| domestic / industrial demand + cons | `v1.1.0_20260818` | **通过** | §3.3 |
| sectoral gwfrac（4 sector） | `v1.1.0_20260818` | **通过** | §3.4 |
| pumping capacity | 沿用 `datad002` | **沿用，非本项目重建** | §3.5 |
| irrigation parameters | `candidate_v1`（他人产出） | QA 通过，**integration smoke 未做** | §3.6 |
| 完整 forcing VIC smoke | — | **两种 GWM 模式均通过** | §4 |

---

## 2. 产品清单与路径

```
outputs/water_use/
├── receiving_network/v1.0.0_20260817/    18 MB   参数文件 + decomposition + Tessler delta
├── livestock/v1.1.0_20260818/           ~500 MB  demand / gwfrac / cons，1979-2100
├── sectors/v1.1.0_20260818/             1.5 GB   histsoc 1979-2021 + ssp126/ssp370 2022-2100
│                                                 domestic / industrial 的 demand 与 cons
│                                                 + 5' 人口 proxy 1979-2020
└── gwfrac/v1.1.0_20260818/              246 MB   4 个 sector 全期 + irrigation 静态场
```

每个版本目录含 `manifest_*.json`、`SHA256SUMS`、逐年 QA JSON 与 `README.md`。

---

## 3. 逐组件验收证据

### 3.1 receiving network 与 decomposition

- **必须重建的理由**：legacy 建立在 WBT routing 上，与现行正式 routing
  `v1.0.0_20260804` 相比 **60.9% 的格点流向不同**。
- **无环性由构造保证**：以上游累积面积 `acc` 为势函数
  （实测 2,109,090 条 routing 边严格递增，0 例外），
  规则 `acc(供水方) > acc(用水方)` 使依赖图必为 DAG。
  高程势函数已被否定（新 routing 有 16.64% 逆坡边）。
- **离线复现 VIC 排序**：`wu_set_routing_order` 的复刻在
  **2,188,551 / 2,188,551** 个 active 格点上全部排完。
- 链接 2,498,451 条（含 delta→出口 8,934 条），`wu_receiving` 6 层（legacy 67 层）。
- **跨分组链接 0 条**：与联合生成的 water-use decomposition 配套；
  容量上限保住 `max usable ntasks = 31.41`，与 routing-only decomposition 一致。
- 文件 18 MB（legacy 1.9 GB）。

### 3.2 livestock

- 方法：FAOSTAT 国家存栏（207 国、8 畜种）× Chapagain & Hoekstra (2003)
  Table 3.8/3.9 单头系数；FAOSTAT `Milk Animals`/`Laying` 拆分奶牛与蛋鸡；
  GLW4 2015 在**国家内部**归一化到 5′。
- **量级验证**：1996–2005 重建约 49 km³/yr，
  Mekonnen & Hoekstra (2012) 参考 46 km³/yr，偏高 6.5%（源于统一取 mixed 养殖系统）。
- **守恒**：逐年最大相对误差 3.5e-4，未映射国家总量 0。
- 已解体国家（USSR、南斯拉夫等）映射到后继国并集，否则 1980 年会丢 12.7%。

### 3.3 domestic / industrial

- 来源：ISIMIP3a `histsoc`（1979–2021）+ ISIMIP3b SSP（2022–2100）。
- **阻断性检查通过**：全部 6 组（2 sector × 3 experiment）
  **每个有 active 子格的 0.5° 父格守恒残差 = 0.0**。
- **修复 legacy 的静默丢弃**：43 年合计救回 domestic 352 km³、industrial 368 km³
  （legacy 用 `setmisstoc,0` 归零）。
- 剩余损失仅为 domain 裁剪（父格无 active 子格），约 1 km³/yr，逐年记账。
- 人口 proxy 改用 `-r sum` 守恒重投影，修正 legacy 在非等积 Asia 瓦片上 +11.7% 的高估。

### 3.4 sectoral gwfrac

- 来源：WaterGAP 0.5° `Arc_ID` 表；**源数据无时间维**。
- 用有界最近邻扩张（≤12 步、逐步记账）替代无约束的 `cdo fillmiss`；
  未覆盖的 248 个父格填全球均值而非 0。
- 与 legacy 一致性：domestic 均值 0.3483 vs 0.3484，仅 0.16% 的格点差 >0.01。
- **livestock = 0**（用户决定维持 legacy 假设）。

### 3.5 pumping capacity

- **不是本项目重建**。分配算法由 `datad002` 的同事设计与实现
  （IGRAC 区内 p95 截断 + 稳健分母）。
- 本项目只做校验：318 个 IGRAC 区的**区域总量守恒**，
  比值在所有分位上恒为 1.014；单位 `m3 day-1` 正确。
- 该产品**不进入 VIC 参数文件**（VIC 与 MODFLOW 都不读 `pumping_capacity` 变量，
  MODFLOW 读的是独立的年度文件）。

### 3.6 irrigation parameters（v2 efficiency 口径修正候选）

- 现行候选：
  `outputs/human_impact/irrigation_parameter_candidate_v2_efficiency_corrected/`。
- v2 以 v1 为源，仅对 `irrigation_efficiency` 逐格取倒数；v1 仅保留作
  来源审计，不得用于运行配置。
- **结构符合源码要求**：`irr_class` 维度 + `veg_class`/`paddy`/
  `groundwater_fraction`/`irrigation_efficiency`
  （`irrigation_offset` 仅在 `OFFSET_IRRIGATION=TRUE` 时需要，当前为 FALSE）。
- 本项目独立复核结果：
  - 网格与 domain 完全一致，active 格点 100% 覆盖，无 fill、无 NaN；
  - `groundwater_fraction` 均值 **0.2556**，与本项目 WaterGAP 版本
    （0.2556）**均值一致**，仅 0.18% 的格点差 >0.01 —— 同源不同填补；
  - v2 `irrigation_efficiency` 范围 **0.230–0.720**、均值 **0.5425**，
    表示 `crop requirement / withdrawal`；这与 `irr_use.c` 中
    `demand *= 1/efficiency` 以及将同一值作为 `consumption_frac` 的用法一致；
  - 除 `irrigation_efficiency` 的值和相关属性外，v2 与 v1 逐格一致；
    `source * corrected = 1` 的最大偏差为 1.11e-16。
- v1 自带 QA manifest 13 项检查全过，但未检查 efficiency 的源码语义；
  v2 已完成转换完整性检查和 10 天全球 A/B 诊断。
- **遗留**：`integration_smoke` 状态为 `deferred`，
  且标注 `required_before_run_config_switch`。
  本项目已建成可复用的 smoke 框架，可直接补跑
  `IRRIGATION=TRUE + WATERUSE=TRUE` 组合。正式 smoke 和 promotion 完成前，
  v2 仍为 candidate。

---

## 4. 完整 forcing 的 VIC smoke test

Slurm array `42085811`，2010-01-01…03，全球 5′，32 MPI，挂载全部 9 条 water-use forcing。

| | GWM=TRUE | GWM=FALSE |
|---|---|---|
| 退出码 / 耗时 | 0 / 11m26s | 0 / 29m53s |
| `[ERROR]` | 0 | 0 |
| 排序死锁 / 丢链接告警 | 无 | 无 |

- **水量闭合未变差**：`OUT_WATER_ERROR` 的 max/mean/超阈格点数
  与「需求为 0」基线**完全相同**（0.1048 / 1.79e-05 / 16,577）。
- **forcing 确实被应用**：同配置对比无需求基线，**78.1%** 的格点河道流量改变，
  全球净效应为负（取水）。

详见 `docs/WaterUse_完整forcing_smoke验收.md`。

---

## 5. 已知限制（汇总）

1. **2021/2022 接缝步降**：domestic −8.7%（ssp370）/ −19.2%（ssp126），
   industrial −13.4% / −27.4%。成因是 ISIMIP3a 与 ISIMIP3b 是两套独立产品。
   用户决定**不做偏差订正**。
2. SSP 的 consumption 取自 `*wc_2015soc_*`，**不随情景变化**。
3. livestock 2022 年后存栏冻结在 2021 ⇒ SSP126 与 SSP370 的 livestock 需求相同。
4. livestock gwfrac = 0（100% 地表水）；consumption fraction = 1（100% 消耗）。
5. GLW4 只有 2015 一个参考年，livestock 空间形态全期固定。
6. SSP 期亚 0.5° 人口形态冻结在 2020；2021 沿用 2020 年人口图。
7. 无人口父格采用均分，其子格内位置未知（占 domestic 全球需求 2.5%）。
8. industrial 为 manufacturing + energy 合并。
9. WaterGAP `G_FRACTGW_*` 表的版本与上游文献引用未确认。
10. pumping capacity 非本项目重建，可复现性依赖 `datad002`。

---

## 6. 遗留任务

| 任务 | 优先级 | 说明 |
|---|---|---|
| `IRRIGATION + WATERUSE` 组合 smoke | 高 | 可直接复用本项目的 smoke 框架，解除 irrigation 参数的 deferred 状态 |
| 长时段与 restart 一致性检验 | 高 | 目前仅 3 天 |
| Yan et al. (2022) 总量交叉校验 | 中 | 需三个部门齐备（含灌溉），且排除 57 个无来源国家 |
| `NONRENEWABLE_WITHDRAWAL` 分支测试 | 中 | 未测 |
| WaterGAP 表的版本与引用确认 | 中 | 影响 gwfrac 的 provenance 完整性 |
| livestock 温度调节项 | 低 | v1 已移除；若恢复需有出处的关系 |
| livestock consumption fraction 细化 | 低 | 可用 CH2003 的 drinking/service 比例替代常数 1.0 |
