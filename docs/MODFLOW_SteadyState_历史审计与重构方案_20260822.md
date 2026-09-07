# VIC-WUR–MODFLOW 6 Global Steady-State：历史审计与重构方案（Phase 1–5）

日期：2026-08-22
状态：**全部五个 Phase 完成**。Phase 4 实现见 `scripts/modflow_steadystate/`；Phase 5 验证结果见文末 §5。
所有历史 notebook/script 均只读取，未修改。

---

## 1. Phase 1 — 历史重建：现存三代逻辑

### Generation A — isimip3b 系列（2024-09 ~ 2025-04，已过时）

文件：`/lustre/nobackup/WUR/ESG/liu297/vic_global/isimip3b/Global_steadystate_mf6_isimip3b{,_fix,_fix2,_fix_addDRN}.ipynb`

- 格网：PCR-GLOBWB clone map，**2160×4320（90S–90N 全球）**。
- landmask：`vic_runcell_expand.nc`（VIC run_cell 展到 PCR 格网）。
- 水文输入：Bryan 将 30 arcmin VIC 结果重采样到 5 arcmin（1970–2014，GFDL-ESM4/isimip3b）。
- **qbank = 30 年平均 discharge（`qbank.nc`），不是真正的 bankfull**（notebook 注释自己承认）。
- 水文地质参数全部来自 PCR-GLOBWB inputmaps（damc_ave、lkmc_ave、kl1B/kl2B、Recess_NEW、StorCoeff_NEW、conflayers4、dem_floodplain/min、gradient、basin_expanded）。
- `fix_addDRN` 版本加入 DRN（PCR BASE_S3 逻辑）。
- **Bug：STO 用 `transient=True` + 1 天 stress period，名义 steady state 实际是 1 天 transient**。
- 后处理与 PCR-GLOBWB baseflow 对比。

### Generation B — 99input_processing 系列（2025-02 ~ 2026-01，最新 steady-state 逻辑）

目录：`/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/99input_processing/`

- 格网切换到 **VIC-WUR 原生 5 arcmin，1680×4320（56S–84N）**；landmask = VIC `run_cell`（当时仍含 Greenland）。
- `01Bankfull_discharge_calculation.ipynb`：monthly discharge 1979–2010 → 年最大值 → Weibull plotting position → RP=1.5 插值 → `bankfull_discharge_1979_2010.nc`。
- `06Bankfull_discharge_calculation_daily.ipynb` + `06bankfull_discharge_calculation_daily.py`：同一统计方法，但换 **daily discharge**（`07TestRun/results/nat_g_r_daily/`，1979–2018 共 40 年）→ `bankfull_discharge_daily_1979_2018.nc`。
- `02steady_state_mf_noDRN.ipynb`：VIC 格网 steady state，无 DRN，monthly bankfull。
- `03Update_steady_state_mfDRN.ipynb`：+DRN，monthly bankfull（workspace_floris，2026-03 为同事重跑）。
- `07steady_state_mf_DRN_dailybankfull.ipynb`：**当前最完整的 steady-state 实现**：+DRN + daily bankfull，`STO steady_state=True`（修正了 Gen A 的 transient bug），导出 gwl/gwd/baseflow 与 `riv_static_params.nc`；其 head 输出 `daily_bankfull_mf_ss_gwl_5minDRN.nc` 是 transient/online 运行的初始水头。
- `05offline_transient_mf.py` / `08_offline_transient_mf_dailybankfull.py`：逐月 transient 循环（08 现有路径 bug：`input_` 未定义、字符串拼接缺分隔符，as-is 跑不了）。
- `09RemoveGreenland.ipynb`：从 domain 中去掉 Greenland（产物后来演化为 `03vic_input/vic_global_5min_domain_nogl.nc`）。

### Generation C — 01script 在线耦合（当前生产线）

文件：`01oc_natural/01script/{config_module,mf_run,vic_global_online_full,vic_runner}.py`（git 管理，持续维护到 2026）。

