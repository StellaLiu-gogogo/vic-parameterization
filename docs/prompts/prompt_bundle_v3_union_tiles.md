# 任务：Natural static bundle v3 —— 按 dynamic Cv 并集分配植被瓦片

## 0. 一句话

现有 bundle（v2）按**单一静态 Cv** 分配植被瓦片，导致 **dynamic Cv 路线（NAT-PCV）
一启动就被 VIC 直接终止**。需要产出 **v3**：瓦片分配改为 **static ∪ dynamic(2003–2022)
各年的并集**，其余科学数值一律不变。

## 1. 问题是什么（已实测，不是推测）

Gate E5b（全球 dynamic Cv）在部署前做了离线兼容性检查，结论是**必然失败**：

| 年份 | `dynCv>0` 但 `staticCv==0` 的格点数 |
|---|---|
| 2003 | **187,133**（最差） |
| 2009 | 74,046（最好） |
| 2022 | 109,737 |

20 年**每一年都有**，占全球 active 格点（2,188,551）的 **3.4%–8.6%**。

检查脚本（Snellius）：`/projects/0/prjs2087/vic/scripts/check_dyncv_compat.py`
输出：`/scratch-shared/sliu/e5/dyncv_check.log`

### 1.1 VIC 为什么会终止

`vic/plugins/landuse/src/lu_force.c:80-88`：

```c
vidx = veg_con_map[i].vidx[j];
if (vidx != NODATA_VEG) {
    lu_force[i].Cv[vidx] = dvar[i];
    lu_force[i].veg_class[vidx] = j;
}
else if (dvar[i] > 0) {
    log_err("Vegetation class %zu is not allocated, "
            "but Cv forcing > 0 [%.4f] for cell %zu", j, dvar[i], i);
}
```

即：**dynamic Cv forcing 在某格点某类给出 >0，但该格点没有为该类分配瓦片 → `log_err` 终止运行。**

### 1.2 这条 log_err 不能删（已审源码确认）

它守护的是一个**静默错误**，不是洁癖检查。VIC 的植被瓦片在初始化时**静态分配**
（`veg_con_map[i].vidx[]`），所有状态量（土壤水、雪、能量、碳）按瓦片槽位存储，
数组长度固定为 `nv_active`。若放宽该检查，`lu_apply()`（`vic/plugins/landuse/src/lu_apply.c`）
会发生三件事：

1. **面积凭空消失**：`Cv_sum` 只对已分配槽位累加，未分配类的 Cv 根本进不了账。
2. **归一化把错误抹平**：`veg_con[iCell][iVeg].Cv = lu_force[iCell].Cv[iVeg] / Cv_sum`
   会把其余各类**按比例放大**填满 1.0。"某格点新出现 20% 森林"不会报错，
   而是被静默摊派给其他类。
3. **守恒检查失效**：`lu_apply` 之后的 `calculate_total_water/carbon/energy`
   before/after 校验同样只在已分配槽位上做，丢失的面积**从未进入账本**，
   于是守恒校验会"通过"，而 Cv 场已经错了。

**结论：删掉它错误不会消失，只会从"明确终止"变成"静默的面积重分配 + 看似守恒的错误结果"。**
对 41 年生产运行，后者危险得多。**因此修复必须在参数侧（bundle），不改 VIC 源码。**

## 2. 基于哪个文件生成 v3

**基线（唯一输入，逐值继承）**：

```
/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/bundles/v2/
    vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v2.nc
```
（2026-08-18，2,057,397,082 字节，md5 `d8265bb0b6425134eb17dc875c2f4664`；
Snellius 上同名文件已同步且 md5 一致。）

**并集来源（决定哪些 (cell, class) 需要新增槽位）**：

```
/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/cv/
    MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc
```
维度 `(year=20, veg_class=14, lat=1680, lon=4320)`，变量 `Cv`。
（Snellius 副本：`/projects/0/prjs2087/vic/data/forcing/cv_annual/` 同名文件。）

