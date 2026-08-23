# Natural monthly vegetation-history forcing 1979–2019：转换记录

把已验收的 monthly LAI / fcanopy / albedo 产品转成 VIC image driver 可直接读取的
**逐年、逐月** forcing（`monthly_veghist_forcing` 接口），并按锁定规则回填 1979–2002。
本文件与 `Natural_*` 系列同风格，明确区分**已确定 / 已排除 / 无法判定**。

任务书：`vic_coupled/prompts/prompt_monthly_veghist_conversion.md`
接口契约与源码审计：`Natural_monthly_veghist_forcing源码审计与设计.md`
回填契约：`Natural_dynamic_vegetation_Cv_Nveg与1979_2002回填契约.md` §4

---

## 1. 交付物

- 路径：`vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1/`
- 命名：`natural_veghist_monthly_barren_fallback_v1_<YYYY>.nc`，1979–2019 每年一个（41 个）。
  - VIC 用 prefix：`natural_veghist_monthly_barren_fallback_v1_`（文件名格式 `%s%4d.nc`）。
- 附带：`climatology_2003_2022_barren_fallback_v1.nc`（12 月气候态 = nanmean(dynamic_monthly)
  + 裸地兜底，1979–2002 回填年逐字复用；也是可独立引用的中间产物）。
- 脚本目录：`vic_parameter/scripts/veghist_monthly/`
  - `generate_monthly_veghist.py` — 生成 41 个年度文件 + 气候态中间文件
  - `verify_monthly_veghist.py` — §4 契约 + active-tile 有限性校验（输出 `verify_all.json`）
  - `prove_backfill_rule.py` — §5 回填合规全球逐格证明（nanmean vs static_climatology）
  - `check_nanmean_coverage.py` — nanmean 回填在 static-active 上的覆盖可行性检查
  - `build_real_equiv_case.py` / `build_coverage_params.py` / `build_nofallback_variant.py`
    — 构造真实 VIC daily-vs-monthly 等价 case（§6）
  - `compare_daily_subset.py` — 与既有 daily 候选的子区域逐点对照
  - `stage_to_snellius.sh` — manifest / push / verify 传输（§7）
  - `run_all_years.sh`、`find_window.py` — 批量生成驱动、等价 case 选窗

每个文件：`time=12, veg_class=14, lat=1680, lon=4320`；变量 `lai/fcanopy/albedo`
维序 `(time, veg_class, lat, lon)`，float32，`_FillValue=NaN`；三变量同文件。

---

## 2. 已确定

### 2.1 源产品与 commit
`vic_parameter/outputs/vegetation/final_vic14/`（`product_status = final_vic14_frozen /
final approved`，只读）：
- 2003–2019 逐年：`{lai,fcanopy,albedo}_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`
  （`time=240`，2003-01…2022-12；取对应年的 12 个月）。上限 2019：气象 forcing 只到 2019。
- 1979–2002 回填源：**`dynamic_monthly` 产品的逐月多年平均**（见 §2.3），不再使用
  `static_climatology` 产品。

**关键判定（§5 合规，已用全球逐格证明）**：§5 锁定"回填 = 2003–2022 同月的多年平均"。
本产品的回填 = `nanmean(2003–2022 dynamic_monthly)`（对每 month/class/grid 取可用年份的
均值）。已证明 `nanmean(dynamic)` 与所交付的回填气候态逐格一致（albedo max|diff|=6e-8，
lai=2e-6，float 精度）。
**注意（已排除的早期做法）**：`static_climatology` 产品是 support-weighted 气候态，与等权
多年平均**不同**——全球对比 `nanmean(dynamic)` vs `static_climatology`：albedo
max|diff|=**0.603**、约 **91%** 格点差>1e-5（lai/fcanopy 则 float 精度内相等）。因此
`static_climatology` **不满足** §5 字面规则,已弃用；早期版本曾误用它(与 daily 候选一致但
违反 §5),现已按 §5 重做 albedo/lai/fcanopy 三变量回填。

### 2.2 时间轴重写（硬约束）
源产品 `time:units="months since 2003-01-01"`，VIC `str_to_timeunits`
（`input_tools.c:295`）只认 SECONDS/MINUTES/HOURS/DAYS，遇 `months` 直接 `log_err`。
因此全部重写为：
- `units = "days since <YYYY>-01-01 00:00:00"`（逐年 origin，与既有 daily 集一致）
- `calendar = "standard"`（与气象 forcing 的 `CALENDAR` 一致）
- 12 条时间戳 = 该年每月第一天 00:00（standard 日历下的累计天数；闰年按 standard 规则）