- VIC 用 `vic_global_5min_domain_nogl.nc` + `vic_global_5min_params_nogl.nc`（**2,188,551 active cells，无 Greenland**）。
- MODFLOW 静态输入冻结在 `07mf_input/*_oc.nc`；每月循环：VIC → OUT_GWRECHARGE/OUT_DISCHARGE → MODFLOW（RCH/RIV/DRN/CHD）→ RIV+DRN 通量合并 → `discharge_mf` 强迫 → 下月 VIC routing。
- **仍使用 monthly bankfull（`bankfull_discharge_1979_2010_vicwur5min.nc`），而 steady state 07 用的是 daily bankfull——两者不一致。**

---

## 2. Phase 2 — 科学审计要点

### 2.1 Domain 对齐（重点确认）

数据核对结果（本次实测）：

| mask | active cells | Greenland |
|---|---|---|
| VIC `params_nogl` / `domain_nogl` | 2,188,551 | 已排除 |
| MODFLOW `landmask_oc` / `ibound_oc`（07mf_input，也是 07 notebook 所用 run_cell） | 2,288,857 | **仍包含（多 100,306 格）** |

空间比较：VIC active ⊂ MODFLOW active，差集恰好 100,306 格，全部位于 59.7–83.6°N（Greenland）；Greenland 之外两套 mask **逐格完全一致**。→ 唯一需要修正的就是 MODFLOW 侧移除 Greenland 并重建 CHD ring。

### 2.2 Recharge

- 变量 `OUT_GWRECHARGE`，来源 `mean30year_1979_2010_vicwur5min.nc`（cdo timmean 年累积），units=mm，cell_methods=time:sum → **实际是 mm/year**（全球均值 227 mm/yr，合理）。
- 07 中 `/(1000*365)` → m/day，正确；再乘 `cellarea/(delcol*delrow)` 是对"均一矩形格网 DIS"的面积补偿（PCR 传统做法，体积守恒，保留但需写明）。
- 负值截为 0（VIC recharge 最小 −1.3e-9，无实际损失）。
- Bug（低危）：`rch_nat[landmask ==1 & (rch_nat==missingvalue)]=0` 运算符优先级错误，实际语义不是写的那个意思。
- Gen A 的 PCR recharge 残留仅存在于 isimip3b 目录，Gen B/C 已全部替换为 VIC。

### 2.3 Mean discharge

`OUT_DISCHARGE` m³/s（time:mean），直接进 Manning 公式求 `riv_depth_avg`，量纲自洽。生产线中逐月 discharge 来自 VIC 输出（`vic_runner.PostProcessVIC`）。

### 2.4 Bankfull discharge（三个实现的比较结论）

- 01（monthly）与 06（daily）**统计方法完全相同**：calendar-year annual maxima → Weibull plotting position RP=(n+1)/rank → 在 RP=1.5 处线性插值；n<10 年返回 NaN。08 不是计算者而是消费者。
- 方法本身（empirical Weibull + AMS + Q1.5）是 bankfull 的标准做法（Leopold/Wolman、Dunne & Leopold），且 RP=1.5 位于经验分布内部（40 年数据 rank 27–28 之间插值），**无需拟合分布，statistically 稳健**。
- 关键差别是输入分辨率：monthly AMS 系统性低估洪峰。**daily 版（06）是更合理的基础**。
- 实测诊断（daily 1979–2018 产品 vs 30 年平均 discharge）：Qbank<Qmean 仅 0.10% 格点；但 Qbank/Qmean 中位数 26.6（p5=9.2，p95=68.5），headwater 小格点比值异常偏大，直接影响 `riv_width=4.8√Qbank` → RIV conductance。需要在新 workflow 中输出分级诊断而不是盲目采用。
- 已知问题：零流量格 37,819 个（bankfull=0 → 宽度被 floor 到 0.5 m，走 drain 分支，行为可接受但应显式处理）；calendar-year AMS 对南半球雨季跨年略有削峰风险（可选 water-year）；**生产线（Gen C）用 monthly bankfull、steady state（07）用 daily bankfull，必须统一**。

### 2.5 River geometry 链（从代码重建）

