# Pumping capacity 审计：来源、单位、消费方与三套产品的关系

> 日期：2026-08-17（2026-08-17 晚按用户口述历史与数值核验修订）
> 结论先行：
> 1. `pumping_capacity` 变量**既不被 VIC 读取，也不被 MODFLOW 侧读取**；
>    MODFLOW 读的是另一套独立文件。
> 2. **最终正式使用的产品是
>    `/lustre/backup/WUR/ESG/marin052/pumpingCapacity/fixed/output/pumpingCapacity_1979-2100_ssp{126,370}.nc`**
>    （用户确认）。单位 `m3 day-1`，月度，1979–2100，1464 步。
> 3. 该产品的**区域总量守恒已数值验证通过**（见 §2.4）。

---

## 0. 方法沿革（用户口述，2026-08-17）

1. 最初直接把 **national/regional 级** pumping capacity 均摊到该国/该区的所有格点；
2. 结果 MODFLOW 里**大部分地区的 groundwater demand 都被 cap 掉**，约束过强；
3. 于是改为**按需求动态分配**：保持 national/regional 总量不变，
   需求大的格点分到更多 capacity；
4. 并对格点年需求做 **p95 截断**，防止极端离群格点主导分母。

这段沿革解释了 `static/` → `dynamic/` → `fixed/` 三个目录的关系，
也修正了本文早期把 `dynamic/` 定性为「反馈环、不可用于验证」的过度判断——
它是**固定区域总量内的空间再分配**，不是让总量随模拟结果膨胀。

---

## 1. 谁真正消费 pumping capacity

### 1.1 VIC：完全不读

`vic_coupled/VIC`、`VIC-WUR-GWM`、`Indus_coupling_handout/VIC-WUR-GWM`、
`dropp001/VIC` 四棵源码树全文 grep `pumping` —— **零命中**。

### 1.2 MODFLOW 侧：读独立的年度文件，不读参数文件里的变量

`marin052/vic_global/historic_ssp370_humanimpacted/mf_input/scripts/vic_processing.sh`：

```bash
:150-156   PUMPLIST 由 ${PUMPDIR}/pumpingCapacity_${YEAR}.nc 逐年拼成，mergetime 成年度序列
:158-167   把每个年度值重复 12 次展开成月度（settaxis ...,1mon）
:171       cdo -O setrtoc,-1,0,0 -min <groundwaterAbstractions_m3_day_raw> <pumpingCapacity>
:176       ncatted 把 abstractions 的 units 设为 "m3/day"
```

即：**capped = max(0, min(未受限地下水抽取, pumping capacity))，两者都以 `m3 day-1` 参与运算。**
这直接证实了用户给定的单位要求。

> ⇒ `waterUseParameters_historic.nc` / `_future.nc` 里的 `pumping_capacity` 变量
> **是死变量**：VIC 不读，MODFLOW 也不读（MODFLOW 读的是
> `pumpingCapacity/*/output/pumpingCapacity_YYYY.nc`）。
> 它以 float32 全网格形式存在于两个 1.9 GB 文件中，且单位被错标为 `mm day-1`。
> **新产品不应再把它塞进 VIC 参数文件。**

---

## 2. 三套产品的来源与关系

### 2.1 `static/`（唯一有完整上游链的一套）

`generatePumpingCapacity_v2.sh`：

1. 原始数据 `input/regional_abstraction_limit.nc`
   —— FPU（Food Producing Unit）分辨率，单位 **bcm/yr**，56 个时间步（1960–2015）。
   全局属性自述：*"Compiled from IGRAC and IWMI-IMPACT data; and
   interpolated/extrapolated based on the population data of GPWv3.
   Note that the resolution is 'fpu' and the unit is in bcm/year"*，
   institution 为 Utrecht University。属 PCR-GLOBWB 系列（Wada et al.）。
