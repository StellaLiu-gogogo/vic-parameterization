# HumanImpact 16-class monthly veghist：fcanopy floor 修复与验收

> 日期：2026-08-24
> 动机依据：[`HumanImpact_H0_preflight结果_20260824.md`](HumanImpact_H0_preflight结果_20260824.md) §C（H1 排期的唯一数据侧阻塞项）
> 交办 prompt：`vic_coupled/prompts/prompt_hi_veghist_fcanopy_floor.md`
> 被修对象：`outputs/human_impact/version_a/monthly_veghist/v1/HumanImpact_VersionA_16class_monthly_veghist_{2003..2022}.nc`（20 个文件）
> 结论：**20/20 通过最终验收**；2004 因过程事故重建后重修，详见 §5

---

## 0. 摘要（先读这段）

本次修复本身很简单：给 20 个文件的 `fcanopy` 施加下限 1.001e-4。但过程中发生了一起数据损坏
事故，暴露出一条比"floor 值取多少"重要得多的工程教训：

**对大文件做 `r+` 就地改写时，进程被中途杀死会留下"形式验收全绿、实际数据已损坏"的文件。**

具体地，第一次修复在登录节点用 `nohup` 跑，被会话拆除杀掉，导致 2004 文件月 0–5 的
`fcanopy` NaN 掩膜被打乱——**且是双向的**：既有活动瓦片丢失有限值，也有非活动瓦片被写入
伪值。而按 §C 原定的验收标准（`min(fcanopy) ≥ 1.001e-4`、`n(≤1e-4) = 0`）重跑后**照样全部
通过**，因为 floor 是幂等操作、且"NaN 保持 NaN"，它既补齐了 floor 也永久保留了那些洞。

该损坏是靠**与建库 QA 清单比对 finite 值数**发现的（§5.2）。据此本文把两条检查固化为以后
同类原地改写任务的**硬标准**（§6）。

---

## 1. 动机

`HumanImpact_H0_preflight结果_20260824.md` §C 判定：20 个 monthly veghist 文件的 `fcanopy`
未做下限处理，每年 `min = 0.0`、`n(≤1e-4) = 7,735,524`。

VIC 对分配瓦片的检查（`vic_force.c:597`）是与 `MIN_FCANOPY`（`vic_def.h` 中的 double `1e-4`）
做**严格大于**比较。真实暴露全部集中在 **class 16 (barren)、且全部是 `fcanopy = 0`**：
2003 年 6,814,296 瓦片-月、2010 年 6,594,936、2022 年 6,484,068。natural 线在 E5a 首跑因同一
签名产生 5,900 万条 WARN / 8.6 GB 日志，性能同时被 I/O 拖累。

## 2. 方法

对每个文件的 `fcanopy` 变量，仅对有限值取下限，NaN 保持 NaN：

```python
data = np.where(np.isfinite(data), np.maximum(data, np.float32(1.001e-4)), data)
```

- **只动 `fcanopy`**；`lai` / `albedo` / 时轴 / 坐标 / 属性逐比特不变。
- **floor 必须是 `1.001e-4` 而不是 `1e-4`**：`np.float32(1e-4)` 的双精度值是
  `9.9999997e-05`，**严格小于** VIC 的 double 阈值 `1e-4`，过不了严格大于判定。natural 线
  第一次用 `1e-4` 就因此翻过车（precedent：`scripts/veghist_monthly/generate_monthly_veghist.py`
  提交 `7b3eaaa9`，其中 `1.001e-4` 的选择理由写在第 147–153 行注释里）。
  `np.float32(1.001e-4)` 的双精度值是 **`1.0009999823523685e-4`**，经 float32 往返后仍严格大于阈值。
- 实施方式：`netCDF4.Dataset(path, "r+")` 就地改写，**逐月切片**处理（每片
  `16×1680×4320` float32 ≈ 464 MB），只在该月确有变化时才写回。
