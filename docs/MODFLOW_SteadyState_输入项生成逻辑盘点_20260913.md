# MODFLOW steady state：全部输入项的生成逻辑盘点

日期：2026-09-13。以 [`scripts/modflow_steadystate/mf6_steady_state.py`](../scripts/modflow_steadystate/mf6_steady_state.py)（723 行）逐行核对，
行号均指该文件；上游脚本与耦合插件另注。生产运行以 `gv2p41`（2026-09-07，作业 42641675）的
`mf_ss_gv2p41_report.json` 为实测计数来源。

## 0. 一页总览

```
VIC-WUR 41 年 NAT-PCV, GWM=TRUE (e083c9f3)          HydroSHEDS 30″ DEM            de Graaf/PCR-GLOBWB 输入包
  ├─ monthly ─► monthly_mean_recharge_discharge.py     ├─ 05Elevation 均值 ─► dem       ├─ damc_ave  ─► aqdepth
  │             ├─ OUT_GWRECHARGE  mm/yr  ─► RCH        └─ recompute_floodplain_          ├─ lkmc_ave  ─► ksat_log
  │             └─ OUT_DISCHARGE   m³/s   ─► RIV stage        surfaces.py (v2)            ├─ kl1B/kl2B ─► ksat_l1/l2_log
  └─ daily ───► bankfull_preprocessing.py                   ├─ min_dem  ─► RIV bed        ├─ StorCoeff ─► sy
                └─ bankfull Q1.5      m³/s   ─► RIV width     └─ z0_fp    ─► DRN elev      ├─ Recess    ─► kq3
                                                                                          └─ gradient  ─► riv_slope
vic_global_5min_domain_nogl.nc (mask, area) ─► ibound / CHD ring / 面积补偿
                                        │
                                        ▼
                     mf6_steady_state.py ── DIS · NPF · IC · CHD · RCH · RIV · DRN · IMS · OC ── mf6
                                        │
                                        ▼
            _gwl.nc · _wtd.nc · _baseflow.nc · _riv_drn_params.nc · _report.json ─► 耦合插件（01script）
```

**生产配置**（[`slurm/mf_steady_state_global.slurm`](../slurm/mf_steady_state_global.slurm)，全部为脚本默认值）：
`--surfaces v2 --top-source dem --icelltype 0 --dvclose 0.1 --rclose 100`。审计 §5c 于 2026-08-23 五方案对比后定下。

**gv2p41 实测计数**：active 陆地格 **2,188,551**；CHD ring 173,727 格（347,454 条，两层）；
RCH 2,188,551 条；RIV 2,188,551 条（真河道 630,928 + drain 式 1,557,623）；DRN 2,123,032 条。
水量：RCH_in 5.898e10 m³/day；RIV 漏失入 3.93e9；RIV baseflow 出 −3.78e10；DRN 出 −2.40e10；
CHD 入/出 4.18e8 / −1.53e9；残差 **−4.8e−6 %**。求解 8 min 21 s（4 核 120 GB）。

---

## 1. 格网与 domain

| 项 | 规则 | 行号 |
| --- | --- | --- |
| 格网 | 1680 × 4320，5 arcmin，纬度升序 −56…84°N（VIC 原生） | 模块 doc |
| 单元尺寸 | **均一矩形** `DELR = DELC = (1/12)° × 111 km = 9,250 m` | :118–121 |
| 真实面积 | domain 的 `area` 变量（m²）；用于 RCH 面积补偿与 RIV/DRN 传导度 | :94, :362, :409–410, :454 |
| active domain | `vic_global_5min_domain_nogl.nc` 的 `mask == 1` → **2,188,551 格**（无格陵兰） | :94, :286 |
| ibound | land = 1；海洋格做 8 邻接 3×3 卷积两轮（`CHD_RING_WIDTH = 2`）→ 海岸 ring = 2；其余 0 | :286–297, :142 |
| 对齐检查 | 每个输入 lat 与 domain 比较，`atol = 1e-3°`；`latitude/longitude` 重命名；坐标 snap 到 domain | `aligned()` :215–225 |
| 缺失即停 | 三个 VIC 输入、domain、全部静态输入任一缺失 → `sys.exit`，**绝不回退到历史数据** | :198–212 |
| subset | `--subset latmin,latmax,lonmin,lonmax` 仅 QA；窗口边界成为无流边界 | :250–252 |