```
Qbank ──> riv_width = 4.8·√Qbank            (Lacey 型经验式, m)
Qbank, slope ──> riv_depth_bkfl = ((n·√Qbank)/(4.8·√S))^(3/5)   (Manning + Lacey 宽度)
min_dem − riv_depth_bkfl ──> riv_bot (河床高程)
Qmean, width, slope ──> riv_depth_avg = ((n·Qmean)/(w·√S))^(3/5)
riv_bot + riv_depth_avg ──> riv_stage (河流水位)
width ≥ 30 m: RIV cond = width·√(2·cellarea)/resistance (resistance=1 day)
width < 30 m: 转为 drain 式条目（stage=bed=地表/floodplain 高程, cond 用 drn_width=max(10,w)）
```

问题：slope<5e-5 时以 missingvalue(-9999.9) 传播，靠 `rbot>10000` 过滤兜底（脆弱但结果正确）；`min_dem<0` 截为 0（低于海平面的内陆区如里海/死海失真）；**online 版 `config_module.get_riv_param` 有真实公式 bug**：`riv_depth_avg1 = (n·Q)/(w·√S)**(3/5)` 括号错位，指数只作用于分母（notebook 版是对整个商取 3/5 次方）——两套代码不等价。

### 2.6 CHD

3×3 卷积（含对角）两轮 → 沿海 2 格宽 ocean ring，ibound=2，两层 head=0。岛屿自动覆盖；RIV/DRN 只落在 land cells，无 overlap。风险点：不在 VIC landmask 内的内陆大水体（里海等）邻接格会被当作"ocean"设为 CHD=0，datum 与实际水位不符——需在新版中做内陆水体检查。移除 Greenland 后 ibound/CHD ring 必须重建（Greenland 格变 inactive，不产生新的假海岸线）。

### 2.7 DRN（重点）

- **Drain elevation：subcatchment-minimum（BASE_S3）整段是死代码**。因为 `aqdepth` 已被填充为 ≥0（>-999.9 恒真），`BASE_S3 = max(Z0_floodplain, BASE_S3)` 恒等于 `Z0_floodplain`（BASE_S3 ≤ Z0 by construction）。实际 drain elevation = floodplain DEM 高程（`dem_floodplain_05min`，PCR 的 DEM 分位数产品），逐格 based，未平滑。`ldd/basin_expanded`（PCR 流域图）只被死代码使用，可以放弃。
- **Drain conductance = clip(KQ3,1e-4,1) · Sy · cellarea**，单位 [1/day]·[-]·[m²] = m²/day ✓。物理含义是 PCR-GLOBWB 的线性水库退水参数化（Q = J·Sy·A·(h−h_drain)），physically defensible，但 KQ3（Recess_NEW）是 PCR 校准产物，provenance 属"可用但存疑"。
- DRN 覆盖所有 land cells，与 RIV 在河道格 overlap——这是 PCR 设计（RIV=河道交换，DRN=洪泛区/浅层排水）。下游把 RIV+DRN 求和作为 groundwater→routing 的 baseflow（`mf_run.PostProcessMF.get_baseflow_array` → `discharge_mf` 强迫），**未双算也未遗漏，但 DRN 的 river leakage 方向不存在（DRN 单向），语义需在文档中写清**。
- **疑似单位 bug（生产线）**：`total_array = (RIV+DRN)/86400/days·(−1)`。MF6 budget 是速率（m³/day），除以 86400 得 m³/s 后**再除以天数疑似多除一次**（≈30× 低估），除非 VIC 侧强迫另有约定。需要单独核实 VIC `discharge_mf` 的预期单位（这是 transient 耦合问题，不阻塞 steady-state 重构，但必须记录）。

### 2.8 Steady-state 求解与水量平衡

- 07 已用 `steady_state=True`（正确）；但 **IMS 容差极松：outer/inner_dvclose=50 m，rclose=1000**——head 收敛判据 50 米对 steady state 无意义，必须收紧并检查 budget discrepancy。
- 现有 notebook 只打印 RCH/RIV/DRN 总量，从未闭合 RCH vs (RIV+DRN+CHD) 全预算，也没读 listing 的 percent discrepancy。新版必须输出完整 budget 表。
- `icelltype=0`（confined 线性化，靠 KD floor=30 m²/day 保稳）是 PCR 传统近似；换 unconfined 会显著改变收敛性——作为决策项保留给用户。

