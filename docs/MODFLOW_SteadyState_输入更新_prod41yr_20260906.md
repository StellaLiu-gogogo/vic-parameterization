# MODFLOW steady-state 三个水文输入更新为 41 年 NAT-PCV 生产结果（2026-09-06）

把 `mf6_steady_state.py` 顶部的三个 REQUIRED 输入从 2025 年的占位产品换成 41 年
（1979–2019）NAT-PCV 生产结果的正式产品，并用 subset smoke 证明接口读得通。

**范围**：只到产品交付与接口验证为止。全球 steady-state 正式运行、耦合初始水头替换、
插件里的 qbank 更换都**不在**本次范围内，`10mf_ss_rebuild/` 的 gv2 产品未动，
`07mf_input/` 未动，`mf6_steady_state.py` 除三个路径常量外未改一行。

前置文档：`docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md`（审计与决策，commit `a2c6413a`）。
任务书：`docs/prompts/prompt_mf_steady_state_inputs_prod41yr.md`。

---

## 1. 结论速览

三个产品都已生成、传回、md5 两端一致，`mf6_steady_state.py` 三个路径已换，
subset smoke 通过（MODFLOW 正常收敛，水量平衡残差 −4.0e-07%）。**可以交付。**

三件必须先看的事：

1. **全球补给下降到原来的 0.65 倍**：面积加权全球均值
   **244.0 → 158.0 mm/yr**，中位差 −45.8 mm/yr，105.9 万个格点差超过 50 mm/yr。
   这**不是**错误。spin-up 阶段用完全独立的方法量过同一条自然线的 G 轨补给
   （`vic_infra/runs/2026-09.md`：「F baseflow 158.7 ≈ G recharge 161.0 mm/yr」），
   本次的 158.0 与它相差 1.8%。占位产品的 244 来自 2025 年那次测试跑，
   参数 bundle、routing 分解和模型版本都与本次生产不同。
   下降集中在湿润热带（西非、中非、亚马逊、东南亚、印度）与北方森林带，
   沙漠区基本为 0（本来就没有补给）——见 `*_recharge_diff.png`。
   **后果**：steady state 的 RCH 项会小 ~35%，水位会更深。subset smoke 里
   窗口内 `RCH_in` 降到 0.57 倍，中位水位埋深从 48.24 m 增至 50.48 m。

2. **bankfull 与旧产品在 domain 内几乎一致**，审计 §2.4 的三个数不能直接照搬
   （详见 §5.3 与 §8.4）。零 bankfull 格 198 → 217，`Qbank<Qmean` 0.0090% → 0.0100%，
   `Qbank/Qmean` 中位 25.83 → 28.05。headwater 偏大的已知问题依旧存在，
   已按 Qmean 分级给出诊断而不是一个中位数。

3. **F 臂（GWM=FALSE）不能提供 recharge**：它的输出里根本没有 `OUT_GWRECHARGE`，
   已直接核对文件确认。所以"用哪条臂"这个待确认问题，对 `RECHARGE_INPUT`
   而言不是换参数就能改的。详见 §7.1。

---

## 2. 数据来源

### 2.1 源数据

41 年 NAT-PCV 生产，**GWM=TRUE 臂**，模型 commit `wur-wsg/VIC e083c9f3`，
2026-09-05 在 Snellius 跑完并验收（`vic_infra/runs/2026-09.md` 行 `20260905-snel-prod41yr-done`）。

| 段 | 日文件 | 天数 | 月文件 | 月数 | 覆盖 |
| --- | --- | --- | --- | --- | --- |
| p1 | `prod_p1_daily.1979-01-01.nc` (22.4 GB) | 4383 | `prod_p1_monthly.1979-01.nc` (18.3 GB) | 144 | 1979-01-01 – 1990-12-31 |
| p2 | `prod_p2_daily.1991-01-01.nc` (22.4 GB) | 4383 | `prod_p2_monthly.1991-01.nc` (18.3 GB) | 144 | 1991-01-01 – 2002-12-31 |
| p3 | `prod_p3_daily.2003-01-01.nc` (14.9 GB) | 2922 | `prod_p3_monthly.2003-01.nc` (12.2 GB) | 96 | 2003-01-01 – 2010-12-31 |
| p4 | `prod_p4_daily.2011-01-01.nc` (16.8 GB) | 3287 | `prod_p4_monthly.2011-01.nc` (13.8 GB) | 108 | 2011-01-01 – 2019-12-31 |
| 合计 | | **14975** | | **492** | 1979-01-01 – 2019-12-31 |

均在 `/scratch-shared/sliu/prod/result_p{1..4}/`。

**跨段边界核对**（任务书 §4.4 要求）：把四个日文件按坐标拼接后，
时间轴共 14975 步，**逐日差全部等于 1 天，重复日 0 个**；
41 个日历年的天数全部是 365 或 366（1979–2019 含 10 个闰年，41×365+10 = 14975 ✓）。
1990/1991、2002/2003、2010/2011 三个跨段接缝无缺日、无重日。月文件 492 = 41×12，
每年 12 个月（脚本逐年打印并在任一年不足 12 时直接退出）。

### 2.2 到期时限与前置作业

- scratch 14 天清除。四段 mtime 为 09-02 13:49 / 09-03 18:13 / 09-04 11:15 / 09-05 06:36，
  最早的 p1 约在 **09-16 13:49** 到期，本次开工时余 9.7 天 > 4 天，因此**未做促升**，
  直接在 scratch 上读。
- `maskgwm` / `resyncgwm` 在对 `result_p{2,3,4}` 月文件**原地**改写。月均值作业挂在它们
  之后（`--dependency=afterok:26429623,afterany:26429624`）才提交。原因是并发读写同一
  HDF5 文件会撕裂，**不是**因为值会变：`mask_taint.py` 只把 6 个爆点格点月的
  `OUT_ENERGY_ERROR` / `OUT_WATER_ERROR` / `OUT_EVAP` 写成 `_FillValue`，
  其源码注释明写"其余变量（P/R/recharge/SWE/Q/土壤/温度）……不动"，
  `OUT_GWRECHARGE` 与 `OUT_DISCHARGE` 不在被改之列。