均一 DELR/DELC 无法表示纬向格宽变化，是 PCR 传统；所有垂向通量按 `area/(DELR·DELC)` 补偿，体积守恒。

---

## 2. 三个 VIC 水文输入（REQUIRED，fail-fast）

| 脚本变量 | 文件 | 变量 | 单位 | 进入 |
| --- | --- | --- | --- | --- |
| `RECHARGE_INPUT` :86 | `outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/mean41yr_1979_2019_natpcv_gwm_v1.nc` | `OUT_GWRECHARGE` | mm/yr | RCH |
| `DISCHARGE_INPUT` :88 | 同上 | `OUT_DISCHARGE` | m³/s | RIV（`depth_avg` → stage） |
| `BANKFULL_DISCHARGE_INPUT` :90 | `.../bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc` | `bankfull_discharge` | m³/s | RIV（width、`depth_bkfl` → bed、is_river） |

### 2.1 recharge 与 mean discharge — `monthly_mean_recharge_discharge.py`

- 源：VIC-WUR 41 年生产 `prod_p1…p4_monthly.*.nc`（1979–2019，NAT-PCV，GWM=TRUE 臂，`wur-wsg/VIC e083c9f3`，Snellius `/scratch-shared/sliu/prod/`）。
- **`OUT_GWRECHARGE`**：VIC 写的是 `cell_methods = "time: sum"` 的 mm/月。脚本先按**日历年求和**再对 41 年**取均值** → mm/yr。
  直接 timmean 会得到 mm/月、小 12 倍（审计 §2.2）。
- **`OUT_GWRECHARGE` ≠ `OUT_RECHARGE`**：前者是 `Q12[Nlayer-1]`，出底层土壤进含水层的通量（VIC 自身水量平衡闭合于此）；
  后者是 `Q12[Nlayer-2]`，土壤层间内部通量。MODFLOW RCH 要的是前者。
- **`OUT_DISCHARGE`**：`time: mean` 的强度量，对 492 个月均值做**不加权**平均（与占位产品 `cdo timmean` 口径一致，与逐日加权差 O(0.1 %)）。
- NaN 严格：任一月缺 → 该年 NaN；任一年缺 → 均值 NaN。domain 内 NaN 无法被部分均值掩盖。
- gv2p41：负 recharge 格 **0**；总量 5.898e10 m³/day，与按 `build_rch` 公式独立复算逐位相同。

### 2.2 bankfull — `bankfull_preprocessing.py`

- 源：同一生产的**逐日** `prod_p*_daily.*.nc`，`OUT_DISCHARGE`，1979–2019。
- 方法（审计 §2.4 确认）：逐格日历年**年最大值**序列 → 经验 Weibull 位置 `RP = (n+1)/rank` → 在 **RP = 1.5** 处线性插值。
  无分布拟合；有效年 < 10 → NaN。41 年数据里 RP=1.5 落在 rank 27–28 之间，稳健。
- 已知特性：零流量格 bankfull=0 → width 被 floor 到 0.5 m → 走 drain 分支；日历年 AMS 对南半球雨季跨年略削峰（未改用 water-year）。
- 产品另带 `mean_discharge` 变量；耦合插件用 `open_dataarray` 只能读单变量文件 → `build_coupled_qbank.py` 拆出。

### 2.3 前身（已退役、原地未删）

`07mf_input/mean30year_1979_2010_vicwur5min.nc`（recharge 与 discharge 的 2025 占位）、
`bankfull_discharge_daily_1979_2018.nc`。2026-09-07 换路径后 subset smoke 证实三者均被读到
（`MODFLOW_SteadyState_输入更新_prod41yr_20260906.md` §6）。

---

## 3. 地形面