2. `remapnn` 把 `region_ids_masked` 最近邻映射到 5′（分类量用最近邻，正确）。
3. Python 计算 `area_fraction_per_basin_5arcmin`：每个 5′ 陆地格点在其 FPU 区内的面积占比
   （区内求和为 1）。
4. `remapcon` 把 limit 映射到 5′（各子格点继承区值），再 `-mul` 面积占比
   ⇒ **区总量守恒的降尺度**，与 domestic 用人口 proxy 的做法同构。
5. `-mulc,1e9`（bcm→m³）、`-divdpy`（/yr→/day）、`-ifthen landmask`
   ⇒ **m³/day per cell**，`ncatted` 标注 `"cubic meters per day"`。**此处单位正确。**

> 单位错标发生在下游：`waterUseParameters/scripts/updateWaterUseParameters.sh`
> 把它改标成 `mm day-1` 而未做任何换算。

**已知问题**
- `remapnn`（region id）与 `remapcon`（limit 值）在区边界不一致，会造成边界处小量泄漏。
- 原始数据只到 2015；1960 前与 2015 后如何外推未在脚本中体现。
- FPU 分辨率（约百余个区）本身极粗，5′ 的空间结构完全来自面积占比，不含水文学信息。

### 2.2 `fixed/`（最终采用；算法作者为 datad002 同事）

`fixedPumpingCapacity.sh` 的全部内容是对**别人的文件**做标量缩放：

```bash
cp /lustre/nobackup/WUR/ESG/datad002/WWFpumpcapfix/output/WWF/${scenario}/\
   pumpingCapacity_1979-2100_${scenario}_80percent.nc   WWF/${scenario}/...
cdo mulc,0.25 ...80percent... -> 20percent
cdo mulc,0.50 ...80percent... -> 40percent
cdo mulc,0.75 ...80percent... -> 60percent
cdo mulc,1.25 ...80percent... -> pumpingCapacity_1979-2100_${scenario}.nc   # 「100%」
```

- 源文件属 `datad002`，单个 **42.5 GB**（ssp370）。
- Marin 目录中的「100%」产品 = 80% 文件 × 1.25。由于 `0.8 × 1.25 = 1.0`
  且 0.8 是在生成公式内部显式乘上的（见 §2.6），这个往返是**设计上精确的**。
- ⇒ lineage 为 **datad002 → Marin**。算法实现见 §2.6（已于 2026-08-17 经用户授权读取）。

### 2.6 datad002 的分配算法（provenance 已补完）

源码：`/lustre/nobackup/WUR/ESG/datad002/WWFpumpcapfix/`
`prepDynamicPumpingCapacity_fixed.sh`（权重预计算）与
`generateDynamicPumpingCapacity_fixed.sh`（逐年逐月组装）。
两个脚本内有作者写的完整自述，以下为其原文要点。

**原始意图（Marin 的公式）**

```
cap = (cell_monthly / region_annual_demand) × aquifer_total × 0.8 / dpm
```

同时给出空间加权（需求大的格点分到更多，等价于「打了更多井」）、
季节加权（灌溉月 cap 更高）与守恒（全部格点全部月份求和 = aquifer_total × 0.8）。

**缺陷**：`region_annual_demand` 取的是 IGRAC 区内所有格点年需求的**原始求和**。
极少数离群格点（**单格最大 3e+11 m³/day，物理上不可能**）把该和抬到约 6.6e12，
使正常的 High Plains 格点分到的比例只有 **~0.004%** ——
这正是「大部分地区 groundwater demand 被 cap 掉」的直接成因。

**修正**：先在每个 IGRAC 区内把各格点年需求**截断到该区的第 95 百分位**，
再求和得到稳健的区总量；据此预计算逐格点逐年权重

```
weight         = clipped_annual / (uncapped_annual × robust_basin_total)
fraction_month = weight × cell_monthly_demand
```