- floor 是**幂等**操作：对已修好的文件重跑改动数为 0，SHA256 不变（已在 2003 上实测验证）。

**注意验收判据的一个陷阱**：不能字面写 `min >= 1.001e-4`。Python double 的 `1.001e-4` 大于
`float(np.float32(1.001e-4))`，这样写会把正确的结果误判为失败。正确的比较对象是
`float(np.float32(1.001e-4))`，并另加一条 `min > 1e-4`（VIC 的真实条件）。

### 脚本与作业

| 文件 | 用途 |
|---|---|
| `work/tmp_fcanopy_floor/apply_fcanopy_floor.py` | 施加 floor；同时对 lai/albedo 原始字节做修改前后 md5 比对 |
| `work/tmp_fcanopy_floor/apply_fcanopy_floor.slurm` | Slurm job array（每年一任务） |
| `work/tmp_fcanopy_floor/final_verify.py` | **独立**最终复扫，重新读盘，不信任修复期报告 |
| `work/tmp_fcanopy_floor/final_verify.slurm` | 复扫 job array |
| `work/tmp_fcanopy_floor/reports/`, `verify/` | 逐文件 JSON 报告 |
| `work/tmp_fcanopy_floor/quarantine_2004/` | 损坏件与旧 manifest 的隔离保留 |

## 3. 逐文件修复前后统计

「修复前」取自各文件最终一次 floor 作业的读入态；2004 的行是**重建之后**的状态
（即原始未修状态，与其余年份一致）。

| 年份 | 修复前 min(fcanopy) | 修复前 n(≤1e-4) | 修复后 min(fcanopy) | 修复后 n(≤1e-4) | 改动值数 |
|---|---|---|---|---|---|
| 2003 | 0.0001001 | 0 | 0.00010009999823523685 | 0 | 0（先前已修，幂等重跑确认） |
| 2004 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524（重建后重修） |
| 2005 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2006 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2007 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2008 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2009 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2010 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2011 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2012 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2013 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2014 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2015 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2016 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2017 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2018 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2019 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2020 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2021 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |
| 2022 | 0 | 7,735,524 | 0.00010009999823523685 | 0 | 7,735,524 |

- 修复后 `min(fcanopy)` 在 20 个文件上取值**唯一**：`1.0009999823523685e-4`
  （= `float(np.float32(1.001e-4))`，严格大于 VIC 的 `1e-4`）。
- 全部 20 个文件 `n(≤1e-4) = 0`，合计改动 **146,974,956** 个值（19 × 7,735,524）。
- `max(fcanopy)` 修改前后逐文件不变，均 ≤ 1.0。

## 4. 最终验收结果

由 `final_verify.py` 独立复扫（重新读盘、重算 SHA256，不复用修复期的任何中间结果），
job array `42144779`，20 个任务全部 COMPLETED，**12 项检查 × 20 文件 = 240/240 通过**。

| 检查项 | 含义 | 通过 |
|---|---|---|
| `fcanopy_no_le_1e-4` | `n(≤1e-4) = 0`（float64 判定） | 20/20 |
| `fcanopy_min_ge_floor` | `min ≥ float(np.float32(1.001e-4))` | 20/20 |
| `fcanopy_min_gt_vic_thresh` | `min > 1e-4`（VIC `MIN_FCANOPY`，double） | 20/20 |
| `fcanopy_max_le_1` | `max ≤ 1.0` | 20/20 |
| `finite_count_lai_matches_build_qa` | **finite 数与建库 QA 清单一致** | 20/20 |
| `finite_count_fcanopy_matches_build_qa` | **同上** | 20/20 |
| `finite_count_albedo_matches_build_qa` | **同上** | 20/20 |
| `nan_mask_fcanopy_equals_lai` | **逐元素 `isnan(fcanopy) == isnan(lai)`** | 20/20 |
| `nan_mask_albedo_equals_lai` | **逐元素 `isnan(albedo) == isnan(lai)`** | 20/20 |
| `time_n_is_12` | 时轴 12 步 | 20/20 |
| `time_first_is_zero` | 时轴首值 = 0.0 | 20/20 |
| `time_units_matches_year` | `units == "days since <YYYY>-01-01 00:00:00"` | 20/20 |