| 脚本键 | 生产文件（`--surfaces v2`） | legacy 文件 | 原始出处 | 用途 |
| --- | --- | --- | --- | --- |
| `dem` | `07mf_input/dem_ini_oc.nc` (`elev`) | 同 | VIC `05Elevation/elevation_params_5min_global.nc` ← HydroSHEDS 30″ 格内均值；lat 切 −56…84 | 模型顶 top；`wtd_landsurface` 基准；drain 式 RIV 的 stage/bed |
| `min_dem` | `10mf_ss_rebuild/surfaces_v2/floodplain_surfaces_v2.nc` (`min_dem`) | `07mf_input/min_dem_oc.nc` ← `dem_min_5min.nc`（2025-03-19 GDAL）← PCR `dem_min_05min` | v2：HydroSHEDS 30″ 每格 10×10 子像元**最小值** | RIV 河床 `bed = min_dem − depth_bkfl` |
| `z0_floodplain` | 同上 (`z0_floodplain`) | `07mf_input/Z0_floodplain_oc.nc` ← `dem_floodplain_5min.nc` ← PCR `dem_floodplain_05min` | v2：子像元 **P1 分位**（见下） | **DRN 排水高程**；宽河 drain 式 RIV 的 stage/bed；`--top-source floodplain` 时为 top |
| `riv_slope` | `07mf_input/riv_slope_oc.nc` | 同 | `riv_slope05min.nc`（2025-03-25 GDAL）← PCR `gradient_05min`（**逐位相同**；不是地形坡度图 `slope05min_avgFrom30sec`）：PCR-GLOBWB 河道纵坡，5′ 版由 30″ HydroSHEDS+GTOPO30 河网求得再聚合，产品地板 5e-6（57,298 格），5′ DEM 沿 LDD 重算不能复现 | Manning 深度 |

**v2 重算**（`recompute_floodplain_surfaces.py`，2026-08-22，job 42131616）：legacy 两面来自 PCR DEM，与 VIC DEM
在陡峭地形错配达 2,400 m、128,740 格 Z0 高于本格地表 10 m 以上——这是旧运行承压极值的直接机制。
v2 用 VIC 同源的 HydroSHEDS 30″ 重算；Z0 分位 P 在 815,706 个起伏 < 50 m 的平坦格上按 MAE 对 legacy 定标，
**P = 1**（MAE 12.7 m，bias +1.0 m）→ PCR 原始定义 ≈ 格内最低点附近。之后 Z0 > dem+10 m 的格 128,740 → 0。

**terrain clamp**（`load_inputs` :262–275）：无论哪套面，`z0_floodplain`、`min_dem` 都被 `min(·, dem)` 压到不高于本格 VIC DEM。
gv2p41：clamp 了 152 格 z0、0 格 min_dem（legacy 时是十万量级）。

`dem_ini_oc.nc` 只有 `elev:units = "m"`；`min_dem_oc`/`Z0_floodplain_oc`/`riv_slope_oc` **没有任何属性**，出处靠 notebook 路径链。

---

## 4. 水文地质参数（全部来自 de Graaf 的 PCR-GLOBWB 输入包）

出处链：`02research_archive/GWM_flopy/04PCRmf/test_MODFLOW_2L.py:76–87` 从
`/lustre/backup/WUR/ESG/graaf029/PCRaster_dummy/toShare/inputMAPS/` 读入 → `isimip3b/inputmaps/*.nc`（2023-03-21 GDAL 3.6.3）
→ notebook `02/03/07*.ipynb` `sel(lat=slice(-56,84))` → `07mf_input/*_oc.nc`。切片把全局属性全丢了，
**所有文件只剩 `long_name = "GDAL Band Number 1"`**。

