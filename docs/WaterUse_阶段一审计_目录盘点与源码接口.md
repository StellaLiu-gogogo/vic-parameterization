# Water-use 生产线 阶段一审计：目录盘点、VIC 源码接口与初步 lineage

> 日期：2026-08-14
> 状态：只读审计。未生成任何正式产品，未修改任何 legacy 文件，未提交生产任务。
> 范围：global 5 arcmin water-use forcing / water-use parameters / pumping capacity。
> 本文只记录**已用证据确认**的结论；推测一律标注为「待验证」。

---

## 0. 一句话结论

Marin 的 water-use forcing 与 parameters 在**接口层面可运行**，但在
**科学一致性（2014/2015 接缝）、单位标注、raw-data 可复现性、
与当前正式 routing 的兼容性**四个方面存在硬性缺陷；
remote-withdrawal receiving network **必须重新生成**（证据见 §5）。

---

## 1. 权威基准（本项目已冻结，本次审计据此判定兼容性）

| 项目 | 文件 | 说明 |
|---|---|---|
| domain | `/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc` | lat `-55.9583…83.9583`（south→north），lon `-179.9583…179.9583`，4320×1680，**active cells = 2,188,551** |
| grid 契约 | `configs/grid_5min_nogl.yaml` | 5′，cell center，no-Greenland |
| routing（现行正式） | `outputs/routing/v1.0.0_20260804/vic_global_5min_routing_v1.0.0_20260804.nc` | HydroSHEDS 30″ 原生 D8（`docs/decisions.md:51-68`） |
| decomposition（现行正式） | `outputs/decomposition/v1.0.0_20260808/` | routing-aware FILE decomposition |
| VIC 权威源码 | `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC` | 与既有 crop/irrigation/landuse 源码审计一致 |

Marin 实际运行使用的 routing 是 `01oc_natural/03vic_input/vic_global_5min_routing_param_wbt.nc`
（WhiteboxTools 版），**不是**现行正式产品。

---

## 2. 目录树与产品矩阵

### 2.1 Marin `waterUseForcing`（约 783 GB）

```
waterUseForcing/
├── input/                     公共输入：area.nc, landmask.nc, domain_5min_global.nc,
│                              ThematicMapping 国界 shp, GPWv4 rev11 30″ 2015 人口,
│                              ISIMIP SSP1/SSP3 30′ 年人口 2015-2100
├── output/                    公共中间产物：population_downscaling_factors*.nc,
│                              country/area/mask RDS, SSP 5′ 月人口
├── historic/                  ← 1901–2021 历史线
│   ├── domestic/ industrial/ livestock/ irrigation/ population/
└── domestic/ industrial/ livestock/ irrigation/   ← 2015–2100 SSP 线
    每个 sector: input/ scripts/ output/{demand,cons,gwfrac,ssp126,ssp370}
```

### 2.2 Marin `waterUseParameters`（3.9 GB）

| 文件 | 大小 | 内容 |
|---|---|---|
| `output/waterUseParameters_historic.nc` | 1.9 GB | Nreceiving, receiving, receiving_id, pumping_capacity(1960–2014 mean) |
| `output/waterUseParameters_future.nc` | 1.9 GB | 同上，pumping_capacity = 2015 单年 |
| `input/wu_receiving_..._Cadj_debad.nc` | 23 MB | **来自 Liu 的 `03Routing/ForWaterUse/saves/`** |
| `input/wu_params_global.nc` | 530 KB | 疑似 Droppers 30′ 上游文件（待验证） |

### 2.3 Marin `pumpingCapacity`（1.2 TB）

- `static/`：`regional_abstraction_limit.nc` → 逐年 5′ 产品（1960–2015），另有 `WWF/` 19 个削减情景（5%–95%）
- `fixed/`：`pumpingCapacity_1979-2100_ssp126.nc` / `_ssp370.nc`
- `dynamic/`：以 `annualGroundwaterDemands_ssp*.nc` + `region_ids_5arcmin.nc` 动态调整

### 2.4 Liu 相关目录

- `08HumanImpact/03WaterUse/`：`01CreatePumpingCapacity.py` 为 **0 字节空文件**；
  实质内容只有 `01max_remote_withdraw/`（remote withdrawal 参数生成 + strict-routing 重做分支 + VIC 测试）