### lai / albedo 未被污染

除上表的 finite 数与掩膜恒等外，修复期作业（`apply_fcanopy_floor.py`）另做了更强的证明：
对 `lai` 和 `albedo` 的**全部原始字节**在修改前后各算一次 md5，20 个文件**全部一致**，
即逐比特未变（不是抽样）。同时统计 `lai` / `albedo` 中等于 `float32(1.001e-4)` 的值个数——
若 floor 被误施加到这两个变量上，该签名会立刻暴露——20 个文件**合计为 0**。

坐标与属性：`time` / `veg_class` / `lat` / `lon` 四个坐标变量的 md5、dtype、首末值，以及
三个数据变量的全部属性（含 `_FillValue`）、dtype、维序、chunking、filters，加上全局属性，
修改前后逐项比对一致（`signature_unchanged` 20/20）。

### finite 值数

| 年份 | 建库 QA finite（三变量同值） | lai 实测 | fcanopy 实测 | albedo 实测 |
|---|---|---|---|---|
| 2003–2022（每一年） | 108,737,076 | 108,737,076 | 108,737,076 | 108,737,076 |

（逐年明细见 `manifests/human_impact/version_a_16class/B7_monthly_veghist_v1_fcanopy_floor_SHA256.json`。）

### 校验和

`outputs/human_impact/version_a/monthly_veghist/v1/SHA256SUMS`（标准 `sha256sum` 格式，
自身不入清单）。SHA256 经三次独立计算一致：floor 作业、复扫作业、coreutils `sha256sum -c`。

| 年份 | SHA256 | 字节数 |
|---|---|---|
| 2003 | `f739430348e8d724c8ee8f92434c12579139c8ec61ad086114f8da2d979afba1` | 1,184,600,899 |
| 2004 | `696128a84c9cae5f45479efba3364c09153c9e8a7d8c5146cf8621b2b3d0df67` | 1,184,073,471 |
| 2005 | `df4fa1d9c2aa9fe754c8dc3734beca1d32c89c20c33b32109dca272288c952fa` | 1,183,657,390 |
| 2006 | `0c1ace3fb40670c67195329c68687964edccc6145082cbdf694f432d7a8cbafd` | 1,183,541,965 |
| 2007 | `79b812d464d57e28a2961d98b29ce255f854b5b334c6595015f31a208b174d3b` | 1,183,464,681 |
| 2008 | `26d66abdbef778fd8e35b696c2962d5e423da577c16f1895e2f59843cfa7aaa8` | 1,184,162,156 |
| 2009 | `0e1f6b1aaecec25629ed1f4f6f499bf6a1b119f3fc6fbca858eb1a1872dc5e7f` | 1,183,646,352 |
| 2010 | `e8d1533e3ad297b42c1c0795d7494ed5003ae8ce68f95861a63f739fbcde8021` | 1,183,489,228 |
| 2011 | `0c1352b36edebefdca8c1413793fdce94ab46af2b52a1c8dba59fabd3ed9f189` | 1,182,118,789 |
| 2012 | `f2640a5acffb1d725918cde190f76e569fc45e79f1f88002ebb3ccdb6ea0e6ab` | 1,182,882,667 |
| 2013 | `dea9d7ab284b130c9b22d65929392827e6668b9f409e7acd4fc6688572a45371` | 1,181,568,577 |
| 2014 | `b9a4b1919c75a2a295aff6dff4586fbcababcb5b197c0404e746e23bc7efe70b` | 1,182,409,673 |
| 2015 | `eb664d12b81f68dd497da30546aa14a4419708c734ae236dfd42555b82b67182` | 1,181,709,498 |
| 2016 | `0d45d3bb9a3e247712d548078d9fc4cbd731c957c076ed0698f7a2c107aa9715` | 1,181,269,219 |
| 2017 | `c8ecb3a7330113b7f61c224e6121b4b2abe45346dc79d9538e04e9f4915404ab` | 1,180,619,813 |
| 2018 | `ede3c3d73361923b39fc08a9362bf24cc524171c6402dc4ddf30f47268bdda49` | 1,181,268,055 |
| 2019 | `0d6ada28b511e7c23623babdca8be82aa89d543f0397b305aee6579203a213e5` | 1,181,619,324 |
| 2020 | `ae941857ecafe4154813f16e3aabfdaadf315415fe397f03f1f251a8eb219275` | 1,180,443,534 |
| 2021 | `74cb4a654083aaa85a57d0a8d9e5426bd52c557ca4ec450482352c9b580efe37` | 1,180,628,372 |
| 2022 | `098e3d03c791dfbcc829cd261616f464ad8e75dd826b342bf8c2327a35ce7f9b` | 1,182,066,752 |