### 2.9 PCR-GLOBWB legacy 分类

| 类别 | 内容 |
|---|---|
| still appropriate | 水文地质参数（damc/lkmc/kl1B/kl2B/StorCoeff/conflayers）、Lacey 宽度与 Manning 深度经验式、Z0_floodplain/min_dem（DEM 产品，将来可用自家 05Elevation 重算）、均一 delr/delc + cellarea 补偿（结构化格网的标准 workaround，保留但写明） |
| needs replacement by VIC-WUR | recharge、discharge、bankfull（Gen B/C 已完成）、landmask/ibound（**尚差 Greenland**）、Clone map（仅用于 delr/delc，可用显式常数替代） |
| scientifically questionable | KQ3 退水系数（PCR 校准继承）、resistance=1 day（任意常数）、IMS 容差、icelltype=0、min_dem 截 0 |
| unclear provenance | dem_floodplain 的分位数定义（PCR 文档层面） |
| harmless naming | l1/l2 命名反转、qbank 在 Gen A 实为均值等历史注释 |
| 可放弃 | BASE_S3 subcatchment 死代码及其依赖 `basin_expanded/ldd`；Gen A 全部 isimip3b notebook（保留为 evidence） |

---

## 3. Phase 3 — 新 workflow 方案（待确认）

结构（bankfull 与 model construction 解耦）：

```
30-year VIC-WUR daily routed discharge
        ↓  scripts/bankfull_preprocessing.py  (Slurm, dask)
1.5-yr RP bankfull + QA 诊断 (Qbank≥Qmean、valid-year、ephemeral 分类)
        ↓
validated bankfull product (nc, 带 provenance 属性)
        ↓  scripts/mf6_steady_state.py
domain (VIC domain_nogl, 无 Greenland) → ibound/CHD ring 重建
RCH (long-term mean VIC recharge, m/day, fail-fast 输入接口)
RIV/DRN 构建（清理后的几何链，显式区分 width/depth/bed/stage）
MF6 steady-state (STO 省略, IMS 收紧) → run
        ↓
diagnostics: 全预算闭合表、RCH↔RIV/DRN/CHD 分配、head/wtd 空间检查
        ↓
outputs: gwl / wtd / baseflow / riv_static_params + validation report
```

三个输入接口显式预留、缺失即 fail（绝不回退到 PCR/旧文件）：
`RECHARGE_INPUT`（30 年平均 VIC recharge）、`DISCHARGE_INPUT`（30 年平均 routed discharge）、`BANKFULL_DISCHARGE_INPUT`（bankfull preprocessing 产物）。

保留：CHD ring 算法、Lacey/Manning 几何链（清理实现）、KQ3·Sy·A conductance、PCR 水文地质参数、面积补偿。
修改：Greenland 移除并重建 ibound、IMS 容差、RIV 公式统一（修 config_module 的括号 bug 语义）、显式 QA/预算。
放弃：BASE_S3 死代码、basin_expanded 依赖、Gen A notebook 逻辑。

### 待用户决策的科学选择

1. **Bankfull 基础**：推荐 daily AMS + Weibull RP1.5（06 逻辑），在最终 30 年产品上重算；现有 `bankfull_discharge_daily_1979_2018.nc` 可作接口占位。是否接受？
2. **Qbank/Qmean 中位数 26.6** 是否可接受（影响河宽/conductance），还是要在 bankfull QA 中加上限/分级处理？
3. **icelltype**：维持 confined（=0，PCR 传统，稳定）还是改 unconfined？推荐先维持 confined。
4. **IMS 容差**：推荐 outer/inner_dvclose ≈ 0.01–0.1 m、rclose 按格面积缩放；全球模型运行成本会上升。
5. **width<30 m 的小河处理**：维持 PCR 的"RIV 内 drain 式"设计，还是显式拆到 DRN？推荐维持但写明语义。
6. **生产线 monthly vs daily bankfull 不一致**、以及 `PostProcessMF` 疑似 ÷days 单位 bug：是否列入本次修复范围（涉及修改 01script，需单独授权）？