- `03Routing/ForWaterUse/`：receiving network 全流程（01–12 脚本 + `saves/`、`saves_old/`、`archived/`）

### 2.5 Droppers 上游（尚未细读，phase 2）

- `Papers/Synthesis/Input/wateruse_params_global_30min.nc`
- `Papers/Synthesis/Wateruse_setup/generateWateruseParameters.R`
- `VIC_support/Scripts/Generate/{waterUse, waterUseForcing}`（及 `_Indus` 变体）

---

## 3. VIC 源码接口（权威源码 `vic_coupled/VIC`，带行号）

### 3.1 sector 定义 —— `MUN` **只表示 domestic**

`vic/plugins/wateruse/src/wu_force.c:65-94` 列出 5 个 sector：
`WU_IRRIGATION / WU_MUNICIPAL / WU_LIVESTOCK / WU_ENERGY / WU_MANUFACTURING`。

- `MUN_DEMAND` = **municipal/domestic 单一 sector**，不是 non-irrigation 汇总。
- `ENERGY` 是**独立 sector**，但 Marin 未启用；其需求被并入 `MAN_DEMAND`（industrial = manufacturing + energy）。
- 每个 sector 独立读 `demand / groundwater_fraction / consumption_fraction` 三个 forcing。

### 3.2 irrigation 接口

- `wu_get_global_param.c:106-117`：当 `IRRIGATION=TRUE` 且 IRR 三个 forcing **全部**提供时直接 `log_err` 报错；
  `wu_get_global_param.c:150-152`：`IRRIGATION=TRUE` 时强制 `WU_INPUT[WU_IRRIGATION] = WU_CALCULATE`。
- `wu_force.c:66` 只读取 `WU_FROM_FILE` 的 sector ⇒ **irrigation 的 forcing 一律不读**。
- irrigation 的 groundwater fraction 实际来自 **`IRRIGATION_PARAMETERS` 静态二维场**
  （`irrigation/src/irr_init.c:144-156`，paddy 强制为 0）。

> **发现 A（严重）**：Marin 4 个 config 都配置了
> `PLUGIN_FORCE_TYPE IRR_GROUNDWATER … irrigation_gwfrac_YYYY.nc`（122 个年文件/情景）。
> 按源码这些文件**从未被 VIC 读取**。irrigation gwfrac 实际是静态的。

### 3.3 `GWM = TRUE` 的决定性影响

Marin 全部 human-impact config 均为 `GWM TRUE`（`vic_config.txt:39`）。

- `wu_run.c:94-98`：`options.GWM` 为真时 **`demand_gw = 0`，`demand_surf = 全部 demand`**。
- `wu_run_local.c:96`：GWM 时**不计算土壤最深层可用地下水**。
- `wu_run_local.c:398,439`、`wu_nonrenewable.c:211,220`：GWM 时不回写土壤/地下水。
- `wu_remote.c:172-180`：GWM 时 remote 需求 = `demand_surf −(surf+dam+tremote)` 的未满足量。
- `wu_output.c:388-393`：GWM 时 `OUT_WITHDRAWN` 不含 `withdrawn_gw`/`withdrawn_nonrenew`。

> **发现 B（严重）**：在 `GWM=TRUE` 下，`MUN/LIV/MAN_GROUNDWATER` 三套 groundwater-fraction
> forcing（122 年 × 3 sector × 2 情景，数十 GB）**被读入内存但对水量分配完全无效**。
> 地下水抽取由「地表未满足量」隐式定义并交给 MODFLOW 侧。
> ⇒ 需用户决策：新生产线是否仍按 `GWM=TRUE` 运行；若是，gwfrac 只作 diagnostic。

### 3.4 receiving network 的 index 约定（已数值验证）

- `wu_alloc_free.c:92` 读 `Nreceiving`；`wu_init.c:75-114` 读 `receiving_id`、`receiving`。
- `wu_init.c:90`：`ivar[i] > 0` ⇒ ID **1-based**，0/负值表示无连接。
- `wu_init.c:101`：`wu_con[j].receiving[n] = i`，其中 `receiving_id[j] == receiving[k][i]`。
- `wu_remote.c:163-180`：`wu_con[iCell].receiving[]` 中的 cell 是**需求方**，`iCell` 是**供水方**。

**因此文件语义为（与变量名相反，必须写入文档）：**