- 正常格点（`clipped == uncapped`）：`fraction_month = cell_monthly / robust_basin_total`
  —— 即 Marin 的原公式，只是换了个干净的分母；
- 离群格点：比例被按 `p95 / outlier_value < 1` 压低。

**守恒（作者给出的推导，精确成立）**

```
Σ_cells Σ_months (fraction × cap × 0.8)
  = cap × 0.8 × Σ_cells(weight × annual)
  = cap × 0.8 × Σ_cells(clipped / robust_basin)
  = cap × 0.8            （因为按定义 Σ_cells(clipped) = robust_basin）
```

§2.4 的独立数值核验（318 个区，比值在所有分位上恒为 1.014）与该推导一致。

**其他实现事实**

- 输入的 aquifer cap 由 `regional_abstraction_limit.nc` `remapcon` 到 5′，
  每个格点存的是**其所属 IGRAC 区的总量**（`aggregatedPumpingCapacity.nc`，m³/yr）。
- **2016–2100 的 aquifer cap 固定在 2015 年水平**
  （`generateDynamicPumpingCapacity_fixed.sh`：*"cap is fixed at 2015 level"*）。
  这就是「future 使用固定 2015 pumping capacity」的确切出处。
- 需求驱动来自
  `marin052/vic_global/historic_ssp{126,370}_humanimpacted/mf_input/output/groundwaterAbstractions_m3_day_1979-2100_uncapped.nc`。
- `/dpm` 把月总量转成日均率，故最终单位为 **m³/day**。

### 2.3 `dynamic/`（按需求做区内再分配）

`prepDynamicPumpingCapacity.sh`：

1. 取**本次 VIC/MODFLOW 运行自己产生的**
   `mf_input/output/groundwaterAbstractions_m3_day_1979-2100_uncapped.nc`；
2. `cdo yearsum` 聚合成年总量；
3. 按 `region_ids_5arcmin` 分区求和，得到每区每年的地下水需求；
4. 据此调整 pumping capacity。

> 用模拟出的**未受限**需求作为**区内空间分配权重**，区域总量仍锁定在
> `regional_abstraction_limit.nc` 给出的值。这不是让总量随模拟结果膨胀，
> 而是解决「均摊导致处处被 cap」的问题（见 §0）。
>
> 最终产品变量的 `description` 属性明确写明：
> *"Clips cell annual demand at p95 per IGRAC region before computing basin total,
> preventing extreme outlier cells from dominating the denominator."*
> —— 与用户口述的 p95 截断一致。
>
> 仍需在文档中注明：capacity 的**空间分布**依赖于一次特定的模拟，
> 因此不宜用它去验证同一次模拟的地下水空间格局。区域总量则是外生的，不受此限。

### 2.4 数值核验：区域总量守恒（通过）

以 2000 年、SSP3-7.0 为例，把最终产品的 12 个月平均（m³/day per cell）
按 `region_ids_5arcmin` 分区求和换算成 bcm/yr，与
`regional_abstraction_limit.nc` 的区值比较：

| 指标 | 结果 |
|---|---|
| 参与比较的 IGRAC 区数 | **318** |
| 产品 / 参考 比值 | p05 = p25 = **中位 1.014** = p75 = p95 |
| 全球合计 | 参考 1,171.9 bcm/yr，产品 1,185.9 bcm/yr，比值 **1.012** |

比值在所有分位上**完全一致（1.014）**，说明分配方法确实严格保持了区域总量，
只带一个均匀的约 1.4% 偏移（来源待查，疑似月均/闰年或掩膜差异）。
**用户描述的方法得到数值证实。**

### 2.5 `fixed/` 与 `dynamic/` 并非简单缩放关系

同一时间步（2000 年 7 月，SSP3-7.0）逐格点比较：

| 指标 | 结果 |
|---|---|
| 两者都有效的格点 | 846,267（`fixed` 有效格点 2,188,551，`dynamic` 少得多） |
| `fixed / dynamic` 比值 | min 0.0034，中位 **2.75**，max 1478 |
| 全球合计比值 | 1.189 |