### 2.3 1979–2002 回填规则（锁定 §5，已按字面实现）
每一年 12 个月都相同，等于 **2003–2022 同月的多年平均 = `nanmean` over available years of
`dynamic_monthly`**（逐 month/class/grid）。用 nanmean（可用年份均值）而非简单 mean：albedo
逐年只在"当年 active"tile 有值，简单 mean 会在部分覆盖格点产生 NaN；已验证 nanmean 在
**所有 static-active 格点**上有限（全 20 年皆 NaN 的非 class-14 static-active 格点数 = 0）。
保留季节变化；**不做线性外推、不倒序复制 2003 异常、不把气候态平均成年常数**。
属性 `backcast_rule` 标注为 nanmean-of-dynamic 的 reconstructed 气候态。

### 2.4 裸地兜底（barren fallback）
class-14 barren 在 **15,424** 个 cell 上无地表植被观测（`cv_barren_fallback_flag==1`，
取 static 与 dynamic 两个 Cv 产品逐年 flag 的并集）。在这些 cell 的 class-14 上：
`LAI=0, fcanopy=0, albedo=0.2`（若 albedo 产品本身有有限值则保留）。这是
canonical-domain 数值兼容兜底，**不代表 MODIS 观测到的裸地**，与回填契约 §3.1 一致，
与既有 daily 候选做法相同（daily 只覆盖 static flag 14,506 个，本产品并集 15,424 个，
额外修好了 daily 在若干年 active tile 上残留的 NaN）。

### 2.5 active tile 有限性（自查，见 §4）
对**逐年 dynamic Cv**（NAT-PCV）与 **static Cv**（回填年/NAT-P 的静态分配）两套 active
定义，交付文件在 active tile 上 **0 个非有限值**，且 finite 值均在合法范围
（LAI∈[0,20]，fcanopy/albedo∈[0,1]）。

---

## 3. 已排除

- **不做月间线性插值**：月内保持同一值（VIC 也如此）。
- **回填用 nanmean 而非简单 mean**：albedo 逐年只在当年 active tile 有值，简单 mean 会在
  部分覆盖格点产生 NaN；§5 的"多年平均"按可用年份均值（nanmean）实现。
- **不用 static_climatology 当回填气候态**：它是 support-weighted，≠ §5 的等权多年平均
  （albedo 全球差>1e-5 达 91% 格点）；已弃用。
- **不用最近月份/邻近 cell 静默填补**缺测；除锁定的裸地兜底外不新造数据。
- **不覆盖任何已验收产品**：源 final_vic14 与既有 daily 集全程只读。
- **不把 barren fallback 解释为观测**。

---

## 4. 校验做了什么、结果如何
交付：**41 个文件（1979–2019）+ 1 个 climatology 中间文件，合计 39 GB**（约 0.95 GB/年，
含三变量；比 §7 估算的 1.16 GB/年略小）。生成峰值内存 10.3 GB（双进程），未触发 OOM。
逐文件 md5 清单：`md5sums.txt`（42 项）。

1. **契约逐年核对**（`verify_monthly_veghist.py --years 1979-2019`，输出 `verify_all.json`）：
   time 维=12、veg_class=14、维序 `(time,veg_class,lat,lon)`、每月第一天 00:00 且顺序无
   重复无缺失、units=`days since <YYYY>-01-01`、calendar=standard、值域合法
   （LAI∈[0,20]，fcanopy/albedo∈[0,1]）。**结果：41/41 全部通过。**
   - lat/lon 与 domain 的最大差 ~1.4e-14（源产品自带的浮点表示差），VIC 的
     `check_domain_info.c` 用 `assert_close_double(rtol=0, atol=0.01)` 逐格比较，
     远在容差内；与既有 daily 候选、源产品用的是同一套坐标值。
2. **active tile 有限性**（同脚本）：**逐年 dynamic Cv 与 static Cv 下 active tile 上
   非有限值均 = 0**（全部 41 年、三变量）。这满足 §8.3“无效植被 forcing 应为 0”的前提。
   - 说明：static-active 判据用的是 static Cv barren-fallback 产品全集（6.8M tile）；
     回填年 albedo 在此判据下 = 0 —— nanmean(dynamic) 在所有 static-active 格点上有限
     （全 20 年皆 NaN 的非 class-14 static-active 格点数 = 0，见 §2.3）；观测年 albedo 的
     static 覆盖缺口见 §5（那是 VIC 运行期的 climatology 回退，不是文件缺测）。