- 这两个作业原本在 `fat_genoa`（26429174/26429175）。2026-09-06 20:09–20:17 全站
  Genoa 侧失联，48/48 个 `fat_genoa` 与 735 个 `genoa` 节点转 `down*`，作业被并行的
  H 线 agent 取消后重投到 `fat_rome`（26429623/26429624）。本次两个新作业同样走
  `fat_rome`：预算 products 只有 `cbuild, fat_genoa, fat_rome, staging`，
  瘦节点 `rome`/`genoa` **不在预算内**（`vic_infra/sites/snellius.yaml`），
  任务书 §3 建议的 `rome` 用不了。

---

## 3. 方法

### 3.1 `OUT_GWRECHARGE` 与 `OUT_RECHARGE` 的区别（任务书 §6 要求）

月文件里两者同时存在，单位都是 `mm`、`cell_methods` 都是 `time: sum`，但它们是
**不同的通量，不能互换**。从 VIC 源码（`vic_coupled/VIC`，commit 与生产一致）：

```
vic_run/src/runoff.c:709-713
    dt_recharge   = Q12[lindex - 2];   // lindex = options.Nlayer
    dt_gwrecharge = Q12[lindex - 1];
drivers/shared_all/src/put_data.c:654-656
    out_data[OUT_RECHARGE][0]   += cell.recharge   * AreaFactor;   // Q12[1]
    out_data[OUT_GWRECHARGE][0] += cell.GWrecharge * AreaFactor;   // Q12[2]
```

- `OUT_RECHARGE` = `Q12[Nlayer-2]`：从中间土壤层排入**最底层土壤层**的水，
  `history_metadata.c:406` 的描述是 "recharge to the bottom layer Q12[1]"。
  这是**土壤柱内部**的层间通量。
- `OUT_GWRECHARGE` = `Q12[Nlayer-1]`：从最底层土壤层排出、**进入地下水含水层**的水，
  描述是 "recharge to the groundwater aquifer Q12[2]"。这是**离开土壤柱**的通量，
  也是 VIC 自己水量平衡闭合时用的那一项（`put_data.c:537-538`：
  `outflow = EVAP + RUNOFF + GWRECHARGE + BASEFLOW`）。

MODFLOW 的 RCH 包要的是进入含水层的通量，所以 `mf6_steady_state.py` 用
`OUT_GWRECHARGE` 是对的，本次沿用；新脚本的默认值也是它。若误用 `OUT_RECHARGE`，
补给会是土壤内部通量，与 BASEFLOW 项重复计算且量级不同。

### 3.2 RECHARGE_INPUT：mm/year

**先按日历年求和，再对 41 年取平均。** 月值的 `cell_methods` 是 `time: sum`，
即"每月累积 mm"；直接对 492 个月做 `mean` 会得到 mm/month，差约 12 倍（任务书 §6 的坑）。

这与占位产品的语义完全一致。占位产品 `mean30year_1979_2010_vicwur5min.nc` 的
`history` 属性显示它的链条是：`cdo -yearmean -selvar,OUT_DISCHARGE`（年平均 discharge）
→ `ncks -A temp_mean.nc temp_sum.nc`（并入年累积的 mm 变量）
→ `cdo timmean`（对年做平均），`frequency = year`。
即 recharge 走"年 sum → 年间 mean"，discharge 走"年 mean → 年间 mean"。
因为 41 年每年都是完整的 12 个月，"年均值再对年平均"与"直接对 492 个月平均"
在算术上恒等，所以本次 discharge 直接取 492 个月的时间平均。

脚本对 NaN 的处理是**严格**的：`groupby('time.year').sum('time', min_count=12)`
使任一月缺失的年份整年为 NaN（而不是短求和），随后 `mean('year', skipna=False)`
使任一年为 NaN 的格点整体为 NaN。这样 domain 内的 NaN 不可能被部分平均掩盖掉。

### 3.3 DISCHARGE_INPUT：m³/s

`OUT_DISCHARGE` 的 `cell_methods` 是 `time: mean`，是强度量，全期时间平均即可。
本次是 492 个月月均值的**不加权**平均——与占位产品同一口径。
它与"按天数加权"的日均值差 O(0.1%)，这个差值本身作为交叉校验列在 QA 里
（bankfull 产品自带的 `mean_discharge` 是逐日均值）。

### 3.4 BANKFULL_DISCHARGE_INPUT：m³/s

沿用 2026-08-22 决策 1，方法未改：**日 AMS + 经验 Weibull，RP = 1.5，
`--min-years 10`，日历年**。脚本 `bankfull_preprocessing.py` **一行未改**。

任务书 §6 提醒日文件 22 GB 不要整读。实测**这个坑不成立**：
xarray 2026.7 的 `open_mfdataset` 默认分块跟随磁盘上的 HDF5 chunk
`(time=1, lat=840, lon=2160)`，即每块 7.3 MB、全数组 59,900 块，本来就是流式读。
提交前用一次惰性 open 确认过 `q.chunks`，作业实测 MaxRSS 14.8 GB（申请 240 GB）。

---

## 4. 产品

两处各一份，md5 逐字节一致（Snellius 端生成 `MD5SUMS`，Anunna 端 `md5sum -c` 全 OK）：

- Snellius：`/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/`
- Anunna：`vic_parameter/outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/`

| 文件 | 大小 | md5 |
| --- | --- | --- |
| `mean41yr_1979_2019_natpcv_gwm_v1.nc` | 15,046,074 B | `b49476f910bba2bc972888761e74d2f9` |
| `mean41yr_1979_2019_natpcv_gwm_v1.nc.qa.json` | 1,772 B | `f3b201bfcf2463083fc3ad31cc1bdf9f` |
| `bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc` | 15,798,598 B | `71388e7019965d4b443a40514205468f` |
| `bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc.qa.json` | 606 B | `79ff981155b426292799c2de54afcfe3` |