`SHA256SUMS` 自身的 SHA256 = `cdc96b5512f6db1800af4eccf26c9f99bdf007d6a1790e8a3861055ee620f8ed`。

> **清单归档位置的约定**：仓库 `.gitignore` 第 32 行忽略 `outputs/*`，且现有 9 份
> `SHA256SUMS` 无一进 git——既有约定是「数据与其校验和留在 Lustre，可版本化的元信息进
> `manifests/`」。故本次不使用 `git add -f` 破例，而是把同内容以 manifest 形式提交到
> `manifests/human_impact/version_a_16class/B7_monthly_veghist_v1_fcanopy_floor_SHA256.json`
> （含逐文件 SHA256、字节数、finite 数、12 项检查结果，以及 `SHA256SUMS` 自身的 SHA256）。

---

## 5. 事件记录：登录节点被杀 → 2004 数据损坏 → 重建

### 5.1 时间线

| 时刻 | 事件 |
|---|---|
| 2026-08-17 | 20 个文件由 `tools/build_version_a_monthly_veghist_year.py` 建成，逐年 QA 全部 `status: pass`（`all_active_finite`、`all_inactive_fill` 均为 true） |
| 2026-08-24 上午 | H0 preflight §C 判定 fcanopy 缺 floor，交办修复 |
| 2026-08-24 ~11:10 | 第一次修复：在**登录节点**用 `nohup` 跑，2003 完成 |
| 2026-08-24 ~11:17 | 进程随会话拆除被杀，2004 停在写入中途（月 0–5 部分处理，月 6–11 完全未动），2005–2022 未开始 |
| 2026-08-24 11:25 | 改用 sbatch job array `42144494`（20 任务并发 8 路）重做，20/20 COMPLETED，形式验收全绿 |
| 2026-08-24 ~11:45 | **比对建库 QA 的 finite 数，发现 2004 的 fcanopy 少了 1,712,527 个有限值** |
| 2026-08-24 12:12–12:33 | 重建 2004（`42144777`）→ 重施 floor（`42144778`）→ 全量独立复扫（`42144779`），全部通过 |

### 5.2 损坏的形态：双向 NaN 掩膜错乱

**这是本文最重要的一节。**

正常文件的不变量是：`lai`、`fcanopy`、`albedo` 三个变量的 NaN 掩膜**逐元素完全相同**
（同一套瓦片分配决定谁是活动瓦片），每月 finite 数均为 9,061,423，全年 108,737,076。

被杀那次之后，2004 的 fcanopy 逐月「NaN 数 − lai NaN 数」为：

| 月 | 0 | 1 | 2 | 3 | 4 | 5 | 6–11 |
|---|---|---|---|---|---|---|---|
| 净多出的 NaN | 393,518 | 307,772 | 341,780 | 336,308 | 318,928 | 14,221 | **0** |