| 文件变量 | 真实含义 |
|---|---|
| `receiving[k][y][x]` | 格点 (y,x) 的**第 k 个水源格点**的 ID（即「我从谁取水」） |
| `Nreceiving[y][x]` | 有多少格点**从**(y,x)**取水**（即「我供多少人」） |
| `receiving_id[y][x]` | 该格点的全局 1-based 线性 ID |

数值验证（`waterUseParameters_historic.nc`）：
`Σ Nreceiving = 3,484,272`，与「被他人列为水源的次数」总和**完全相等**，
逐格点一致率 **7,257,600 / 7,257,600**。语义判定成立。

> **发现 C**：`receiving_id` 与现行正式 routing 的 `downstream_id` **逐格点完全相等**
> （2,188,551 active cells 全等），min 1352 / max 7,215,696。ID 约定已锁定。

### 3.5 pumping capacity 不被 VIC 读取

全树 grep：`vic_coupled/VIC`、`VIC-WUR-GWM`、`Indus_coupling_handout`、`dropp001/VIC`
**均无 `pumping` 相关代码**。`waterUseParameters` 中的 `pumping_capacity` 变量
只被耦合的 MODFLOW/GWM 侧使用（Marin run 目录 `mf_input/`）。

---

## 4. 已确认的 raw data 来源

| Sector | 历史（≤2014） | 未来（≥2015） | 单位/分辨率 |
|---|---|---|---|
| domestic | ISIMIP3a `domww_histsoc_annual_1901_2021.nc` / `domwc_…` | ISIMIP3b `domww-modelavg_ssp126/ssp370_annual_2015_2100.nc`、`domwc_2015soc_…` | m3/yr，0.5°，annual |
| industrial | ISIMIP3a `indww_histsoc` / `indwc_histsoc` 1901–2021；拆分用 WaterGAP2-2e `pmanww`/`pelecww` monthly 1850–2014 | ISIMIP3b `indww-modelavg_ssp*`、`indwc_2015soc` | m3/yr，0.5° |
| livestock | FAO **GLW**（`5_{Bf,Ch,Ct,Dk,Gt,Ho,Pg,Sh}_2015_Da.tif`，5′，2015 dasymetric）+ `tas_monmax` | 同一份 2015 counts + SSP `tas_monmax` | 头数 → m3/day |
| irrigation | 仅 gwfrac：WaterGAP `G_FRACTGW_IRRIG.txt` | 同左 | 0.5° WaterGAP Arc_ID |
| gwfrac(dom/man) | WaterGAP `G_FRACTGW_DOM.txt` / `G_FRACTGW_MAN.txt` | 同左（时间不变） | 0.5° WaterGAP Arc_ID |
| 人口 proxy（历史） | 大陆分块 1 km 年人口密度 `{af,as,eu,na,oc}_1km_dpYYYY.tif`（1960 起） | GPWv4 rev11 30″ 2015 + ISIMIP SSP 30′ 年人口 | 人/km² |
| pumping capacity | `regional_abstraction_limit.nc`（IGRAC + IWMI-IMPACT，FPU 分辨率，bcm/yr，GPWv3 插值） | 同一份第 56 时间步（2015） | bcm/yr → m3/day |

ISIMIP3a histsoc 数值校验（全球总量，km3/yr）：
domww 2000 = 351.4、2014 = 512.7、2021 = 641.3；indww 2000 = 754.2、2014 = 964.5。
与 AQUASTAT 量级一致，1901–2021 逐年均有变化（无「复制参考年」问题）。

**待补充**：`{af,as,eu,…}_1km_dpYYYY.tif` 的正式数据集名称、版本与 DOI 尚未确认
（目录内 `.tif.xml` 未读）。1960 年以前由 `extrapolatePopulation.sh` 外推 —— 方法待审。

---

## 5. 已发现的问题清单（按严重程度）

### 5.1 阻断级（必须重做）