3. **§5 回填合规（全球逐格证明）**：`nanmean(2003–2022 dynamic_monthly)` 逐 month/class/grid
   与所交付的回填气候态一致（albedo max|diff|=6e-8，lai=2e-6）。对照 `static_climatology`：
   albedo max|diff|=0.603、91% 格点差>1e-5，故 `static_climatology` 不满足 §5、已弃用。
   脚本：`prove_backfill_rule.py`、`check_nanmean_coverage.py`。
4. **daily-expanded vs monthly 真实 VIC 等价（已执行，见 §6）**：把 2019 月值展开成逐日
   forcing，monthly 与 daily 两套配置各跑一次，逐日比较 OUT_LAI/FCANOPY/ALBEDO/SWNET，
   **逐位一致（maxabsdiff=0）**。合成 case 亦在 `tests/monthly_veghist` 验证逐位一致
   （见其 README §5）。

---

## 5. 无法判定 / 已知限制

- **albedo 在 static Cv 下的覆盖缺口**：final_vic14 的 albedo 只在“该年实际 active”的
  tile 上有值（dynamic 产品未按 union gapfill；LAI/fcanopy 则 gapfill 到 union）。
  因此**观测年（2003–2019）在 static Cv（NAT-P）下**，每年约 8×10^5 个 albedo tile 为
  NaN，VIC 会限流警告并回退当月 parameter climatology。这是**已验收 albedo 产品的属性**
  （既有 daily 候选同样如此），不是本次转换引入，超出本任务范围（修它=重做 albedo
  gapfill，被 §6/§3 禁止）。**NAT-PCV（逐年 dynamic Cv）完全干净（0 非有限）。**
  回填年（1979–2002，用 nanmean(dynamic)，且回填年 Cv=static）三变量均 0 非有限。
- 仍有极少数 class-14 tile（未纳入 barren flag 的观测 class-14 且 albedo 缺测）——已被
  §2.5 的检查覆盖为 0；如后续 Cv/albedo 版本变化需重查。
- 全球 5min 规模的真实 VIC smoke 建议在长模拟前先跑一个月单核（见审计文档 §7）。

---

## 6. 真实 VIC daily-expanded vs monthly 等价（已执行，year 2019）

VIC driver：`VIC_monthly_veghist` @ commit `aaa7a5a8`。
case：全球 5min 网格上一个 6×6 全 active 窗口（i0=700,j0=1226，lat 2.375..2.79，
lon −77.79..−77.37），natural bundle 参数，合成气象（两次运行完全一致）。
veg forcing = 交付的 2019 月度文件的空间切片；daily-expanded = 其精确逐日展开
（已核对：NaN mask 一致、finite maxdiff=0）。case 目录：
`vic_coupled/Simulation/monthly_veghist_realcase/`（含 `EQUIVALENCE_RESULT.md`）。

**已确定：**
- 用**未改动的交付月度文件** + coverage-matched 参数（active tile 全部有有效 forcing）：
  MONTH 与 daily-expanded 两次运行 **OUT_LAI / OUT_FCANOPY / OUT_ALBEDO / OUT_SWNET
  逐位一致**（maxabsdiff=0，n=13140，全 365 天），**invalid forcing fallback = 0**。
  → monthly 读取与 daily 展开在真实数据上逐位等价。
- 独立复核（把 NaN 用有限值同样填入两套 forcing）：同样四变量全程逐位一致、fallback=0。

**无法判定 / 已排除为 forcing 缺陷：**
- 用 static natural bundle 直接跑未改动交付文件时，两次运行都在**相同的 2555 个**
  NaN-albedo tile-step 上回退（albedo 覆盖缺口，见 §5）。此时出现**单格差异**：cell(0,3)
  veg_class 10，4 月，MONTH 运行的聚合 OUT_ALBEDO/OUT_SWNET 为 NaN，daily 运行回退到
  climatology（有限）。两套输入可证明完全一致、两次运行 fallback 计数相同(2555)，故这是
  **VIC fallback 聚合路径的边缘行为，不是 forcing 文件或读取索引缺陷**，应单独作为 VIC
  issue 跟进，超出本任务范围。

---

## 7. 传输到 Snellius（已执行并校验）

按 `vic_infra/docs/runbooks/stage-data-to-snellius.md` §7：
- 目标：`/projects/0/prjs2087/vic/data/forcing/veghist_monthly/`（源端未删除）。
- rsync `-a --partial`，实测约 170 MB/s。
- 逐文件 md5 两端核对：Anunna manifest `md5sums.txt`（42 项）→ Snellius `md5sum -c`
  **42/42 OK，0 不一致**（41 年度文件 + 1 climatology 文件）。