均值产品带全局属性 `source_files` / `source_commit`（`wur-wsg/VIC e083c9f3`）/
`period`（1979-2019）/ `gwm_arm`（TRUE）/ `experiment` / `n_years` / `n_months`，
变量属性带 `units`、`cell_methods`（recharge 为
`time: sum within years time: mean over years`）与 `aggregation` 一句话说明。
bankfull 产品由现成脚本生成，provenance 在变量属性
（`source_files_glob`、`source_years`、`min_valid_years`）与自带的 `.qa.json` 里。

两个产品的 `lat`/`lon` 与 domain **逐位相等**（`np.array_equal` 为真，不是"在容差内"），
`lat` 升序。

作业：

| 作业 | 分区 | 资源 | 墙钟 | SBU | 结果 |
| --- | --- | --- | --- | --- | --- |
| `mfbank41` 26429633 | fat_rome | 1×32 核 | 12 min 09 s | 9.7 | exit 0，MaxRSS 14.8 GB |
| `mfmean41` 26429634 | fat_rome | 1×24 核 | 4 min 33 s | 2.7 | exit 0 |

合计约 **12.4 SBU**（提交时估的是 70–120，实际远低——两个作业都是 I/O 主导且
数据压缩比高）。部署 commit `c6b110e3`，Snellius 检出 clean（0 dirty 文件），
fingerprint 在 `code/vic-parameterization-c6b110e3.fingerprint.txt`。

---

## 5. QA 结果

完整报告：`outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/qa/prod41_gwm_v1_qa.{json,md}`，
四张图在同目录。生成脚本 `scripts/modflow_steadystate/qa_mf_ss_inputs.py`（作业 42638906）。

### 5.1 域内完整性

| 场 | domain 内 NaN | 负值 | 零值 | domain 外 NaN | 等于非 active 格数？ | p5 | p50 | p95 | max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 新 recharge | 0 | 0 | 0 | 5,069,049 | **是** | 0.013 | 51.27 | 654.0 | 4,543.7 |
| 新 discharge | 0 | 0 | 0 | 5,069,049 | **是** | 0.017 | 0.472 | 51.96 | 80,027.6 |
| 新 bankfull | 0 | 0 | 217 | 5,069,049 | **是** | 1.113 | 13.23 | 732.9 | 165,443 |
| 旧 recharge | 0 | 3,187 | 9,114 | 4,968,743 | 否 | 0.103 | 131.4 | 828.7 | 6,016.3 |
| 旧 discharge | 0 | 0 | 0 | 4,968,743 | 否 | 0.005 | 0.310 | 28.78 | 78,222.4 |
| 旧 bankfull | 0 | 0 | 198 | 4,968,743 | 否 | 0.342 | 8.195 | 442.2 | 146,000 |

**三个新产品 domain 内 NaN 全为 0**，不需要解释 NaN 来源；domain 外 NaN 数
**恰好等于**非 active 格数 5,069,049（= 1680×4320 − 2,188,551），即产品的有效范围
与 domain 逐格一致。三个旧产品都做不到这一点：它们在 domain 之外还有 100,306 个
有效格（旧的日测试跑掩膜含格陵兰），这正是 §8.4 那个数字差的来源。

新 recharge 的负值和零值都归 0 了（旧产品有 3,187 个负值、9,114 个零值）。
最小值 3.5e-08 mm/yr，是正的。

### 5.2 recharge

| 量 | 新 | 旧 |
| --- | --- | --- |
| 面积加权全球均值（domain 内） | **158.0** mm/yr | 244.0 mm/yr |
| 不加权均值（domain 内） | 154.9 mm/yr | 231.4 mm/yr |
| 不加权均值（全部有效格） | 154.9 mm/yr | 226.7 mm/yr ← 审计 §2.2 的 "227" 是这一个 |
| 新/旧（面积加权） | **0.648** | |
| 差值 p5 / p50 / p95 | −239.5 / −45.8 / +1.8 mm/yr | |
| \|差值\| > 50 mm/yr 的格点 | 1,059,354 | |

独立验证：spin-up 阶段对同一条自然线 G 轨（GWM=TRUE）量得 recharge **161.0 mm/yr**
（`vic_infra/runs/2026-09.md` 2026-09-01 段，与 F 轨 baseflow 158.7 对照）。
本次 41 年生产的 158.0 与之相差 1.8%，是两条完全独立路径得到的同一个数。

图 `prod41_gwm_v1_recharge_diff.png`：几乎处处为负，强度集中在湿润热带
（西非/中非、亚马逊、东南亚、印度）、美国东部与北方森林带；干旱区接近 0。

湖泊格点（自然线 bundle 无水体类，湖泊按 class 14 裸地参数化）：

| 窗口 | active 格 | 新 p50 | 新 p95 | 新 max | 旧 p50 | 新 >400 mm/yr | 旧 >400 mm/yr |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 五大湖 | 20,808 | 220.2 | 639.5 | 1,066.8 | 361.0 | 2,838 | 7,481 |
| 里海 | 8,137 | 0.3 | 77.9 | 501.9 | 0.1 | 12 | 100 |
| 维多利亚湖 | 1,764 | 4.9 | 648.7 | 1,247.3 | 124.1 | 270 | 365 |
| 贝加尔湖 | 5,040 | 10.2 | 192.8 | 433.7 | 25.2 | 14 | 79 |

新产品在这些窗口里比旧产品低了不少，但仍有 2,838 个五大湖窗口格点补给 > 400 mm/yr。
本次**原样保留**，处理与否见 §7.2。

### 5.3 discharge：主要大河

"出口"取每条河下游宽窗口内平均流量最大的格点，两个产品各自独立寻找。
**不是**站点对比：本 routing 网络把若干流域路由到了离真实河口很远的地方
（用旧产品实测：真实刚果河口 6.0°S/12.3°E 只有 750 m³/s，主干在 1.1°S/8.9°E
入海；多瑙河铁门只有 182 m³/s），所以窗口取得很宽，并把找到的格点坐标一起列出。