**多出来的 NaN 精确落在被杀那次处理过的月 0–5，完全未动过的月 6–11 一个都没有**；月 5
（当时只处理了约 11% 就被杀）只多 14,221 个——数量严格跟随中断进度。

进一步逐元素分解后发现，损坏是**双向的**：

| | 2004 月 0 | 2004 月 5 | 2004 月 6 | 2005 月 0（对照） |
|---|---|---|---|---|
| `isnan(fcanopy) & isfinite(lai)`（**活动瓦片丢失有限值**） | 511,174 | 60,571 | 0 | 0 |
| `isfinite(fcanopy) & isnan(lai)`（**非活动瓦片被写入伪值**） | 117,656 | 46,350 | 0 | 0 |
| `isnan(albedo) & isfinite(lai)` | 0 | 0 | 0 | 0 |
| 受影响类别 | 仅 class 16 (barren) | 仅 class 16 | — | — |

月 0 的净差 511,174 − 117,656 = 393,518，与上表吻合。受影响的纬度行 1,020 行、跨 64 个
16 行 chunk 块，与 `chunksizes=(1,1,16,4320)` 的分块结构一致——符合"HDF5 chunk 被重新分配后
未落盘，读回即 `_FillValue = NaN`"的机制。损坏全部落在 class 16 (barren)，正是 §C 指出的
唯一暴露类，也就是这次改写实际触及最多的地方。

**这意味着什么**：非活动瓦片上那 117,656 个伪值会与活动瓦片上丢失的 511,174 个值**相互抵消**
一部分。如果两者数量恰好相等，单纯比对 finite **总数**将完全看不出异常。这次只是恰好没有
抵消干净才露了出来。**因此"finite 数一致"是必要不充分的，真正的硬标准是逐元素掩膜恒等。**

2004 同时违反了 B7 契约的两条：`all_active_finite`（活动瓦片出现 NaN）与
`all_inactive_fill`（非活动瓦片出现有限值）。

### 5.3 为什么形式验收会"假绿"

改用 sbatch 重做时，floor 对 2004 是幂等的——它补齐了剩余的 floor，但：

- floor 的规则是「**NaN 保持 NaN**」，所以它**不可能**还原那 511,174 个被抹掉的值；
- §C 原定的验收判据只看 `min(fcanopy)` 与 `n(≤1e-4)`，两者都只针对**有限值**，
  对"有限值变没了"完全无感。

结果就是：**20/20 全绿，而 2004 带着 171 万个洞通过了验收**。若不是额外做了 finite 数比对，
这个文件会直接进 H1 生产。

### 5.4 机制对照：为什么其余 19 年从未受损

原生成脚本是**原子写入**的：`src/vic_parameter/human_impact/veghist.py:97-112` 先写
`output.with_suffix(".nc.partial")`，全部写完后再 `os.replace(partial, output)`。进程在
任何中途被杀，受损的只是那个 `.partial` 临时文件，正式产品要么是完整的旧版、要么是完整的
新版，不存在中间态。这正是 2003、2005–2022 在整个事件中毫发无伤的直接原因。

而被杀那次（以及本次修复本身）用的是 `netCDF4.Dataset(path, "r+")` **就地改写**，
**没有这层保护**：进程一死，正式产品本身就停在半损坏状态，而且文件仍能正常打开、
没有任何 HDF5 损坏迹象。

> 需要如实说明：本次修复用的仍然是 `r+` 就地改写，同样没有原子性保护。它之所以安全，靠的
> 是两件事——Slurm 保证进程不会被会话边界杀死，以及事后用独立脚本重新读盘复扫。**"用
> Slurm" 与 "独立复扫" 缺一不可**，不能因为这次成功就把 `r+` 就地改写当成安全做法。

### 5.5 修复动作

1. 把损坏件与两份旧 manifest **移入隔离目录保留**（不删除），留作证据：
   `work/tmp_fcanopy_floor/quarantine_2004/`（`...2004.nc.damaged_prekill` 及两份
   `B7_monthly_veghist_2004_v1*.json.moved`）。