**P1 — receiving network 与现行正式 routing 不兼容**
Liu 的 receiving network 由 `vic_global_5min_routing_param_wbt.nc`（WBT）派生的
accumulation / basins / count / delta 生成。与现行正式 routing 逐格点比较：
`downstream` 方向 **1,332,655 / 2,188,551 = 60.9% 的格点不同**，
`cell_dist`、`cell_area`、`tp` 全部不同（`downstream_id` 相同）。
流域划分、outlet、上游累积面积全部改变 ⇒ **receiving network 必须基于新 routing 重建**，
不能只改 index。
（注：Liu 已有 `08HumanImpact/03WaterUse/01max_remote_withdraw/save/routingfix_strict_domain_nogl_python/`
分支，但 Marin 实际使用的是旧 `saves/` 版本，且该分支是否对应现行 v1.0.0_20260804 待验证。）

**P2 — 2014/2015 接缝出现非物理跳变**
基于 Marin run 目录实际 forcing 计算的全球总量（km3/yr）：

| 年 | domestic | industrial | livestock |
|---|---|---|---|
| 2013 | 483.3 | 932.3 | 28.7 |
| 2014 | 498.3 | 954.0 | 28.7 |
| **2015** | 511.2 | **847.6** | **56.5** |
| 2016 | 522.0 | 877.7 | 56.7 |

- livestock 在接缝处**跳变 1.97 倍**（28.7 → 56.5）。两版 R 脚本算法逐行相同，
  差异只能来自 count 输入；而 future 版所需的 `livestock/output/*_count.nc`
  **已不存在** ⇒ future livestock **不可复现**。
- industrial 在接缝处**下跌 11%**（ISIMIP3a histsoc vs ISIMIP3b modelavg 系统差）。

**P3 — SSP config 指向不存在的文件**
`ssp126_humanimpacted` / `ssp370_humanimpacted` 的 `vic_config.txt:109` 引用
`waterUseParameters_future_v2.nc`，该文件在 marin052 全目录中**不存在**。
由 NCO history 可确认它就是后来更名的 `waterUseParameters_future.nc`。

### 5.2 严重（影响科学结论）

**P4 — pumping_capacity 单位标注错误**
生成链（NCO/CDO history）：`bcm/yr × area_fraction × 1e9 → m3/yr → divdpy → m3/day`，
中途 `ncatted` 正确标为 `cubic meters per day`；
`updateWaterUseParameters.sh` 最后又改成 **`mm day-1`** 而未做任何换算。
数值证据：`max = 583,895`，作为 mm/day 完全不合理。

**P5 — livestock demand 全球总量由硬编码常数锁定**
`calculateLivestockDemand.R` 中每种牲畜按 `常数×1e9 / cellStats(count,sum)` 归一化 ⇒
**全球总量与 count 无关**，仅随温度项在空间/时间上重分配。
且 counts 为 GLW **2015 单一年份**，historic 1979–2014 逐年总量恒为 28.7 km3/yr（无年际变化）。

**P6 — 缺测统一填 0**
`downscaleDomesticWithdrawals.sh` 等在 landmask 之前执行 `cdo setmisstoc,0`。
人口降尺度因子 `pop_scale = pop_5m / disagg(pop_30m)` 在 30′ 单元人口为 0 时为 NaN，
乘法后变 NaN，再被填 0 ⇒ **该 0.5° 单元的需求被静默丢弃**（非守恒）。
初步量级：2014 domestic 原始 512.7 km3/yr → 5′ 产品 498.3 km3/yr（−2.8%），
industrial 964.5 → 954.0（−1.1%）。其中含 domain 裁剪损失，需分离量化。

**P7 — consumption fraction 语义与边界**
`cons_frac = domwc/domww` 后 `setmisstoc,0` + `setrtoc,1,1e30,1`：
缺测处 fraction=0（等价 100% return flow），**未设下界**（负值未处理）。

### 5.3 中等

**P8 — receiving 维度浪费 10 倍**
`wu_receiving = 67`，但实际只有 **7 层非空**（各层非空数
1452486 / 1034214 / 617134 / 272176 / 89561 / 17419 / 1282，8–67 层全空），
`Nreceiving` 最大值 = 6。
后果：参数文件 1.9 GB（应 ≈0.2 GB）；`wu_init.c:83-107` 的 O(ncells²) 查找循环
被执行 67 次而非 7 次。

**P9 — forcing 完全未压缩**
domestic/industrial demand 为 `double`，单时间步 4320×1680 = **56 MB/年文件**；
livestock monthly float = **333 MB/年文件**。这是 783 GB 的主要来源。
float32 + zlib 可压缩 20 倍以上而不损失有效精度。