| 脚本键 | 文件 | PCR 原名 | 语义 | domain 内覆盖 / 取值 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `aqdepth` | `aqdepth_ini_oc.nc` | `damc_ave` | de Graaf et al. (2015) **沉积盆地内上部潜水含水层总厚度** m；地形驱动的对数正态随机场，100 实现中挑 1 | **39.5 % NaN**（山地，按定义无沉积盆地）；有值处 16.6–4,665 m，p50 308，795,693 唯一值 | DIS 层厚 |
| `ksat_log` | `ksat_log_oc.nc` | `lkmc_ave` | log10 渗透率 [m²]，GLiM 岩性 × Gleeson et al. (2011) 查表 | **7 个唯一值**（−15.96…−10.52）；2.9 % NaN | NPF bulk K |
| `ksat_l1_log` | `ksat_l1_conf_log_oc.nc` | `kl1B_ave` | 弱透水层之下承压含水层的 log k：**单一常数 −10.80**（K 13.4 m/day ≈ Gleeson 2011 粗粒未固结类） | 定义于 `conflayers4 == 1` 的 260,636 格（11.9 %），其余 NaN 设计如此 | NPF **下层**覆盖 |
| `ksat_l2_log` | `ksat_l2_conf_log_oc.nc` | `kl2B_ave` | 弱透水层本身的 log k：**单一常数 −13.88**（K 0.011 m/day ≈ 细粒未固结类） | 同上掩膜 | NPF **上层**覆盖 |
| `sy` | `spe_yi_inp_oc.nc` | `StorCoeff_NEW` | 给水度 [-]；**= PCR-GLOBWB 2 `specificYield` 的未截断版**（98.4 % 在 1 % 内）；按 de Graaf Table 1 的 9 类值格内面积加权，各 lkmc 类的众数恰为 Table 1 值 | 3.7 % NaN；**1,162 格 > 1（最大 10.96）**，官方版截到 0.36 | DRN 传导度（无 STO 包，不进储量） |
| `kq3` | `KQ3_oc.nc` | `Recess_NEW` | PCR 线性水库退水系数 [day⁻¹]；**与 PCR-GLOBWB 2 `recessionCoeff` 逐位相同**；van Beek & Bierkens 2009 式 (18) `J = π²·k·D_c/(4·f·B_c²)`，K/f 按 Dürr 2005 七类文献查表、D_c = 50 m 常数、B_c 自 Hydro1k+VMAP0 排水密度；**与我们的 K/D/Sy 无关**（log 相关 −0.05） | 3.0 % NaN | DRN 传导度 |
| —（不用） | `conflayers_oc.nc` | `conflayers4` | 有无弱透水层，布尔 | 耦合插件读，steady state 不读 | — |

**l1/l2 命名反转**：脚本注释写 kl1B "fine"、kl2B "coarse"，数值恰相反；但赋层（上层 ← kl2B 细粒 0.011 m/day，下层 ← kl1B 粗粒 13.4 m/day）与 de Graaf 2017 Fig. 4 一致。掩膜来自 GLiM 粒径描述 + 全新世海岸平原重建（de Graaf 2017 §2.3.2）。**`TOP_LAYER_FRACTION = 0.1` 的出处也在这里**：论文取弱透水层厚度 = 总厚度的 10 %（归档 `thick_confLayers/damc_ave` 逐格恰为 0.1），历史实现把它推广到了每一格。详见 `MODFLOW_水文地质参数构造说明_20260913.html` §3.2b。

`aqdepth` 的完整调查（出处、NaN 语义、200 m 回退的后果）见
[`MODFLOW_SteadyState_含水层厚度数据源调查_20260907.md`](MODFLOW_SteadyState_含水层厚度数据源调查_20260907.md)。

---

## 5. 逐包构建逻辑

### 5.1 DIS — `build_dis` :301

```
aqdepth = 200 where NaN or < 0            (:304, AQDEPTH_DEFAULT :134)
aqdepth = min(aqdepth, --aqdepth-cap)     (可选, 默认 None → 无上限, 最大 4,665 m)
top     = dem on land, 0 elsewhere        (:312; --top-source floodplain 时 = z0, 缺则 dem)
bot1    = top − 0.1·aqdepth               (TOP_LAYER_FRACTION :135)
bot2    = top − aqdepth
nlay 2, idomain = [ibound, ibound], delr = delc = 9,250 m
```

### 5.2 NPF — `build_npf` :320