⇒ `fixed/output` **不是** `dynamic/output` 的标量缩放，两者是实质不同的场。
`fixedPumpingCapacity.sh` 显示 `fixed/output` 的直接来源是
`datad002/WWFpumpcapfix/output/WWF/${scenario}/..._80percent.nc` 再 `×1.25`。
文件大小也印证：`dynamic/output` 为 85 GB（double），
`fixed/output` 与 datad002 源文件同为 42.5 GB（float32）。

> **因此：最终正式产品无法在 `marin052` 内部复现**，
> 其算法实现位于 `datad002/WWFpumpcapfix`。这是当前最大的 provenance 缺口。

---

## 3. 实际运行到底用了哪一套：尚未确定

`mf_input/scripts/` 下存在至少三个互相竞争的变体：

| 脚本 | PUMPDIR |
|---|---|
| `vic_processing.sh` | `.../pumpingCapacity/output` —— **该目录不存在**（已被重组为 static/fixed/dynamic），脚本按现状无法运行 |
| `vic_processing_dynamicpumping.sh` | `.../pumpingCapacity/dynamic/output/pumpingCapacity_1979-2100_ssp370.nc` |
| `vic_processing_WWF.sh` | `.../pumpingCapacity/dynamic/output/WWF/ssp370/..._${scenario}percent.nc` |

⇒ **待办**：比对 `mf_input/output/groundwaterAbstractions_m3_day_1979-2100.nc` 的
mtime 与各脚本 log，确定哪一套真正进入了已完成的运行。

---

## 4. 对新生产线的结论

1. **不把 `pumping_capacity` 放进 VIC water-use 参数文件**（已在
   `outputs/water_use/receiving_network/v1.0.0_20260817/` 中执行）。
2. pumping capacity 作为**独立的 MODFLOW 输入产品**发布，单位固定 `m3 day-1`，
   逐年一个文件，命名与时间轴遵循
   `docs/WaterUse_forcing时间接口源码契约.md` 的规则。
3. 主线复刻 `static/` 的算法（FPU bcm/yr → 面积占比降尺度 → m³/day），
   但需先解决：原始数据是否有 2015 之后的版本、外推方法、区边界 remap 不一致。
4. `fixed/output` 是用户确认的最终产品，**直接沿用，不重建**。
   区域总量守恒、单位、时间轴均已核验通过；算法 provenance 已补完（§2.6）。
   **必须在验收文档与 known limitations 中明确写明：该产品不是本项目重建的，
   分配算法由 `datad002` 的同事设计与实现，本项目只做重新打包与校验。**
5. `dynamic/` 保留为中间产物与方法参考。
6. 单位错标（`mm day-1`）只发生在 `waterUseParameters` 的组装步骤，
   `fixed/output` 自身标注的 `"cubic meters per day"` 是正确的。

## 5. 已决（2026-08-17）

- 用户已授权读取 `datad002/WWFpumpcapfix`，provenance 已补完（§2.6）。
- **pumping capacity 直接沿用 datad002 这一套，不在本项目重建。**
- 本项目只做：重新打包（补 CF 时间属性、压缩、chunking）、
  校验（区域总量守恒、单位、时间轴、掩膜）、发布 manifest 与 checksum，
  **不改动任何数值**。
- 所有相关文档必须显式声明：**这不是我们自己重建的产品**。

## 6. 仍待跟进

- 均匀 1.4% 偏移的确切来源（疑似月度聚合口径或掩膜差异），不影响结论但应查清。
- `mf_input/scripts/` 三个竞争变体中，哪一套真正进入了已完成的运行。
- `regional_abstraction_limit.nc` 原始数据只到 2015，未来期沿用 2015 水平是既定事实，
  需在 known limitations 中写明。
