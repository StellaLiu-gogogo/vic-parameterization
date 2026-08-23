# Natural static bundle v3：按 dynamic Cv 并集分配植被瓦片

> 日期：2026-08-22
> 任务来源：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/prompts/prompt_bundle_v3_union_tiles.md`
> 基线：`outputs/natural/bundles/v2/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v2.nc`
> （md5 `d8265bb0b6425134eb17dc875c2f4664`，构建时已校验）；root-a 同步产出
> 并集来源：`outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc`
> 域：`vic_global_5min_domain_nogl.nc`，2,188,551 active cells
> 产出：`outputs/natural/bundles/v3/vic_global_5min_natural_static_soil-v10_root-{a,b-zeng2001}_v3.nc`
> 状态：见 §6 验收证据

## 1. 为什么需要 v3

v2 按单一静态 Cv 分配瓦片。dynamic Cv 路线（NAT-PCV / Gate E5b）下，
`lu_force.c:80-88` 在"forcing 给出某类 Cv>0 但该格点未为该类分配瓦片"时 `log_err`
终止——离线检查证实 2003–2022 每一年都有 3.4%–8.6% 的 active 格点踩中。该
`log_err` 守护的是静默的面积重分配错误，不能删（任务书 §1.2 已审源码），
所以修复在参数侧：v3 把瓦片分配改为 **static ∪ dynamic(2003–2022) 并集**，
其余科学值一律继承 v2。

## 2. 并集规则与新增瓦片规模

对每个 active 格点：`need = {class : 任一年 dynamic_Cv > 0}`，
`have = {class : v2 Cv > 0}`，对 `need \ have` 新增瓦片。用 v2 Cv 与 dynamic
产品逐类逐年实测（`tools/build_natural_static_bundle_v3_union.py` 内
`compute_union_need`，audit 复核）：

| VIC 类 | 新增瓦片数 | | VIC 类 | 新增瓦片数 |
|---|---|---|---|---|
| 1 ENF | 56,530 | | 8 木本稀树草原 | 86,455 |
| 2 EBF | 26,278 | | 9 稀树草原 | 93,543 |
| 3 DNF | 36,119 | | 10 草地 | 133,105 |
| 4 DBF | 88,804 | | 11 湿地 | **0** |
| 5 混交林 | 71,154 | | 12 农田 | 58,171 |
| 6 闭合灌丛 | 53,616 | | 13 城市 | 547 |
| 7 开放灌丛 | 87,861 | | 14 裸地 | 51,191 |

合计 **843,374 个新增 (cell, class) 瓦片**（root-a/root-b 相同，二者 Cv 本就同源）。
类 11（永久湿地）为 0 是 dynamic 产品的湿地类在静态组成之外从未出现所致，非遗漏。

## 3. 关键决策（均写入 v3 全局属性）

### 3.1 极小 Cv 值：`epsilon = 1e-6`

- `vic_init.c:1153` 分配条件是 **`Cv > 0` 严格大于零**，写 0 无效；
- 1e-6 远小于 dynamic 产品自身阈值 `cv_gt_0p001`（1e-3），不会与真实覆盖混淆；
- 归一化后新瓦片 Cv = `1e-6/(1+n·1e-6)` ≈ 9.9999e-7，double 下严格 > 0；
- 对静态运行的水文影响 ≤ 1e-6 量级面积，可忽略。

### 3.2 归一化只作用于"有新增瓦片的格点"

v2 的 Cv 闭合在 1e-6 容差内但不严格等于 1。若全域重新归一化，会在**没有**
新增瓦片的格点上引入 ~1e-7–1e-6 的扰动，违反"既有科学值 max|diff| = 0"。
因此只对新增了瓦片的格点做 `Cv /= sum`，其余格点逐位继承 v2
（`renormalized_cv`，有单元测试 `tests/test_bundle_v3_union.py`）。
既有瓦片的 Cv 变化上界为 `n_new × 1e-6`（n_new 为该格点新增类数）。

### 3.3 Nveg：沿用 v2 规则重算

v2 规则（组件文件属性 `Nveg_rule`）：**`Nveg = count(Cv>0, VIC 类 1–13)`，
类 14 裸地不计入**。新增瓦片后按同一规则重算。该规则满足
`vic_init.c:1186-1196` 的 `Nveg ≤ count(Cv>0) ≤ Nveg + Nbare`（Nbare=1）：
count 与 Nveg 之差恰为"该格点是否有裸地瓦片"（0 或 1）。audit 全域验证无违例。

### 3.4 新增瓦片的植被字段来源——关键发现：v2 已经带了

逐一核查 v2 的按 veg_class 索引变量在"active 且 Cv==0"格点上的定义情况：

- **`LAI`/`albedo`/`fcanopy`**：v2 组装时把 2003–2022 static climatology
  （`outputs/vegetation/final_vic14/{lai,fcanopy,albedo}_VIC14_static_climatology_2003_2022_domain_nogl.nc`）
  **整场写入**，而该 climatology 的每类定义域恰好是"该类在 2003–2022 任一年
  出现过的格点"——**正是 dynamic 并集**。实测：843,374 个新增瓦片中，
  类 1–13 的 792,183 个全部有 climatology 值；类 14 的 51,191 个中 50,950 个有值。
  即新增瓦片的这三个字段**无需任何新数据，直接继承 v2 中已存在的 climatology 值**，
  与该类在其他格点的取法完全同源。
- **例外：241 个"从未被 MODIS 观测到组成"的裸地瓦片**（barren-fallback 格点在
  某年 dynamic 又给出裸地）。按 v2 既有 barren fallback 规则填充：
  `LAI=0`、`albedo=0.2`、`fcanopy=floor`（见 §3.5）。不凭空造值——这是 v2
  组件属性 `barren_fallback_rule = "Cv14=1 Nveg=0 LAI=0 fcanopy=0 albedo=0.2"`
  的同一规则（fcanopy 由 0 提升到下限，见下）。
- **vegetation library 10 字段**（`overstory rarc rmin RGL rad_atten wind_atten
  trunk_ratio wind_h displacement veg_rough`）与 **root 字段**
  （`root_depth root_fract`）：实测在**所有 active 格点、所有 14 类**上均有定义
  （legacy library 与 root 产品本就是全域按类展开的），新增瓦片直接读到真实值。
- 构建脚本对每个新增瓦片逐字段验证有限性（以 v2 实际变量清单为准），
  任何非有限值立即中止构建。

### 3.5 fcanopy 下限：`1.001e-4`（不是 1e-4，不是 0）

`MIN_FCANOPY = 0.0001`（`vic_def.h:74`，double）与 `vic_force.c:597` 的严格 `<`
比较：float32(1e-4) = 9.9999997e-05 < 1e-4，会触发每步每格点每瓦片的钳制告警
（E5a 首跑 25 分钟 5,900 万条 WARN 的教训）。v3 对所有有限 fcanopy 值取
`max(fcanopy, 1.001e-4)` 内置下限，Snellius 上的 `..._v2_fcanopyfloor.nc`
临时补丁不再需要。实测 v2 中低于下限的值**全部**是类 14 裸地的 fcanopy=0
（7,696,044 个值 = 641,337 个裸地瓦片 × 12 个月），与 E4a 文档 §2.1 的
fcanopy 钳制普查结论一致——该下限正是 VIC 运行时本来就会钳到的值,提前写入
参数侧只是消音，不改物理。

## 4. 构建方法：字节复制 + 只重写四处

`tools/build_natural_static_bundle_v3_union.py`：

1. 校验 v2 md5 后 **`copyfile` 逐字节复制**为 v3——所有未触碰变量天然逐位继承；
2. 重写 `Cv`（epsilon + 按 §3.2 归一化）；
3. 重写 `Nveg`（§3.3 规则）；
4. 241 个裸地 fallback 瓦片填 `LAI/albedo/fcanopy`（§3.4）；
5. 全场 fcanopy 下限（§3.5）；
6. 写入 v3 溯源全局属性；同时产出 sidecar QA 文件
   `union_tile_additions_{root-a,root-b}_v3.nc`（逐瓦片 added 标志）与
   build report JSON。

v3 与 v2 的差异因此**在机制上就只可能**出现在 `Cv`、`Nveg`、`fcanopy` 与
241 个裸地瓦片的 `LAI`/`albedo`——audit 再对**全部其余变量逐平面证明
max|diff|=0 且 fill mask 一致**，双保险。

## 5. 交付物

| 物件 | 路径 |
|---|---|
| v3 bundle（root-b，gate 链使用） | `outputs/natural/bundles/v3/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc` |
| v3 bundle（root-a，对照） | `outputs/natural/bundles/v3/vic_global_5min_natural_static_soil-v10_root-a_v3.nc` |
| sidecar 新增瓦片标志 | `outputs/natural/bundles/v3/union_tile_additions_{root-a,root-b}_v3.nc` |
| 构建脚本 | `tools/build_natural_static_bundle_v3_union.py`（单元测试 `tests/test_bundle_v3_union.py`，5 passed） |
| 验收脚本 | `tools/audit_natural_static_bundle_v3_union.py` |
| manifest 合并 | `tools/build_natural_static_v3_manifest.py` |
| slurm | `slurm/build_natural_static_root_ab_v3_union.slurm`、`slurm/audit_natural_static_root_ab_bundles_v3.slurm` |
| manifest | `manifests/verification/natural_bundle/natural_static_root_ab_bundles_v3.json`（含逐年兼容性、回归、契约、preflight 全部证据） |
| 单项证据 JSON | `manifests/verification/natural_bundle/natural_static_v3_union_audit_{root-a,root-b}.json`、`natural_static_v3_preflight_{root-a,root-b}.json`、`outputs/natural/bundles/v3/build_report_{root-a,root-b}_v3.json` |

## 6. 验收证据（jobs 42130732 build / 42130733 audit，全部 COMPLETED；root-a 与 root-b 结论一致）

1. **兼容性归零**：按 `check_dyncv_compat.py` 同一判据（`dynCv>0 且 bundleCv==0`）
   逐年重查，v3 下 **2003–2022 全部 20 年 = 0**（格点数与 (cell,class) 对数均为 0；
   v2 基线下最差年 2003 为 187,133 格点 / 实测 200,312 对）。
2. **不回归**：全部非豁免变量（**70 个**）逐平面 **max|diff| = 0、fill mask 完全一致**；
   既有瓦片 Cv 变化最大 **5.9999e-6**（= 单格点最多 6 个新增类 × 1e-6，符合
   `n_new × ε` 上界），且严格局限于新增瓦片的 661,447 个格点（其外 max|diff| = 0）；
   新瓦片 Cv ∈ [9.99994e-7, 9.99999e-7]；Nveg 变化 625,306 格点（= 新增了 1–13 类
   瓦片的格点；另 36,141 格点只新增裸地瓦片，Nveg 不变），未新增格点上 0 变化。
3. **VIC 契约**：`Nveg ≤ count(Cv>0) ≤ Nveg+1` 全域 0 违例（Nveg 最大 11）；
   active 格点 Cv 闭合 1e-6 容差 0 违例（新增格点归一化残差 ≤ 4.4e-16）；
   植被瓦片 root_fract 闭合 1e-5 容差 0 违例，裸地瓦片 root_fract 和为 0 亦 0 违例。
4. **无缺测**：所有 Cv>0 瓦片上全部植被字段（月度 5 + 类 8 + 根 2）**0 non-finite**。
5. **fcanopy 下限**：全域有限 fcanopy 最小值 = **1.001e-4，严格 > 1e-4**；
   共 7,698,936 个值被抬升（v2 的 7,696,044 个裸地 0 值 + 241 个 fallback 裸地
   瓦片 × 12 月 = 2,892 个填充值），单值最大抬升幅度 1.001e-4。
6. **VIC preflight**：`VIC_monthly_veghist/tests/preflight/check_parameter_bundle.py`
   对两个 v3 bundle 均 **PREFLIGHT PASSED**。唯一 NOTE 为 v2 既有的
   `annual_prec` 35,399 个 non-finite active 格点（VIC 读而不用，v3 逐位继承,
   非本次引入）。

md5：root-b v3 = `e5cf464691020bc5ac40a293a13e3eef`；两 bundle 的 md5 均记录在
manifest 与 build report 中。

## 7. 已确定 / 已排除 / 无法判定

**已确定**

- 并集规模：843,374 个新增瓦片，覆盖 661,447 个格点（30.2% active，单格点最多 6 个），见 §2；
- 新增瓦片三个 climatology 字段在 v2 中已有值（§3.4 的定义域重合是实测，不是假设）；
- library/root 字段全域全类有定义（逐类抽查 + 构建期全量验证 + audit 全量验证）；
- v2 中所有低于 fcanopy 下限的值都是裸地类的 0（无其他类受下限影响）；
- v2 Nveg 与"count(Cv>0, 1–13)"规则全域一致（audit 重算 0 违例，规则闭环）。

**已排除**

- 改 VIC 源码（任务书 §1.2 禁止且理由充分，未触碰）；
- 全域 Cv 重归一化（会污染无新增格点的既有值，§3.2）；
- 为新增瓦片外插/造值（唯一的填充是 241 个裸地瓦片，用的是 v2 既有 fallback 规则）；
- 用 1e-4 或 0 做 fcanopy 下限（§3.5）；
- 覆盖 v1/v2 或触碰 monthly veghist forcing 产品（v3 走新路径,forcing 未动）。

**无法判定（参数侧无法验证，留给 E5b）**

- v3 与 dynamic Cv forcing 在 VIC 运行时的实际兼容性只能由 Gate E5b smoke 最终
  确认——本审计复刻了 `lu_force.c` 的判据,但没有替真实 VIC 跑过；
- 新增 epsilon 瓦片在 41 年生产运行中对状态量存储/计算成本的影响
  （全域平均每 active 格点多 0.39 个瓦片槽位、新增格点上平均 1.28 个,
  内存与 CPU 成本上升幅度未测）；
- dynamic Cv 2003–2022 之外年份（1979–2002 用 2003 组成回填的方案）是否引入
  新的类别不在本次并集内——按现行方案不会（回填只复用 2003 组成）,但若
  forcing 方案改变需重新检查并集。

## 8. 复现

```bash
cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
BUILD=$(sbatch --parsable slurm/build_natural_static_root_ab_v3_union.slurm)
sbatch --dependency=afterok:$BUILD slurm/audit_natural_static_root_ab_bundles_v3.slurm
# 两个 audit array task 都 PASS 后：
python tools/build_natural_static_v3_manifest.py \
  --root-a-build outputs/natural/bundles/v3/build_report_root-a_v3.json \
  --root-a-audit manifests/verification/natural_bundle/natural_static_v3_union_audit_root-a.json \
  --root-a-preflight manifests/verification/natural_bundle/natural_static_v3_preflight_root-a.json \
  --root-b-build outputs/natural/bundles/v3/build_report_root-b_v3.json \
  --root-b-audit manifests/verification/natural_bundle/natural_static_v3_union_audit_root-b.json \
  --root-b-preflight manifests/verification/natural_bundle/natural_static_v3_preflight_root-b.json \
  --output manifests/verification/natural_bundle/natural_static_root_ab_bundles_v3.json
```