```
K [m/day] = ρ·g/μ · 10^logk · 86400 = 8.476e11 · 10^logk        (ρ=1000, μ=1e-3, g=9.81)
k_top = K(kl2B) where defined else K(lkmc)                        (:334)
k_bot = K(kl1B) where defined else K(lkmc)                        (:335)
k     = max(k, 0.01)                                              (KH_MIN :137, :336–337)
k     = max(30, k·b) / b     per layer, b = 0.1D / 0.9D           (KD_MIN :136, :342–343)  ← 导水系数地板
k     = 20 where NaN                                              (:344–345)
k33   = 0.1·k                                                     (KV_ANISOTROPY :138)
sy    = clip(sy, 0.01, 1); sy = max(sy, 0.11); NaN → 0.11         (:347–350)  ← 地板无条件
icelltype = [0, 0]  (承压/线性; --icelltype 1 → [1, 0] + NEWTON)   (:496–497)
```

bulk K 在 domain 内只有 7 个值（m/day）：{9.2e−5, 3.3e−3 → 都被抬到 0.01, 0.031, 0.36, 0.52, 4.0, 25.5}。
因此 `KD_MIN` 地板在 200 m 厚度下已绑定 **55 %** 的回退格（上层 92 %）；见 §7-4。

### 5.3 IC — :508

`strt = [top, top]`：两层初始水头 = 地表。冷启动；`--icelltype 1` 时这是不收敛的原因之一（§7-7）。

### 5.4 CHD — `build_chd` :468

ibound == 2 的海岸 ring 格，两层 `head = 0`（`SEA_LEVEL` :141）。gv2p41：173,727 格 × 2 = 347,454 条。
内陆大水体（里海等）邻接格若不在 VIC 陆地掩膜内，也会被当作"海洋"设 CHD=0（审计 §2.6，未处理）。

### 5.5 RCH — `build_rch` :357

```
rch  = 0 where NaN; rch = max(rch, 0)                    (:359–361)
flux = rch/1000/365 · area/(DELR·DELC)   [m/day]          (:362, DAYS_PER_YEAR :150)
仅 ibound == 1; 只写 flux > 0 的格; 全部打在 layer 0        (:363–370)
```

gv2p41：2,188,551 条，总量 5.898e10 m³/day。**打在第 1 层**（厚度的 10 %）——`--icelltype 1` 时补给要穿过一个在山区完全干的 20 m 表层（§7-7）。

### 5.6 RIV — `build_riv` :377（**每个陆地格都有条目**）

```
qbank, qmean = 0 where NaN or < 0                                   (:380–381)
width  = max(4.8·√qbank, 0.5)                                       (LACEY_COEF :126, RIVER_WIDTH_MIN :127, :383)
slope  = max(slope, 5e-5) where defined                             (SLOPE_MIN :130, :385)  ← 26,416 大河格触地板
min_dem2 = max(min_dem, 0)                                          (里海/死海等负高程被截)
z0     = z0 < 0 ? max(min_dem2, z0) : z0
depth_bkfl = ((n·√qbank) / (4.8·√slope))^0.6                        (MANNING_N = 0.045 :124)
depth_avg  = ((n·qmean)  / (width·√slope))^0.6 ; < 0.01 → 0         (:398)
bed    = min_dem2 − depth_bkfl
stage  = bed + depth_avg
is_river = land & width ≥ 30 & slope defined & qbank > 0 & bed,stage finite   (RIVER_WIDTH_RIV :128)
真河道:   cond = width · √(2·area) / 1 day                           (BED_RESISTANCE_DAYS :125)
drain 式: stage = bed = head_ini; head_ini = (width > 30 ? z0 或 dem : dem)   (:405)
          cond = max(10, width) · √(2·area) / 1 day                  (DRAIN_WIDTH_MIN :129, :410)
cond > 1e8 → 跳过                                                    (COND_MAX :133; gv2p41 0 格)
```

gv2p41：真河道 630,928 格，drain 式 1,557,623 格。drain 式条目 stage == bed 只能**接收**地下水，
模拟小尺度地表排水——PCR 设计，有意保留：一个 RIV 包同时装真河道与小河排水。

### 5.7 DRN — `build_drn` :446（**每个陆地格**）