**域**：`vic_global_5min_domain_nogl.nc`（2,188,551 active cells）。

**为什么以 v2 而不是 v1 为基线**：v1 在 inactive 格点把 `overstory` 写成普通数值
`−15.0` 且无任何 fill 标记，`avg_T` 缺 `_FillValue`（只有畸形属性 `eulaVlliF_`），
`Cv` 无 `_FillValue`。v2 已修正这些 mask/metadata 问题，且**活跃格点科学值与 v1
逐值相同（max|v1−v2| = 0）**。已核实，见 `docs/Natural_E4a全球稳定性与输出成本.md` §4.4。

## 3. 要做什么

对每个 active 格点，令
`need(cell) = { class : 任一年 dynamic_Cv[year, class, cell] > 0 }`，
`have(cell) = { class : v2 的 Cv[class, cell] > 0 }`。
对 `class ∈ need \ have` 的 (cell, class)，**新增瓦片槽位**。

### 3.1 关键源码约束（务必遵守，均已核实）

`vic/drivers/shared_image/src/vic_init.c`：

- **瓦片分配条件是 `Cv[j] > 0` 严格大于零**（`:1153`）。
  → **给并集类写 `Cv = 0` 无效，不会分配槽位。必须写一个极小正值。**
- **`Nveg` 校验**（`:1186-1196`）：
  `Nveg <= count(Cv>0) <= Nveg + Nbare`，越界即 `log_err`。
  → 新增槽位后 **必须同步更新 `Nveg`**。
  （注意：`Nveg` 不必等于 `count(Cv>0)`；`vic_alloc.c` 分配 `nveg + Nbare`。
  这条规则曾被写错过两次，见 `vic_infra/runs/2026-08.md` 2026-08-13 条目。）
- `Cv` 在活跃格点必须**和为 1**（容差 `AREA_SUM_ERROR_THRESH`）。
  → 新增极小正值后**必须重新归一化**该格点的 Cv。

### 3.2 建议做法（最终数值由你判断）

1. 新增类的 Cv 初值取一个**既能触发分配、又对静态运行影响可忽略**的极小正值。
   建议 `1e-6`（远小于 dynamic Cv 产品自身的 `cv_gt_0p001` 阈值 1e-3，
   因此不会与真实覆盖混淆）。**请在文档中写明所选值与理由。**
2. 该格点全部 Cv 重新归一化到和为 1。
3. 同步更新 `Nveg`。
4. **为新增瓦片补齐所有按 veg_class 索引的植被字段**，否则 VIC 会读到 fill：
   `LAI`、`albedo`、`fcanopy`、`veg_rough`、`displacement`（均为
   `(veg_class, month, lat, lon)`）、`root_fract`、`root_depth`
   （`(veg_class, root_zone, lat, lon)`）、`overstory`、`rarc`、`rmin`、`RGL`、
   `rad_atten`、`wind_atten`、`trunk_ratio`、`wind_h`、`Wcr_FRACT`、`Wpwp_FRACT`、
   `Wfc_FRACT` 等。**请以 v2 文件的实际变量清单为准，逐一检查，不要凭这里的列表。**
   取值应与该类在**其他格点**的取法保持同一来源（vegetation library / 既有产品），
   不要凭空造值。`root_fract` 每个植被瓦片需和为 1（裸地类按设计和为 0）。
   `fcanopy` 注意下限见 §3.3。
5. **不得改动任何既有 (cell, class) 的科学值**、soil 字段、root 参数、snow band、
   `elev`、坐标。v3 与 v2 的差异必须**仅限于**新增槽位及其连带的
   Cv 归一化与 `Nveg`。

### 3.3 fcanopy 下限（已踩过的坑，务必照做）