| 河 | 新 (m³/s) | 旧 (m³/s) | 新/旧 | 新的格点 lat, lon |
| --- | --- | --- | --- | --- |
| Amazon | 80,027.6 | 78,222.4 | 1.023 | −0.708, −51.042 |
| Congo | 28,699.2 | 42,138.2 | 0.681 | −6.042, 12.458 |
| Mississippi | 15,172.0 | 13,989.7 | 1.085 | 29.375, −89.375 |
| Yangtze | 13,304.4 | 12,745.6 | 1.044 | 31.958, 120.208 |
| Ganges | 15,223.7 | 14,413.6 | 1.056 | 23.208, 90.625 |
| Nile | 8,408.0 | 12,006.1 | 0.700 | 28.375, 30.792 |
| Yenisei | 6,454.5 | 5,447.2 | 1.185 | 69.625, 84.542 |
| Lena | 5,180.2 | 4,891.4 | 1.059 | 72.042, 128.542 |
| Ob | 5,421.7 | 5,875.8 | 0.923 | 66.792, 69.958 |
| Mekong | 8,045.0 | 6,991.6 | 1.151 | 9.625, 106.292 |
| Niger | 6,344.6 | 11,350.0 | 0.559 | 4.375, 6.042 |
| Parana | 14,310.5 | 21,286.6 | 0.672 | −33.875, −58.708 |
| Mackenzie | 4,260.8 | 3,677.8 | 1.159 | 69.208, −135.125 |
| Amur | 5,031.6 | 5,294.5 | 0.950 | 53.125, 140.708 |
| Volga | 4,240.6 | 4,010.5 | 1.057 | 45.792, 47.625 |
| Danube | 3,956.0 | 920.4 | **4.298** | 45.458, 29.292 |

十六条里十条在 0.92–1.19 之间。**刚果 0.68 与 Danube 4.30 值得注意**：新产品的
刚果主干最大值落在 −6.042/12.458（真实河口附近）而旧产品落在 1.1°S/8.9°E（加蓬海岸），
多瑙河从 920 涨到 3,956——两者都指向 routing 分解 v1.1.0 相对旧测试跑的改动，
方向上是变好了。所有河的最大值格点都移了位（表中 "same cell" 全为 NO），
但沿主干几十公里内流量几乎不变，位移一两格是正常的。

### 5.4 bankfull

| 产品 | 比值 p5 | p50 | p95 | % Qbank<Qmean | 零 bankfull 格 | max Qbank |
| --- | --- | --- | --- | --- | --- | --- |
| **新**（domain 内） | 9.49 | **28.05** | 76.85 | 0.0100% | **217** | 165,443 |
| 旧占位（domain 内） | 9.17 | 26.18 | 66.66 | 0.0090% | 198 | 146,000 |
| 审计 §2.4 引的产品，**全部有效格** | 9.24 | 26.21 | 65.48 | 0.1592% | **37,819** | 146,000 |
| 同一产品，**只算 domain 内** | 9.16 | 25.83 | 63.75 | 0.0090% | **198** | 146,000 |
| 审计文档 §2.4 写的数 | 9.2 | 26.6 | 68.5 | 0.10% | 37,819 | — |

**新产品与旧产品在 domain 内基本一致**：中位比值 25.83 → 28.05，零格 198 → 217，
`Qbank<Qmean` 198 → 218 格。审计里那个 37,819 的 99.5%（37,621 个）在 domain 之外，
不能拿来和新产品的 217 相比（§8.4）。

分级诊断（新产品，按 Qmean 分类）——审计 §2.4 要的就是这个而不是一个中位数：

| Qmean 类 (m³/s) | 格点数 | 比值 p5 | p50 | p95 | Qbank<Qmean |
| --- | --- | --- | --- | --- | --- |
| ≤ 0.001 | 10,768 | — | — | — | 193 |
| 0.001–0.01 | 59,427 | — | — | — | 25 |
| 0.01–0.1 | 408,390 | 24.93 | **54.44** | 112.24 | 0 |
| 0.1–1 | 902,319 | 14.89 | 31.00 | 66.39 | 0 |
| 1–10 | 545,341 | 9.71 | 20.38 | 47.09 | 0 |
| 10–100 | 187,632 | 7.39 | 14.85 | 32.73 | 0 |
| 100–1000 | 59,287 | 4.58 | 8.68 | 19.49 | 0 |
| > 1000 | 15,387 | 2.36 | **4.72** | 8.53 | 0 |

比值随流量单调下降，从小流量的 54 降到大河的 4.7。**headwater 偏大是真的，
而且和旧产品同形**（旧产品同分级下是 48.06 / 4.58）。因为
`riv_width = 4.8·√Qbank`，这个偏大直接抬高小格点的 RIV conductance——
这是审计已经记录的已知问题，本次没有改变它的性质，也没有"盲目接受"：
数值已按级别列出，供后续决定是否引入宽度上限。
全部 218 个 `Qbank<Qmean` 的格点都在 Qmean ≤ 0.01 m³/s 的两类里，即近乎无流的格点。

### 5.5 交叉校验：日均 vs 月均 discharge

bankfull 产品自带的 `mean_discharge` 是 14,975 天的日均值，
`DISCHARGE_INPUT` 是 492 个月月均值的不加权平均——两个不同文件、不同聚合口径。

| 量 | 值 |
| --- | --- |
| 参与比较的格点（Qmean > 0.01 m³/s） | 2,118,356 |
| 相对差 p5 / p50 / p95 | −0.0082 / **+0.00096** / +0.0100 |
| 最大 \|相对差\| | 0.0467 |

中位相对差 0.1%，95% 的格点在 ±1% 以内。两条路径互相印证，
说明月均值口径没有出现"按月数加权"之类的系统错误。

---