---

## 3b. 用户决策记录（2026-08-22）

1. Bankfull = daily AMS + Weibull RP1.5，现有 `bankfull_discharge_daily_1979_2018.nc` 作接口占位，30 年新产品就绪后换路径。
2. Qbank/Qmean 中位数 26.6 接受现状。
3. icelltype=0 维持；可做 unconfined（=1）测试但预期难收敛。
4. IMS dvclose 收紧到 0.1 m。
5. 小河维持 RIV 内 drain 式设计，语义写入 docstring。
6. 生产 bug 只关心 `vic_coupled/VIC/vic/plugins/modflow`：核查结果——**riv_depth_avg 括号 bug 仍在（config_module.py:475），待用户安排修改**；÷days 单位 bug 已在 plugin 中修复（`modflow_rate_to_vic_discharge`）。另发现 plugin qbank 仍指向 monthly bankfull，与 daily-bankfull 初始水头不配套。

## 5. Phase 4–5 — 实现与验证结果（2026-08-22）

实现：
- `scripts/modflow_steadystate/bankfull_preprocessing.py`（daily AMS + Weibull RP1.5 + QA JSON + provenance）
- `scripts/modflow_steadystate/mf6_steady_state.py`（domain=`domain_nogl` 无 Greenland；无 STO 包=真 steady state；dvclose=0.1；RIV/DRN/CHD 语义文档化；slope floor 5e-5 替代 legacy 的静默丢弃；完整预算闭合诊断；`--subset` smoke test；`--skip-run`；三输入 fail-fast）
- Slurm：`slurm/mf_steady_state_global.slurm`、`slurm/mf_bankfull_preprocessing.slurm`
- 输出目录：`01oc_natural/10mf_ss_rebuild/`（新建，未触碰历史目录）

验证（Slurm jobs 42131377/42131378，均 COMPLETED）：

| 检查项 | 结果 |
|---|---|
| VIC/MODFLOW active domain | **2,188,551 格完全一致**（无 Greenland），CHD ring 173,727 格 |
| MF6 收敛 | 正常终止，424 total iterations，dvclose=0.1 满足；求解 3.5 min，全程 9 min，MaxRSS 10 GB |
| 预算闭合 | discrepancy −2.0e-6 %（listing PERCENT DISCREPANCY −0.00） |
| Recharge 去向 | RCH 91.0e9 m³/day → RIV baseflow 48.6% + DRN 49.9% + CHD 净流出 0.7%；RIV leakage 回补 4.3e9 |
| RIV 构成 | 2,188,551 条目 = 433,886 真河道 + 1,754,665 drain 式；25,373 平坦大河被 slope floor 保留（legacy 会静默丢弃） |
| bankfull v2 交叉验证 | 与现有 daily 产品 **逐格 max\|diff\|=0**（方法完全复现）；QA：Qbank<Qmean 0.16%，零流量 37,819 格 |
| WTD vs 07 基线 | median diff 0.00 m，95% 格点 \|diff\|<1 m；极值（−2414/+4357 m）与基线一致 |
| baseflow vs 07 基线 | 均值 0.629 vs 0.617 mm/day，空间相关 0.918（差异来自 Greenland 移除、slope floor、收敛收紧） |
| 已知继承特征 | 极端承压（wtd<−100 m 共 4,371 格）集中于安第斯等陡峭地形（confined 线性化 + 均一矩形格网的固有 artifact，新旧版本相同，非本次引入） |

### 5b. 极端承压格点成因与 unconfined 测试（2026-08-23 补充）