```
elev = z0_floodplain                                       (:453)
cond = clip(kq3, 1e-4, 1) · sy · area   [m²/day]           (KQ3_MIN/MAX :140, :454)
cond = 0 where elev NaN → 该格无条目
```

gv2p41：2,123,032 条；比陆地格少的 65,519 格 **恰等于 `KQ3` 的 NaN 格数**。
物理含义是 PCR 线性水库退水 `Q = J·Sy·A·(h − h_drain)`。历史 BASE_S3 子流域最小值逻辑是死代码（恒等于 Z0），未复现。
**DRN 与 RIV 在河道格上有意共存**：RIV = 河道交换，DRN = 洪泛面/浅层排水；下游把 RIV+DRN 求和作为 baseflow。

### 5.8 TDIS / IMS / OC — :487–516

| 项 | 设置 |
| --- | --- |
| TDIS | `nper = 1`，perlen 1 day，1 步；**无 STO 包** → MF6 真 steady state（isimip3b 时代 notebook 误跑成 1 天 transient） |
| IMS | `complexity = COMPLEX`；`outer_dvclose = inner_dvclose = 0.1 m`（legacy 50 m）；`rclose 100 strict`；`simple` 欠松弛 γ = 0.9；`bicgstab`；outer 300 / inner 1000 |
| Newton | 仅 `--icelltype 1`：`NEWTON UNDER_RELAXATION`，icelltype `[1, 0]` |
| OC | HEAD ALL、BUDGET ALL → `.hds`、`.cbb` |
| 可执行 | `07mf_input/executable/mf6`（:110） |

---

## 6. 输出产品与下游消费

| 文件 | 变量 | 定义（`postprocess` :546） |
| --- | --- | --- |
| `mf_ss_<tag>_gwl.nc` | `gwl_l1`, `gwl_l2` | 两层水头 m，非陆地 NaN |
| `mf_ss_<tag>_wtd.nc` | `wtd` | `top − gwl_l1`（:561） |
| | `wtd_landsurface` | `dem − gwl_l1`（:563）；**`--top-source dem` 下与 `wtd` 逐位相同** |
| | `subcell_relief` | `dem − top`（:564）；**`--top-source dem` 下恒 0** |
| | `cpr_valid` | `subcell_relief ≤ 25` → 1（`CPR_RELIEF_MAX` :143）；**生产配置下恒 1** |
| `mf_ss_<tag>_baseflow.nc` | `baseflow_mmday` | `−(RIV + DRN) / area × 1000`，正 = 地下水到地表（:588–590） |
| | `riv_exchange_m3day`, `drn_flux_m3day` | 逐包通量（MF6 符号：正 = 入含水层） |
| `mf_ss_<tag>_riv_drn_params.nc` | width, depth_bkfl, bed, stage, riv_cond, is_river, drn_elev, drn_cond | 静态几何 |
| `mf_ss_<tag>_report.json` | run / inputs / domain / packages / budget_m3day / heads | 预算：RCH_in, RIV_leakage_in, RIV_baseflow_out, DRN_out, CHD_in/out, discrepancy_pct |

**耦合插件（`01oc_natural/01script/`）读的仍是旧一套**，靠四个转换脚本对接（并行 agent 2026-09 加）：

| 插件读的 | 位置 | 与 steady state 的差异 | 转换脚本 |
| --- | --- | --- | --- |
| `daily_bankfull_mf_ss_gwl_5minDRN.nc` 初始水头 | `config_module.py:53` | 2025 年 07 notebook 产物，单变量 `gwl(layer,lat,lon)` | `build_coupled_initial_head.py` |
| `bankfull_discharge_1979_2010_vicwur5min.nc` | `:43` | **monthly** bankfull 1979–2010 | `build_coupled_qbank.py` |
| `Z0_floodplain_oc.nc` / `min_dem_oc.nc`，不 clamp | `:45–46` | legacy PCR 面，与 v2 中位差 8–9 m、最大 2,965 m | `build_coupled_surfaces_v2.py` |
| `landmask_oc.nc` / `ibound_oc.nc` | `:52, :54` | **2,288,857 格（含格陵兰 100,306）** | `build_coupled_domain_inputs.py`（复用 `build_ibound`） |
| `OUT_GWRECHARGE` 逐月 | `vic_runner.py:284` | `/endday/1000` mm/月 → m/day | — |
| RIV+DRN → `discharge_mf` | `mf_run.py:321` | `(RIV+DRN)/86400/days × −1`：**已核实为 bug，低估 28–31×**（§7-12） | — |