## 6. subset smoke（接口验证）

窗口 45–52°N、5°W–10°E（塞纳/默兹/莱茵/上罗讷），12,231 个 active 陆地格点。
**跑了两次**：换路径**之前**用占位输入跑一次（tag `phsmoke`，作业 42638434），
换路径**之后**用新产品跑一次（tag `p41smoke`，作业 42638905）。
只有这样，两次的差才能归因于输入本身——拿 subset 去比全球 gv2 是比不出来的，
因为 subset 的窗口边界是 no-flow。

两次都 `Normal termination of simulation`，MODFLOW 运行 0.4 s。

### 6.1 三个输入确实被读到了

`p41smoke` 的 `mf_ss_p41smoke_report.json` 的 `inputs` 段记的是三个新文件路径，
`phsmoke` 记的是三个占位路径。网格、单位、`squeeze` 后的形状全部对上
（脚本自己的 `aligned()` 会在纬度不匹配时直接退出，没有退出即为通过）。

### 6.2 前后对比

| 项 | before（占位） | after（新产品） | after/before |
| --- | --- | --- | --- |
| `RCH_in` (m³/day) | 6.4305e+08 | 3.6688e+08 | **0.5705** |
| `RIV_leakage_in` | 4.3265e+06 | 8.2271e+06 | 1.9016 |
| `RIV_baseflow_out` | −1.8713e+08 | −1.7581e+08 | 0.9395 |
| `DRN_out` | −4.5139e+08 | −1.9375e+08 | **0.4292** |
| `CHD_in` | 6.8937e+05 | 1.5753e+05 | 0.2285 |
| `CHD_out` | −9.5435e+06 | −5.6976e+06 | 0.5970 |
| 水量平衡残差 | −4.22e−08 % | −4.01e−07 % | 都可忽略 |
| `riv.n_true_river_cells` | 2,333 | **3,537** | 1.52 |
| `riv.n_drain_style_cells` | 9,898 | 8,694 | 0.88 |
| `riv.n_slope_floored_large_rivers` | 77 | 31 | 0.40 |
| `rch.n_negative_recharge_cells` | 0 | 0 | — |
| 水位埋深中位 (m) | 48.24 | **50.48** | +2.24 m |
| 水位埋深均值 (m) | 107.88 | 112.00 | +4.12 m |
| 水位埋深 p5 / p95 (m) | 6.27 / 569.25 | 6.99 / 579.88 | |

物理上自洽：补给少了 43%（这个窗口），多出来的缺口几乎全部由 `DRN_out`
（漫滩/浅层排水）承担（降到 0.43 倍），而河道 baseflow 只降 6%，河→含水层的
渗漏反而翻倍——水位降低使河流从补给方变成更强的补给源。水位整体加深 2–4 m。

`n_true_river_cells` 增加 52% 是新 bankfull 的直接后果：判据是
`riv_width = 4.8·√Qbank ≥ 30 m`，新产品的 Qbank 中位数 13.23 对旧的 8.20，
所以更多格点越过阈值、从 drain-style 转成真河道。

### 6.3 与 gv2 的粗对比

把全球 `gv2` 的结果切到同一窗口，与 `phsmoke`（同为占位输入）比：

| run | 有效格 | min | p5 | p50 | p95 | max | mean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `phsmoke`（subset，占位） | 12,231 | −0.99 | 6.27 | 48.24 | 569.25 | 1774.90 | 107.88 |
| `gv2`（全球切窗口，占位） | 12,231 | −0.99 | 6.27 | **48.28** | 569.14 | 1774.90 | 107.95 |
| `p41smoke`（subset，新产品） | 12,231 | −1.40 | 6.99 | 50.48 | 579.88 | 1784.57 | 112.00 |

**subset 与全球在这个窗口上几乎不可区分**（中位埋深差 0.04 m，极值逐位相同，
有效格数相同）。这说明该窗口的 no-flow 边界影响可以忽略，因此上一节里
before/after 的差确实是输入造成的，不是切窗口造成的。

对比脚本：`scripts/modflow_steadystate/compare_ss_subset.py`，
产物 `/lustre/scratch/WUR/ESG/liu297/mf_ss_smoke/compare_prod41.{json,md}`。
**没有跑全球 steady state，`10mf_ss_rebuild/` 的 gv2 产品只读未改。**

---

## 6b. 全球 steady state（2026-09-07 追加，负责人当面指示）

任务书 §8 原本排除全球运行；负责人 2026-09-07 直接要求用新的 recharge 与 bankfull
跑一次，故补做。tag `gv2p41`，**配置与 `gv2` 逐项相同**（`--surfaces v2 --top-source dem
--icelltype 0 --dvclose 0.1 --rclose 100`），唯一差别是三个水文输入。
作业 42641675，main 1×4 核，**8 min 21 s**（MODFLOW 求解 2 min 51 s），
`Normal termination`，水量残差 −4.79e−06%。产物 `mf_ss_gv2p41_*.nc` 与 `workspace_gv2p41/`
落在 `10mf_ss_rebuild/`，**未覆盖 gv2 的任何文件**（slurm 里加了同名产物即拒绝运行的前置检查）。

预验证：跑之前按 `build_rch` 的公式在产品上复算 RCH 总量，在占位输入上得到
91,042,037,484.8 m³/day——与 gv2 报告的 91,042,037,485.0 **逐位相同**；真河道格
433,886 也逐位相同。用同一段代码在新产品上算出 58,976,759,547.45，
而 `gv2p41` 报告里的 `RCH_in` 是 58,976,759,547.41。公式复现无误。

### 6b.1 包一级的变化