成因（安第斯窗口 -15~-5°S/80~70°W 实测解剖）：单个 5 arcmin 格内地形起伏可达 2600 m
（例：-10.79°S/-77.04°W 格均 DEM=4317 m，格内最低点/floodplain=1710 m）。模型顶面取格均
DEM，而 RIV/DRN 排水基准在谷底 floodplain——水头被区域性钉在 floodplain 水位上，与本格
格均 DEM 相减后就产生 ±2000 m 量级的"假极端 WTD"（正负两端是同一现象的镜像）。

对照试验（Andes 窗口，其余设置同基线）：

| 方案 | 收敛 | wtd min | wtd<-100 m 格数 | 结论 |
|---|---|---|---|---|
| confined 基线 | ✓ | -2414 m | 227 | 现状 |
| confined + aqdepth cap 500 | ✓ | ≈不变 | ≈不变 | **无效**（主通道非底层导水率） |
| **confined + top=Z0_floodplain** | ✓（闭合 3e-6%） | **-3 m** | **0** | **有效**：极端承压消失，mean wtd 343→75 m，artesian 格全部变为米级谷底出流 |
| unconfined [1,0] | ✗ | — | — | 单格 ±2404 m 干湿翻转振荡 |
| unconfined [1,0] + cap500 | ✗ | — | — | 同模式 |
| unconfined [1,1] | ✗ | — | — | 同模式 |
| unconfined [1,0] + floodplain-top | ✗ | — | — | 同模式（±1492 m，另一峡谷格） |

结论：
1. unconfined 在当前分辨率/层几何下**结构性不可行**（顶层整层位于水位之上→Newton 干湿
   翻转；非求解器参数问题），与预期一致。confined（icelltype=0）维持为生产方案。
2. 极端承压的**有效控制手段是 top=Z0_floodplain**（层顶与排水基准一致；山体高于谷底部分
   视为非饱和带）。这是层几何的科学改动，**待用户决策**是否采纳——若采纳可在
   mf6_steady_state.py 加 `--top-source floodplain` 选项并做全球重跑对比。
3. `--aqdepth-cap` 与 `--icelltype 1`（自动 Newton）选项已加入脚本，供后续实验。

### 5c. Floodplain/min_dem 重算与五方案全球对比（2026-08-23）

根因确认：legacy `Z0_floodplain`/`dem_min` 来自 PCR DEM，与 VIC DEM（HydroSHEDS 30″ 均值，
自检偏差 0.00 m）在陡峭地形错配达 2400 m，全球 128,740 格 Z0 高于本格地表 10 m 以上——
这是承压极值的直接机制。

重算（`recompute_floodplain_surfaces.py`，job 42131616）：HydroSHEDS 30″ 每格 10×10 块内
归约；Z0 分位经 815,706 个平坦格经验定标选 **P1**（MAE 12.7 m，bias +1.0 m；说明 PCR 原始
定义≈格内最低点附近）。产物 `10mf_ss_rebuild/surfaces_v2/floodplain_surfaces_v2.nc`，
Z0>dem+10m 格数 128,740→0。PCR 的两个 DEM 面正式退役。

五方案全球对比（均收敛、预算闭合 ~1e-6%；WTD 均为相对 VIC 地表口径）：

| 方案 | WTD mean/min (m) | <-100 m | artesian 格（<-10 m） | RIV/DRN | baseflow corr vs 基线 |
|---|---|---|---|---|---|
| legacy 基线 | 135.9 / -2414 | 4,371 | 151,882 | 49/50 | — |
| clamp dem-top | 137.3 / -117 | 2 | 93,257 | 46/52 | 0.934 |
| clamp fp-top | 138.5 / -114 | 2 | 70,688 | 78/22 | 0.911 |
| **v2 dem-top（推荐生产）** | 132.0 / -117 | 2 | 35,447（342） | 44/55 | 0.892 |
| v2 fp-top | 133.2 / -114 | 2 | 6,358（336） | 78/21 | 0.873 |

要点：
- v2 dem-top 的 35,447 个 artesian 格中仅 3,814 格超 1 m、342 格超 10 m、13 格超 50 m——
  属于物理合理的谷底出流带，不再是 artifact。