`MIN_FCANOPY = 0.0001` 定义在 `vic/vic_run/include/vic_def.h:74`，是 **double**；
而 `vic_force.c:597` 用**严格 `<`** 比较。float32 的 `1e-4` 实际是
`9.9999997e-05`，**严格小于**该阈值 → 每次读取都触发钳制告警。
在 `FCAN_SRC=FROM_VEGHIST` 时该告警**不去重**（条件为
`(current == 0) || (options.FCAN_SRC == FROM_VEGHIST)`），会**每步每格点每瓦片各报一条**
——Gate E5a 首跑因此在 25 分钟内产生 **5,900 万条 WARN、8.6 GB 日志**而被迫中止。

**因此 v3 的 `fcanopy` 下限必须取 `1.001e-4`**（float32 往返后严格大于阈值），
不是 `1e-4`，也不是 `0`。当前 Snellius 上在用的
`..._v2_fcanopyfloor.nc` 已按此处理，v3 应**直接内置该下限**，不再需要额外的 floor 步骤。

## 4. 验收标准

必须逐条给出证据：

1. **兼容性归零**：用 `check_dyncv_compat.py` 的同一判据重跑，
   **20 年全部为 0**（当前最差 187,133）。
2. **不回归**：v3 与 v2 在**所有既有 (cell, class)** 上，
   除"因新增槽位而必然发生的 Cv 归一化"外，科学值 max|diff| = 0。
   请明确报告归一化引入的 Cv 变化幅度（应为 ~1e-6 量级）。
3. **VIC 契约**：`Nveg <= count(Cv>0) <= Nveg + Nbare` 全域无违例；
   Cv 和为 1（1e-6 容差）无违例；每个植被瓦片 `root_fract` 和为 1（1e-5 容差）。
4. **无缺测**：所有 `Cv>0` 的瓦片上，全部植被字段有限（0 non-finite）。
5. **fcanopy 下限**：全域 `fcanopy` 最小值**严格大于** `1e-4`（预期 `1.001e-4`）。
6. 可复用现成检查：VIC 仓库的 `tests/preflight/check_parameter_bundle.py`。

## 5. 交付

1. `outputs/natural/bundles/v3/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc`
   （root-a 是否同步产出由你判断；目前 gate 链只用 root-b）
2. `manifests/verification/natural_bundle/` 下的 v3 manifest（与 v2 同风格，含上述全部检查项）
3. 一份文档写进 `vic_parameter/docs/`，与既有几份同风格，**明确区分"已确定/已排除/无法判定"**，
   并说明：并集规则、所选极小 Cv 值及理由、`Nveg` 处理、新增瓦片各字段的取值来源。
4. 生成脚本 + slurm 放在既有位置（`tools/` 或 `scripts/`、`slurm/`），可复现。

## 6. 不要做的事

- **不要改 VIC 源码**（尤其不要删/放宽 `lu_force.c` 的 `log_err`，理由见 §1.2）。
- **不要改动 v2 的既有科学值**、soil、root、snow band、`elev`。
- **不要覆盖 v1/v2**，v3 走新路径。
- 不要把 `Cv` 并集类写成 `0`（不会分配槽位，等于没做）。
- 不要用 `1e-4` 作为 fcanopy 下限（见 §3.3）。
- 不要顺手改 monthly veghist forcing 产品（那是另一个任务的已验收成果）。

## 7. 背景（为什么现在需要）

Gate 链现状（`vic_coupled` 侧，见 `vic_parameter/docs/Natural_E4a全球稳定性与输出成本.md`
与 `vic_infra/runs/2026-08.md`）：

- **E4b 已通过**：全球 1979 全年，legacy-fast + `FROZEN_SOIL FALSE` + `TFALLBACK TRUE`
  + 月/13 变量输出，0 ERROR、0 NaN、面积加权 |EE| 均值 0.0502。land-surface 生产配置已锁定。
- **E5a 已完成**：全球 1979 全年 + **月尺度植被 forcing**（`FROM_VEGHIST`），
  0 ERROR、221 条 WARN（全为 TFALLBACK）。
- **E5b（dynamic Cv）被本任务阻塞** —— 即 §1。

E5b 是带 routing 的全球 smoke（E6）之前的最后一道植被门槛。