**P10 — 元数据错误**
`receiving_id:units = "years AD"`；`wu_receiving:long_name = "Dam class"`；
`receiving:long_name = "Receiving cell ID"`（实为**水源** cell ID，见 §3.4）；
`wateruse.h:100-101` 中 `consumption_frac` / `groundwater_frac` 的注释互换。

**P11 — 时间轴标注不一致**
run 目录 domestic 文件头为 `days since 1979-01-01`，而生成链中的
`cdo setreftime,1900-01-01` 与之矛盾；livestock 为 `days since 1979-01-01`。
尚未逐年校验 122 × 4 sector 的时间值，phase 2 必做。

**P12 — pumping_capacity 覆盖缺口**
active cells 2,188,551 中有 **14,284 个**为 `_FillValue`。

**P13 — 「historic」命名与内容不符**
`vic_global/historic_ssp370_humanimpacted/` 实际为 **1979–2100**（122 年），
2015 年起使用 SSP370 情景数据。ISIMIP3a histsoc 覆盖到 2021 却未被 2015–2021 使用。

---

## 6. Liu → Marin 初步 lineage

| 环节 | 证据 |
|---|---|
| Droppers → Liu/Marin（参数思路） | Marin `waterUseParameters/README.txt` 首行明写 **"(Sida's scripts)"**；Droppers 存在 30′ `wateruse_params_global_30min.nc` 与 `generateWateruseParameters.R` |
| Liu → Marin（receiving 文件） | Marin `waterUseParameters/input/wu_receiving_5min_global_major10_Nadj_layout_Cadj_debad.nc` 与 Liu `03Routing/ForWaterUse/saves/` 同名文件（23 MB），Marin 侧 mtime 2026-02-17，Liu 侧 2026-02-13（checksum 待比对） |
| Liu → Marin（Tessler delta） | Liu 脚本直接读 `dropp001/Data/Primary/Tessler2015/global_map_2.5min.tiff` |
| Liu → Marin（运行环境） | Marin `slurmjob.sh` 调用 Liu 的 `01oc_natural/02vic_src/drivers/image/vic_image_5min_debug.exe`；ROUTING/DECOMPOSITION/DAMS 参数全部指向 Liu 目录 |
| Marin 自有 | 全部 sector forcing 生成链（R + CDO/NCO）、pumping capacity 三套、参数文件组装 |

**Marin 的 water-use forcing 生产链本身没有 Liu/Droppers 的直接继承证据**，
但 `01CreatePumpingCapacity.py`（Liu，0 字节）表明 Liu 曾计划做 pumping capacity 而未实施。

---

## 7. 复用评估（初判）

| 产品 | 判定 |
|---|---|
| ISIMIP3a/3b 原始 0.5° withdrawal/consumption | **可复用为 raw input**（需重新执行降尺度、掩膜、单位、QA） |
| WaterGAP `G_FRACTGW_*` | 可复用为 raw input，但需确认版本与文献 |
| GLW livestock counts | 可复用为 raw input；demand 算法必须重做（P5） |
| `regional_abstraction_limit.nc` | 可复用为 raw input；需核实是否有更新版本 |
| Marin 5′ forcing（domestic/industrial） | **只能作参考**（P2/P6/P9/P11） |
| Marin 5′ livestock forcing | **必须重新生成**（P2/P5，且 future 不可复现） |
| Marin gwfrac / consfrac | **只能作参考**（P6/P7；且 GWM 下 gwfrac 无效，见发现 B） |
| pumping capacity（三套） | **暂时无法判断** —— 需先确认 MODFLOW 侧接口与单位（P4） |
| receiving network | **必须重新生成**（P1） |
| `receiving_id` 约定 | **可直接复用**（发现 C） |

---

## 8. 下一步审计计划（phase 2）

1. **机器可读 inventory**：对三个 Marin 目录 + Liu 两个目录做 checksum/维度/变量/时间轴全量扫描
   （分 Slurm array，输出 `manifests/water_use/legacy_inventory_*.json`）。
2. **时间轴全量校验**：122 年 × 4 sector × 3 变量 × 2 情景的 time 值、calendar、文件名一致性。
3. **空间守恒量化**：逐 0.5° 单元比较 raw vs 5′ 产品总量，分离「domain 裁剪」与「pop_scale 缺测」两类损失；国家级 / 流域级总量对比。
4. **receiving network 深审**：方向（高程/流向验证）、self-link、重复、跨海、跨流域、距离分布、孤立 source；
   并确认 `routingfix_strict_domain_nogl_python` 分支对应哪一版 routing。