- top-source 对总 baseflow 几乎无影响（gv2 vs gv2fp 相关 0.979，均值 0.62–0.63 mm/d）；
  fp-top 的 78/22 分配是 DRN 与 drain 式 RIV 触发高程重合后的份额转移，非水量变化。
- **推荐生产配置：`--surfaces v2 --top-source dem --icelltype 0 --dvclose 0.1`**（已设为默认）。
  理由：层几何与 VIC 地表一致（CPR/WTD 口径最简单，cpr_valid 恒 1 无需掩膜）、RIV/DRN 语义
  与 legacy 连续、artesian 已降至物理合理水平。fp-top 保留为选项。
- capillary rise 控制：EVT 参考面锚定 VIC 地表 + `_wtd.nc` 的 `wtd_landsurface`/`cpr_valid`
  字段双保险（`CPR_RELIEF_MAX=25 m`）。

遗留事项（2026-08-23 更新）：
- **生产配置（已采纳）**：`mf6_steady_state.py --surfaces v2 --top-source dem --icelltype 0
  --dvclose 0.1`（全部为脚本默认值）。生产用 steady-state 产品 = `10mf_ss_rebuild/` 下
  tag `gv2` 的一套（gwl/wtd/baseflow/riv_drn_params）；耦合初始水头与 CPR 掩膜从
  `mf_ss_gv2_wtd.nc`（`wtd_landsurface`/`cpr_valid`）与 `mf_ss_gv2_gwl.nc` 取。
- 30 年最终 VIC-WUR 产品就绪后：改 `mf6_steady_state.py` 顶部三个输入路径 + 重跑
  bankfull Slurm + steady state Slurm（全链 <1 小时），产物替换 gv2 一套。
- `vic_coupled` plugin 括号 bug：**已修复并核验**——`vic_coupled/VIC` repo commit
  `5702a97c`（branch `modflow_coupled`，已推 origin）与 `db34c0df`
  （branch `monthly_veghist_forcing`，已推 origin，working tree 已含修复）。
  注意：`vic_coupled/VIC` 当前 checkout 在 `fix-surf-eb-errorprint-canoplayerbnd`
  分支，**不含该修复**——从该 checkout 运行仍会用旧公式；后续 branch merge 时处理。
- plugin qbank 仍指向 monthly bankfull（`bankfull_discharge_1979_2010_vicwur5min.nc`），
  待与 daily 产品/新初始水头配套更换（用户后续安排，可与 merge 一起做）。
- 可选敏感性：`--top-source floodplain`、Z0 分位（P5 等）、`--aqdepth-cap`——一条命令即可。
- unconfined（`--icelltype 1`）：已确认结构性不可行，除非层几何重设计，不再计划。

## 4. 本次核对使用的证据

- notebook 代码提取：scratchpad `extracted/*.txt`（session 临时目录）。
- 数据核对脚本：scratchpad `inspect_inputs.py`（mask 计数、Greenland box、bankfull 统计、单位属性均为实测）。
- git（01oc_natural repo，只读）：`f0248de` fix rch unit error、`5895054` fix wrong negative values when saving modflow baseflow 等。

## 6. 后续（2026-09-07 追加）

三个 REQUIRED 水文输入已从本文档记录的 2025 占位产品换成 41 年 NAT-PCV 生产
（GWM=TRUE 臂）的正式产品，见 `MODFLOW_SteadyState_输入更新_prod41yr_20260906.md`。
两处需要回头修正本文档的数字：

- §2.2 的"全球均值约 227 mm/yr"是**不加权、且在全部有效格上**量的。占位产品
  在 active domain 内的面积加权均值是 243.97 mm/yr。新产品对应的两个数是
  154.9 与 158.0 mm/yr（与 spin-up 独立量得的 G 轨 161.0 相符）。
- §2.4 的"零流量格 37,819"同样是在全部有效格上量的，其中 **37,621 个落在
  §2.1 说的那 100,306 个格陵兰格里**，active domain 内只有 198 个。
  新产品是 217 个，与旧产品实质一致，不是数量级变化。

`10mf_ss_rebuild/` 的 gv2 等产品未动；全球 steady-state 正式运行仍未做。