| 量 | gv2 | gv2p41 | 新/旧 |
| --- | --- | --- | --- |
| `RCH_in` | 9.1042e10 m³/day | 5.8977e10 | 0.648 |
| RCH 条目 | 2,176,250 | 2,188,551（全部 active 格） | — |
| 负补给格 | 3,187 | **0** | — |
| 真河道格 | 433,886 | **630,928** | 1.454 |
| drain-style 格 | 1,754,665 | 1,557,623 | 0.888 |
| `RIV_baseflow_out` | −4.1048e10 | −3.7805e10 | 0.921 |
| `DRN_out` | −5.1369e10 | −2.3984e10 | **0.467** |
| `RIV_leakage_in` | 2.6523e9 | 3.9289e9 | 1.481 |
| `CHD_in` / `CHD_out` | 5.878e8 / −1.8647e9 | 4.180e8 / −1.5349e9 | 0.711 / 0.823 |

### 6b.2 水头：全域统计

| 量 | gv2 | gv2p41 |
| --- | --- | --- |
| 顶层水头 p50 / 均值 | 260.48 / 466.45 m | 259.68 / 465.17 m |
| 水位埋深 p50 / 均值 | 45.17 / 132.02 m | 48.55 / 133.30 m |
| 面积加权埋深均值 | 136.02 m | 136.95 m |
| 埋深 min / max | −116.74 / 4325.19 m | **−404.67** / 3911.07 m |
| **承压格（head > 地表）** | 35,447 | **24,451（−31%）** |
| 埋深 < 1 m | 50,585 | 37,305（−26%） |
| 埋深 > 100 m | 709,194 | 724,420 |
| 埋深 < −100 m | 2 | **12** |

差值（gv2p41 − gv2）：均值 +1.28 m、**中位仅 +0.33 m**、p5 −35.51、p95 +50.14，
极值 −1854.6 / +1132.6 m。155.7 万格变深、53.9 万格变浅；**58.5% 的格点变动超过 1 m，
95,312 格超过 100 m**。

### 6b.3 为什么均值只动 1.28 m，而尾部这么大——`aqdepth` 的数据缺口

追查 9.5 万个大变动格点得到的结论**与新输入无关**：

- **全域 39.5%（864,443 格）的 `aqdepth` 是 NaN**，`build_dis` 把它们回退成
  `AQDEPTH_DEFAULT = 200 m` 的均一厚度（`mf6_steady_state.py:304`）。
- `|dWTD| > 100 m` 的 95,312 格里，**76.8%（73,241 格）落在这个缺口内**。
- 这些格点中位海拔 **1,358 m**（全域 338 m），67.1% 在 1000 m 以上（全域 17.7%），
  新旧补给中位都只有 **0.5 mm/yr**，原本的埋深中位就已经是 390 m。
- `--icelltype 0`（承压）下水头可以无限落到含水层底以下而不脱水，所以 200 m 厚的
  含水层可以报出 2,400 m 的"埋深"——那不是水位，是承压式的数值产物。
  审计 §5b 从承压一侧描述过同一批退化格点。
- 用于定位的验收图：`aquifer_gap_where.png`（缺口分布 + 有值处的厚度）、
  `aquifer_gap_wtd.png`（两组各自的水位、以及 WTD/厚度 比值）、
  `aquifer_gap_distributions.png`（累积分布、地形、分区）。
  脚本 `scripts/modflow_steadystate/qa_aquifer_thickness_gap.py`。
- 缺口的空间形态**不是随机缺测**：它逐条描出世界的造山带与地盾——科迪勒拉、安第斯、
  加拿大地盾与北极群岛、斯堪的纳维亚、阿尔卑斯—喀尔巴阡—高加索—扎格罗斯—喜马拉雅—青藏、
  中西伯利亚高原、东非高地、南非高原、中南半岛山系、澳洲东部、新西兰。
  回退格中位海拔 **728 m**，有值格 **195 m**。这与"沉积含水层厚度产品在结晶基底上无定义"
  的形态一致（审计 §2.9 记该图来自 PCR-GLOBWB 的 `damc_ave`，且 §2.7 提到原图用
  −999.9 编码无值）。**若属实，200 m 的回退方向是反的**：这些地方的真实含水层
  多半是几十米的风化/裂隙带，比 200 m 薄得多，而不是厚。这需要查证源数据集，
  本次没有查证，只报形态。**已开任务交给下一个 agent**：
  `docs/prompts/prompt_aquifer_thickness_damc_provenance.md`。
- **旁证：这个缺口不是 `07mf_input` 各层共有的掩膜。** 同一批 PCR 产品里
  `ksat_log` 只缺 2.9%（7 个唯一值，岩性查表）、`KQ3` 缺 3.0%、`sy` 缺 3.7%，
  且与 `aqdepth` 的缺口只重叠 7,358 格——山区的**岩性数据是有的，唯独厚度没有**。
  （`ksat_l1_log`/`ksat_l2_log` 各只有 1 个唯一值、88.1% 是 NaN，但那是设计如此：
  它们只在有弱透水层处覆盖 bulk 值，`build_npf` 对 NaN 回落到 `ksat_log`。）
- `aqdepth` 有值处有 795,693 个唯一值、range 16.55–4,665 m，是**连续制图产品**，
  不是岩性查表；数据里没有任何一格恰等于 200.0。
- 有值处的厚度 p5/p50/p95 = 125 / 308 / 728 m，200 m 默认值落在其第 21 百分位。
- **429,796 格（占域 19.6%）的水头落在含水层底之下**（WTD > 模型给的厚度）：
  其中 392,695 格是回退格（占该组 45.4%），37,101 格是厚度有真值的（占该组 2.8%）。
  承压式下这在算术上合法、在水文上无意义。
- 变动最大的前 10 格全在同一块：**南纬 28.5°、西经 69.2°的安第斯**（海拔 3,600–4,250 m），
  补给从 0.1 变成约 5 mm/yr（绝对量微不足道），水头就动了 1,850 m。

**只看 `aqdepth` 有定义的 1,324,108 格（占域 60.5%）**：

| 量 | gv2 | gv2p41 | 差 |
| --- | --- | --- | --- |
| 埋深 p50 | 22.23 m | 24.22 m | +1.99 |
| 埋深均值 | 41.70 m | 41.35 m | **−0.35** |
| 面积加权均值 | 43.73 m | 42.97 m | −0.76 |
| 承压格 | 33,714 | 23,337 | −31% |