- 传输脚本：`scripts/veghist_monthly/stage_to_snellius.sh {manifest|push|verify}`。

---

## 8. 版本与 commit

- 源产品：`final_vic14`（frozen，只读）——`dynamic_monthly`（2003–2019 逐年 + 1979–2002
  回填的 nanmean 来源）。`static_climatology` 曾在早期版本用作回填源，因不满足 §5 已弃用。
- 回填/裸地 Cv 依据：`natural/cv/..._barren_fallback_v1.nc`（static 与 dynamic）。
- VIC image driver：`vic_coupled/VIC_monthly_veghist` @ `aaa7a5a8`。
- 转换与校验代码：`vic_parameter/scripts/veghist_monthly/`
  （`generate_monthly_veghist.py`、`verify_monthly_veghist.py`、`build_real_equiv_case.py`
  等），仓库 `vic_parameter` HEAD `ceecd49`，脚本为该 HEAD 工作区新增文件（未提交）。

---

## 9. 生成与运维细节

- **内存约束**：Anunna 登录节点有 **16 GiB 每用户 cgroup 上限**
  （`user.slice/.../memory.max`，`memory.events` 可见 `oom_kill`）。生成器因此**逐变量流式**
  处理，峰值内存约 5 GiB；一次性持有三变量全年数组（约 15 GiB）会被 OOM kill。
- **分块**：输出变量 chunk = `(1,1,120,240)`（时间维拆到 1），与源 `dynamic_monthly` 一致，
  使 VIC 每步只解压当月的空间块；zlib complevel 4 + shuffle，约 0.95 GB/年（三变量）。
- **气候态构造（nanmean）**：对每变量、每月，读 20 年 `dynamic_monthly` 累加 sum/count，
  `nanmean = sum/count`，再叠加裸地兜底，写入 `climatology_2003_2022_barren_fallback_v1.nc`；
  1979–2002 逐年直接复用该气候态（仅时间轴不同），2003–2019 直接用当年 `dynamic_monthly`。
- **批量生成**：气候态 + 首年串行，其余年份 2 进程并行（峰值 ~10 GiB，仍在 16 GiB 内）；
  驱动 `run_all_years.sh`。观测年 2003–2019 与回填年 1979–2002 互不影响，可分别重跑。
- **读性能**：既有 daily 集 time-chunk=31，整层读取很慢（单日 slice >120s）；`final_vic14`
  monthly 与本产品 time-chunk=1，单月读取约 2.6s。回填气候态直接由 `dynamic_monthly` 计算，
  未走 daily 集。
- **分析环境**：`/home/WUR/liu297/miniconda3/envs/vic_global/bin/python`（netCDF4/xarray）；
  `ncdump`/`cdo` 在 `nco_env`。VIC 运行需 `LD_LIBRARY_PATH=<nco_env>/lib`，
  launcher `mpirun -np 1`（二进制链接 OpenMPI `libmpi.so.40`，与本机 `/usr/bin/mpirun`
  4.1.6 兼容）。

---

## 10. 修订历史与经过

- **回填规则更正（2026-08-20）**：最初把 1979–2002 回填源取为 frozen `static_climatology`
  产品（与已复核的 daily 候选一致，且 LAI/fcanopy 与多年平均在 float 精度内相等）。经负责人
  质询，全球逐格核对发现 `static_climatology` 的 albedo 是 support-weighted，与 §5 字面
  "等权多年平均"不同（max|diff|=0.603、约 91% 格点差>1e-5）。据此判定原做法**违反 §5**，
  已把三变量回填**重做为 `nanmean(2003–2022 dynamic_monthly)`**；仅 1979–2002 这 24 个文件
  与气候态中间文件改变，2003–2019 观测年文件未动。重做后 41/41 契约 + active-tile 校验通过。
- **传输与再校验**：首次生成的 41 文件已传 Snellius 并 md5 42/42 通过；§5 重做后仅重传 24 个
  改动的回填文件，并**重生成 manifest**。注意一次 md5 校验曾整批 FAIL——排查确认是
  **manifest 陈旧**（重生成步骤在一个中断的复合命令里未执行完，仍是旧 md5），**数据文件本身
  正确**（本地对同一陈旧 manifest 亦 FAIL 可佐证）。重生成 manifest → 本地抽验 OK → 推送 →
  Snellius `md5sum -c` **42/42 OK**。教训：改数据后必须先重生成并本地自校 manifest，再推送。
- **源产品只读**：`final_vic14` 三对源产品、既有 daily 集全程只读，mtime 未变；Anunna 源端
  未删除。