---

## 7. 已知问题与失效项（按输入项归并）

1. **`aqdepth` 39.5 % 回退 200 m**（:304）。NaN 语义是"按定义无沉积盆地"（de Graaf 50 m 起伏判据，本格网复原一致率 84.8 %）。
   200 m 是从 de Graaf 原脚本 `cover(…, 200.0)` 逐字继承，无依据。但——
2. **水位由 DRN 排水高程决定，不由厚度决定。** 全域回退格：WTD 与厚度相关 **−0.045**，与 `dem − drn_elev` 相关 **0.745**，中位只差 6.7 m；
   回退格排水高程中位低于格顶 **128.5 m**，**32.7 %** 在含水层底之下。报出的"埋深"一阶上就是格内地形起伏。
   Jasechko 井对比（52,065 格，作业 42833252，2026-09-12）：偏差随起伏从 +1.5 m（起伏 0–10 m）涨到 +179.8 m（>100 m）；
   减去起伏后各组残差 −2…−9 m；回退格 +102.3 m 的偏差里 95.4 m 是参照面，**残差 −3.2 m**；MedAE 103 → 17 m。
   即模型水头基本对，`wtd` 的参照面（格平均 DEM）错。
3. **`cpr_valid` 保护从未触发**：`subcell_relief = dem − top`，生产配置 `top = dem` → 全域 2,188,551 格恒 0，`cpr_valid` 恒 1，
   `wtd ≡ wtd_landsurface`（已实测）。它想量的起伏正是第 2 条的 `dem − drn_elev`。
4. **`KD_MIN = 30` 是山区的事实参数**：200 m 时已绑定 55 % 回退格；改 50/20 m 时这些格导水系数逐位不变；
   实跑（安第斯窗口）改 50 m 只让回退格水位中位浅 15.6 m，却把"水头低于含水层底"从 86 % 推到 99 %，baseflow −13 %。
5. **`SY_FLOOR = 0.11` 无条件**（:349）：de Graaf 原意 `ifthenelse(aqdepth > −999.9, max(sy, 0.11), sy)` 只在含水层区抬，
   原实现 cover-first bug 使其全域生效，被继承。sy 只进 DRN 传导度。
6. `sy` 源数据 1,162 格 > 1（最大 10.96），被 clip 到 1，不影响结果。
7. **`--icelltype 1` 结构性不收敛**：原容差、两档放宽、热启动四种全失败；热启动 649→98→52 m 后锁进 dvmax = −1120.8 m 极限环，
   等于该格排水高程低于格顶的落差——排水高程在含水层底之下时可转换单元脱水→DRN 关闭→反弹→震荡。
   另两处结构原因：RCH 打在 20 m 表层（:370）；`KD_MIN` 按整层厚度算，部分饱和时失效。审计 §5c 已列为"不再计划"。