即**真正有约束的那部分域几乎没动**（均值反而浅了 0.35 m），全域那个 132 m 的均值
是被无约束的高山格主导的。要引数字，引这一组。

### 6b.4 空间分布

`gv2_vs_gv2p41_wtd_diff.png`：绝大部分陆地接近白色。变深（红）沿山链分布——
落基山、安第斯、阿特拉斯、东非裂谷、扎格罗斯—喜马拉雅、澳洲大分水岭。
变浅（深蓝）集中成块，在撒哈拉、阿拉伯半岛、塔里木/藏北、阿塔卡马——
极干旱区，补给从近 0 变成个位数 mm/yr，把深水头抬了上来。

按纬度带：北亚热带反而平均变浅 3.72 m，其余各带变深 0.87–6.14 m。

**这几块蓝斑不能一概归给 §6b.3 的含水层缺口**，按区逐一核对（`|dWTD|>100 m` 的格点里
落在回退格的比例）：

| 区域 | active 格 | 回退占比 | 平均 dWTD | 中位 dWTD | recharge 旧→新 | 大变动格 | 其中回退 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 撒哈拉 | 110,697 | **6.9%** | −44.31 m | −12.06 | 0.1 → 0.3 | 15,074 | **24.6%** |
| 阿拉伯半岛 | 55,234 | 64.4% | −58.63 m | −12.93 | 0.1 → 0.5 | 10,964 | 81.8% |
| 塔里木/藏北 | 90,720 | 75.7% | −29.79 m | +0.04 | 2.5 → 2.3 | 14,878 | 92.4% |
| 阿塔卡马/安第斯 | 34,905 | 49.3% | −14.59 m | +0.41 | 38.3 → 4.6 | 4,969 | 89.2% |
| 西北欧 | 39,508 | 43.6% | **+3.66 m** | +0.32 | 287 → 143 | 100 | 100% |
| 亚马逊 | 71,515 | 12.1% | **+5.37 m** | +0.70 | 674 → 517 | 578 | 97.9% |

- **撒哈拉是例外**：只有 6.9% 是回退格，大变动格里也只有 24.6% 是。那里的含水层厚度
  是有数据的（努比亚砂岩等真实厚层沉积盆地），水位本来就极深，补给从 0.1 涨到
  0.3 mm/yr（绝对量微不足道、相对量 3 倍）就把水头抬了几十米。
  这是**真实的、在有数据的含水层上的敏感性**，不是数据缺口的产物。
- 阿拉伯半岛、塔里木/藏北、阿塔卡马的大变动则**确实**由回退格主导（82–92%）。
- 湿润且约束良好的地区（西北欧、亚马逊）响应完全符合直觉：补给降，水位深几米。

对比脚本 `scripts/modflow_steadystate/compare_ss_heads.py`，
产物 `outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/qa/gv2_vs_gv2p41.{json,md}` + 4 张图。

---

## 7. 待负责人确认

### 7.1 GWM 臂的选择——但 recharge 这一项其实没得选

本次三个产品全部来自 **GWM=TRUE** 臂（`result_p{1..4}`）。GWM=FALSE 的 F 线在本次
开工时仍在跑（f2 段因 09-06 晚 Genoa 全线停机被 requeue，预计 f4 在 09-09 前后），
任务书明确指示不等它。这是一个**科学选择，不是技术选择**：steady-state 的补给与河道
几何应当来自开启地下水模块的自然线，还是关闭它的那条。

但这里有一个硬约束，任务书没有提到，需要在做决定前知道：

> **F 线的输出里根本没有 `OUT_GWRECHARGE`。**

已直接核对 `/scratch-shared/sliu/prodf/result_f1/prod_f1_monthly.1979-01.nc`：
16 个 `OUT_` 变量，有 `OUT_RECHARGE`、有 `OUT_BASEFLOW`，**没有 `OUT_GWRECHARGE`**
（`vic_infra/runs/2026-09.md` 行 `20260904-snel-prodf-f1f4` 的 inputs 列写着
"删 OUT_GWRECHARGE"，属实）。这在物理上是自洽的：GWM=FALSE 时没有含水层，
底层土壤水按 NIJSSEN2001 走 baseflow 出流，`GWrecharge` 无处可去。

所以：

- `DISCHARGE_INPUT` 与 `BANKFULL_DISCHARGE_INPUT` 换成 F 臂只是换 `--monthly-glob` /
  `--discharge-glob`，本次的脚本不用改。
- `RECHARGE_INPUT` **换不了**。要用 F 臂的补给，只有三条路：
  (a) 把 F 线带 `OUT_GWRECHARGE` 重跑（按 F 线实测 ~12.5k SBU 量级）；
  (b) 改用 `OUT_BASEFLOW` 当作进入含水层的通量——但那与 steady state 里
      RIV/DRN 的 baseflow 汇项在概念上重复，会双重计数，不能直接替换；
  (c) 从已写出的水量平衡项反算，即 H 线验收文档 §10a 对同一个缺口提的做法。
  三条都不是"换个参数重跑"，需要负责人先决定值不值得。

产品文件名与全局属性里都带 `gwm_arm = TRUE`，来源可追。

### 7.2 五大湖等湖泊格点的 recharge（并行 agent 在 09-06 提出）

自然线的 bundle 没有水体类，湖泊被当作 class 14 裸地：五大湖框内 3,188 个纯裸地格点
给出 E 323 / R 139 / **recharge 520 mm/yr**（`vic_infra/runs/2026-09.md` 行
`20260906-snel-prod-flux-forensics`，原文即写"`OUT_GWRECHARGE` 喂 MODFLOW 时要处理"）。
这些格点在 domain 里是 active 的，本次产品**原样保留**了它们的值——本任务的范围是
制备输入，不是修改输入的科学内容。QA 里给出五大湖窗口的分布以便定量，
是否置零/置 NaN/按水体掩膜处理，请负责人在跑全球 steady state 之前决定。