5. **Droppers 上游细读**：`generateWateruseParameters.R`、30′ 参数文件、`Scripts/Generate/waterUse*`。
6. **pumping capacity 三套追踪** + MODFLOW 侧读取代码定位（`marin052/vic_global/*/mf_input/scripts`）。
7. **人口 proxy 定名**：读 `.tif.xml`，确认数据集、版本、DOI 与 1960 前外推方法。
8. **VIC 源码补充**：`wu_run_local.c` 分配优先级、`wu_remote.c` 供水排序与守恒、
   `wu_nonrenewable.c`、`plugin_simulation.c` 中 wateruse/dams/routing/irrigation 调用顺序。

---

## 9. 需要用户决策的科学问题

**Q1（最高优先）`GWM` 开关**
新的正式 human-impact run 是否仍设 `GWM = TRUE`（与 MODFLOW 单向/双向耦合）？
- 若是：`groundwater_fraction` 对 VIC 水量分配无效，只应作为 diagnostic 产品，
  且 baseflow 必须继续由 `DISCHARGE` forcing 提供；地下水抽取的定义完全由「地表未满足量」决定。
- 若否（`GWM = FALSE`）：gwfrac 成为一等 forcing，必须严格重建，
  并需决定 `NONRENEWABLE_WITHDRAWAL` 与 `NONRENEWABLE_LIMIT`。

**Q2 sector 拆分粒度**
是否启用源码支持的 `ENERGY` 独立 sector（现有 WaterGAP `pelecww`/`pmanww` 可支持拆分），
还是沿用 Marin 的 `MAN = manufacturing + energy` 合并方案？
（源码 5 sector 全部可用；合并会丢失 energy 特有的 consumption fraction 与季节性。）

**Q3 历史期数据源与接缝**
1979–2021 是否统一使用 ISIMIP3a `histsoc`（可消除 2014/2015 industrial 跳变，
但 2022+ 仍需接 SSP），还是沿用 Marin 的 2014/2015 切换？
建议：historical 用 histsoc 到 2021，2022 起接 SSP，并对接缝做偏差订正。需您确认。

**Q4 livestock demand 方法**
是否接受「全球总量由常数锁定 + GLW 2015 静态分布」的现状？
可选替代：(a) 用 GLW 多期（2005/2010/2015/2020）做时间插值；
(b) 用 FAOSTAT 国家级畜群时间序列驱动总量；(c) 采用 ISIMIP livestock 需求产品。
影响：livestock 仅占全球 ~29–57 km3/yr（约 domestic 的 6%），但接缝跳变必须消除。

**Q5 irrigation groundwater fraction**
既然它来自 `IRRIGATION_PARAMETERS` 静态场，是否要生产**时变** irrigation gwfrac？
若要，需要改源码或改用其他入口 —— 属于源码修改，需您明确授权。

**Q6 pumping capacity 的目标消费者**
pumping capacity 不被 VIC 读取。新生产线是否仍需生成它？
若需要，请确认接收方（MODFLOW 侧脚本路径）与**期望单位**（m3/day per cell？mm/day？bcm/yr per region？）。

**Q7 receiving network 重建的科学参数**
重建时需冻结：最大 receiving 数（现为 7，文件却留 67 层）、
邻域高差阈值（现为 1 m）、delta→outlet 规则（Tessler 2015 2.5′ delta）、
是否限制最大取水距离、是否禁止跨流域。这些当前无文献依据，需您给定或授权我给出候选方案。

**Q8 domain 外数据处理**
raw 数据保留全球范围、VIC-ready 产品对齐 no-Greenland domain —— 是否确认？
被裁掉的需求（>84°N、<56°S、Greenland）是否需要单独记账并在 QA 中报告？

---

## 10. 本阶段未做的事（明确声明）

- 未复制任何大数据；未修改/删除任何 legacy 文件。
- 未提交任何 Slurm 任务。
- 未生成任何正式产品或 QA 图件。
- 未对 Droppers 目录做实质性内容审计。
- 未逐年校验时间轴（仅抽样）。
- 未对 checksum 做全量比对。