8. `SLOPE_MIN = 5e-5`（26,416 大河格触地板，legacy 是丢弃条目）；`min_dem` 截 ≥ 0（里海/死海失真）；均一 DELR + 面积补偿（PCR 传统）。
9. `l1/l2` 命名反转（注释与数值相反，赋层正确；已追溯，见 §4）。0.1/0.9 分层是弱透水层厚度规则的全域推广，88 % 的格并无弱透水层。
10. CHD：内陆大水体邻接格被当海洋 datum=0（审计 §2.6，未处理）。
11. `terrain clamp`：v2 下仍 clamp 了 152 格 z0——v2 的 30″ 块与 VIC 5′ 均值并非完全同一像元集合。
12. **`mf_run.py:321` 单位 bug（2026-09-13 核实）**：`total_array = (RIV + DRN) / 86400 / self.end_date.day * -1`。
    耦合模型 `time_units = "DAYS"`、`perlen = 月天数`（`mf_run.py:68–70`）；MF6 cbb 的 `q` 是**模型时间单位下的速率**，即 m³/day，
    与 perlen 无关——实证：steady state 窗口 perlen 1 天 vs 30 天，RIV/DRN/RCH 的 cbb 逐位相同（作业 42833260，
    `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/smoke/perlen_test.json`）。m³/day → m³/s 只需 `/86400`；
    再 `/days` 是把速率当成了月体积（原注释 `# baseflow_array is m3/month`，commit `e273d64` 2025-04-28；`7a8e9be` 只删了注释）。
    VIC routing 端 `routing.h:73` 要的是 m³/s 的瞬时速率、每步叠加（`rout_basin_run.c:118–123`）。
    **后果**：所有耦合运行（2025-04 起）喂给 routing 的地下水贡献只有应有的 1/28–1/31，且按月长度虚假调制。
    量级：gv2p41 全球 RIV+DRN = −6.18e10 m³/day → 正确 7.15e5 m³/s（≈22,500 km³/yr，全球 baseflow 量级）；
    现行代码给 2.4e4 m³/s（≈750 km³/yr，仅全球径流的 2 %）。steady state 产品不受影响（perlen = 1 时速率与体积数值相同，
    `baseflow_mmday = -(RIV+DRN)/area·1000` 正确——这也是 bug 在 steady state 里暴露不出来的原因）。
    **修法**：删去 `/ self.end_date.day`；并给 `discharge_mf` 加 `units = "m3 s-1"`（`vic_runner.py:54,114` 现无单位属性）。
    本次未改 `01script/`。
13. 耦合插件四处沿用旧输入（§6 表），**均在 steady state 之外**，但决定耦合结果。

第 1–4、7 条的完整证据与实验在 [`…含水层厚度数据源调查_20260907.md`](MODFLOW_SteadyState_含水层厚度数据源调查_20260907.md) §2、§3.6、§3.7。
第 2 条的井对比是 2026-09-12 追加，产物 `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/relief_bias.json`。

---

## 8. 复现

| 步骤 | 命令 / 位置 | 实测 |
| --- | --- | --- |
| recharge + discharge | `monthly_mean_recharge_discharge.py --monthly-glob … --year-start 1979 --year-end 2019 --domain … --output …`（Snellius） | `inputs_prod41yr_gwm_v1/mean41yr_…nc` |
| bankfull | [`slurm/mf_bankfull_preprocessing.slurm`](../slurm/mf_bankfull_preprocessing.slurm) → `bankfull_preprocessing.py --discharge-glob … --var OUT_DISCHARGE` | `…/bankfull_discharge_daily_1979_2019_…nc` + `.qa.json` |
| 地形面 v2 | `recompute_floodplain_surfaces.py`（一次性，2026-08-22） | `10mf_ss_rebuild/surfaces_v2/floodplain_surfaces_v2.nc` + `.calibration.json` |
| steady state | [`slurm/mf_steady_state_global.slurm`](../slurm/mf_steady_state_global.slurm)：`mf6_steady_state.py --output-root … --tag … --surfaces v2 --top-source dem --icelltype 0 --dvclose 0.1 --rclose 100` | `10mf_ss_rebuild/mf_ss_gv2p41_*`，8 min 21 s |
| subset smoke | 同脚本加 `--subset lat0,lat1,lon0,lon1`（负数用 `--subset="-35,…"`；tag ≤ 9 字符，MF6 模型名 16 字符上限；窗口需含海岸否则 CHD 为空建包失败） | < 10 s |
| 输入 QA | `qa_mf_ss_inputs.py`；`qa_aquifer_thickness_gap.py`；`qa_aqdepth_provenance.py`；`qa_aqdepth_estimator_identity.py`；`qa_aqdepth_fallback_sensitivity.py`；`qa_drain_elevation_control.py` | `outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/qa/` |
| 运行对比 | `compare_ss_heads.py`；`compare_ss_subset.py`；`compare_ss_heads_vs_observations.py` | 同上 |