---

## 8. 偏离任务书之处，与踩到的坑

1. **`--tag prod41_smoke` 用不了。** MODFLOW 6 的 model name 上限 16 字符，脚本用
   `name = f'mf6_ss_{args.tag}'`（`mf6_steady_state.py:478`），所以 tag 最多 9 字符。
   第一次 smoke（作业 42638433）把全部 package 写完之后才在 mf6 里报
   `INVALID MODEL NAME: MF6_SS_PLACEHOLDER_SMOKE / NAME LENGTH OF 24 EXCEEDS MAXIMUM
   LENGTH OF 16` 退出。改用 `phsmoke`（占位基线）与 `p41smoke`（新产品）。
   这是**唯一**对任务书字面指令的偏离。

2. **分区不能用 `rome`。** 任务书 §3 列了 `rome` 128 核，但预算
   `EINF-16647/L1` 的 products 只有 `cbuild, fat_genoa, fat_rome, staging`
   （`accinfo` 与 `vic_infra/sites/snellius.yaml` 一致），瘦节点不在内。
   叠加 09-06 20:09 起 `fat_genoa` 48/48 全部 `down*`，两个作业都投 `fat_rome`。
   计费按已分配核 1.5 SBU/核时、24 核下限（**不是**任务书写的"整节点 128 SBU/h"）。

3. **§6 的"日文件不要整读"不成立。** xarray 2026.7 的 `open_mfdataset` 默认分块
   跟随磁盘 HDF5 chunk `(1, 840, 2160)`，7.3 MB/块，不是"整文件一块"。
   `bankfull_preprocessing.py` 因此一行未改，实测 MaxRSS 14.8 GB。
   （提交前先用一次惰性 open 打印 `q.chunks` 确认，没有靠猜。）

4. **审计 §2.4 的"零流量格 37,819"不能直接和新产品比。** 那个数是在
   `bankfull_discharge_daily_v2.nc` 的**全部有效格**上量的，而该产品的陆地掩膜比
   active domain 多 100,306 格（旧的日测试跑 `nat_g_r_daily` 覆盖含格陵兰的更大掩膜）。
   37,819 个零格里 **37,621 个在 domain 之外**，domain 内只有 **198** 个。
   同理 `Qbank<Qmean` 的 0.159%（全格）在 domain 内只有 0.0090%。
   QA 脚本因此把这个产品**按两种口径各报一次**，避免把覆盖差异读成水文差异。

5. **审计 §2.2 的"227 mm/yr"是不加权全格均值。** 占位产品在 domain 内的
   面积加权均值是 243.97 mm/yr，不加权是 231.44，全部有效格不加权才是 226.66。
   拿新产品的面积加权均值去和 227 比会凭空造出 7% 的差。QA 三个口径都报。

6. **`/tmp` 在 Anunna 计算节点上也是节点本地的。** QA 试跑第一次把输出写到
   `/tmp/...` 下，作业在 node243 上成功但登录节点看不到文件。产物一律走 Lustre。

7. **依赖链里的 `resyncgwm`（26429624）失败了，但不影响本次产品。**
   它是并行 agent 的归档同步作业，23:21 起跑 34 s 后以 `RESYNC_GWM_MD5_MISMATCH`
   退出（`~/slurm-26429624.out`，`entries 100`）。本次月均值作业用的是
   `afterok:26429623,afterany:26429624`——mask 必须成功，resync 只要求"结束"——
   所以它照常运行。这是对的：`resync_gwm.slurm` 只把 scratch 上的诊断/图/脚本
   拷进 archive 并重算 archive 的 `MD5SUMS`，**不碰**我要读的月结果文件。
   顺带查了一下：那 100 条里的 95 条小文件条目现在 `md5sum -c` 全部 OK，
   失败只可能落在 5 个顶层 3.2 GB 末态 `.nc` 上；那 16 GB 的校验属于该 agent 的链，
   本次没有代跑（也不该在登录节点跑）。**请对应的 agent 跟进。**

8. **仓库并发。** 本次工作树上还有其他 agent 在并行提交。第一次 `git commit` 时
   我暂存的四个文件被另一个 agent 的提交（`b28f1b6f`）卷走，随后它 amend 成
   `59aa935c` 又把它们移除。已把它们重新落到我自己的提交里，对方的提交未动。
   本仓库的规矩是各自 `git add` 自己的路径，不要 `git add -A`。

---

## 9. 复现

Snellius（ADR-0003 按 SHA 部署，**不要** rsync 脚本）：

```bash
D=/projects/0/prjs2087/vic/code/vic-parameterization-<sha8>
git clone git@github-vic-parameterization:StellaLiu-gogogo/vic-parameterization.git "$D"
git -C "$D" checkout <sha>
cd "$D"
sbatch slurm/snellius/mf_bankfull_prod41yr.slurm
sbatch --dependency=afterok:<maskjob>,afterany:<resyncjob>        slurm/snellius/mf_monthly_means_prod41yr.slurm
```

Anunna：

```bash
cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
sbatch --export=ALL,SMOKE_TAG=phsmoke  slurm/mf_ss_subset_smoke_prod41yr.slurm   # 换路径前
sbatch --export=ALL,SMOKE_TAG=p41smoke slurm/mf_ss_subset_smoke_prod41yr.slurm   # 换路径后
sbatch slurm/mf_ss_inputs_qa_prod41yr.slurm
```

换到 F 臂（GWM=FALSE）只需换参数，不需要改代码：

```bash
python scripts/modflow_steadystate/monthly_mean_recharge_discharge.py     --monthly-glob '/scratch-shared/sliu/prodf/result_f*/prod_f*_monthly.*.nc'     --year-start 1979 --year-end 2019 --gwm-arm FALSE     --domain .../vic_global_5min_domain_nogl.nc     --output .../mean41yr_1979_2019_natpcv_nogwm_v1.nc
```