2. 用原生成脚本重建 2004：`sbatch --array=2004 --time=06:00:00 --mem=24G
   slurm/human_impact_monthly_veghist_2004_2022.slurm`（作业 `42144777`，17 分 29 秒），
   同一作业内自动重跑 `tools/audit_version_a_monthly_veghist_year.py`。
3. **重建结果与建库时逐字节等价**：新生成的 `B7_monthly_veghist_2004_v1.json`（provenance
   counts）与 `B7_monthly_veghist_2004_v1_QA.json`（统计与检查）同 2026-08-17 版本
   **完全一致**（`status: pass`、`all_active_finite: true`、`all_inactive_fill: true`、
   三变量 finite 均 108,737,076）。这证明重建忠实复现了原产品，损坏确系事后写入所致。
4. 对新 2004 重施 floor（作业 `42144778`，4 分 19 秒），再随其余 19 个文件一起独立复扫。

### 5.6 过程中的另一次拦截（Slurm walltime）

重建作业首投（`42144695`）沿用了 `slurm/human_impact_monthly_veghist_2004_2022.slurm` 里写死的
`--time=01:00:00`。运行中采样 `.partial` 增长速率（10 分 18 秒写了 174 MB / 目标约 1.18 GB）
推算需约 70 分钟，**将会 TIMEOUT**。`scontrol update TimeLimit=06:00:00` 被拒
（普通用户只能调低不能调高），遂主动取消、清理残留 `.partial`（生成脚本对残留 `.partial`
会 `FileExistsError` 拒绝启动）、以 `--time=06:00:00 --mem=24G` 重投，仅损失 10 分钟。

值得记一笔：**这个任务前后栽在同一件事上两次——低估大文件 I/O 的耗时**。第一次是登录节点
（无时限但会被会话拆除杀死），第二次是 Slurm walltime 卡死。同一个坑的两种形态。

---

## 6. 固化为标准：以后所有"就地改写大文件"任务的强制项

1. **必须用 Slurm 提交，不得在登录节点跑**，并按实测 I/O 速率申请充裕 walltime
   （宁可多申请；提交后用 `squeue` 确认入队，不要用 `tail -f` 空等）。
2. **必须做独立复扫**：用与修改脚本分离的程序重新读盘验证，不复用修改期的中间结果。
3. **必须比对 finite 值数与建库 QA 清单**（`manifests/.../*_QA.json` 的
   `statistics.<var>.finite`）。这是本次抓到 floor 检查抓不到的洞的那一条。
4. **必须做逐元素 NaN 掩膜恒等检查**：`isnan(fcanopy) == isnan(lai) == isnan(albedo)`。
   第 3 条在最坏情况下会被正负抵消掩盖（§5.2），这一条不会。
5. **未改动的变量必须做全量原始字节 md5 比对**（不是抽样），并检查它们没有被写入本次
   floor 值这类污染签名。
6. 优先考虑**原子写入**（写 `.partial` 再 `os.replace`）而非 `r+` 就地改写；若必须就地
   改写，第 1、2 条不可省。

---

## 7. 影响与后续

- §C 是 H1 排期的唯一数据侧阻塞项，**现已解除**。H1（WATERUSE 单月全球 smoke）
  无其他数据侧前置。
- H 线 FROM_VEGHIST 配置可直接使用
  `outputs/human_impact/version_a/monthly_veghist/v1/HumanImpact_VersionA_16class_monthly_veghist_<YYYY>.nc`，
  文件名形态匹配 VIC 的 `"%s%4d.nc"` 约定。
- 本次**未触碰** coverage、bundle 或任何其它数据产品。
- 隔离目录 `work/tmp_fcanopy_floor/quarantine_2004/` 中的 1.18 GB 损坏件在本文归档后可删除；
  在此之前保留作为事件证据。
