# Yan et al. (2022) 取水量数据：能否替代 ISIMIP，以及作为交叉校验的用法

> 日期：2026-08-17
> 结论：**不能替代 ISIMIP**（无部门拆分、无未来情景、与 ISIMIP 不独立）；
> 但可作为**国家级总取水量的量级与趋势交叉校验**，用户已确认仅按此定位使用。

---

## 1. 数据身份与本地副本

同一数据集与人口 proxy 同源：
Yan, D., Zhang, X., Qin, T. et al. (2022), *Scientific Data* 9, 640，
doi:[10.1038/s41597-022-01760-1](https://doi.org/10.1038/s41597-022-01760-1)，
figshare doi:[10.6084/m9.figshare.19387406](https://doi.org/10.6084/m9.figshare.19387406) (v2)。

figshare 上共 9 个文件，本次**只取交叉校验必需的三个**（未下载 902 MB 的格点取水量）：

| 文件 | 大小 | 内容 |
|---|---|---|
| `Country_W_Data.zip` | 7.8 MB | **198 个国家的年度取水量重建表** |
| `Data_W_Sources.xlsx` | 24 KB | 各国取水量的数据来源清单 |
| `Data_P_Sources.xlsx` | 34 KB | 各国人口数据来源清单 |

本地：`data/raw/water_use/yan2022/`（含 SHA256）。
整理产物：`yan2022_country_total_withdrawal.parquet`（197 国 × 1960–2020，12,014 条）。

---

## 2. 变量实况

每个国家一个 xlsx，列为：
`year | World Bank | UN data | FAO | Government | Merged data | Population |
Revised water withdrawal of per capita | Adjusted growth rate | Adjustment coefficient |
Total water withdrawal based on population | std | + | -`

即：**以国家统计为锚、用人均取水量 × 人口重建的年度序列**，并给出不确定度带。

### 单位

原始数值为 **10⁴ m³（万立方米）**，中文数据集常用单位。换算后：

| 年份 | 全球总取水（km³/yr） | 文献参考 |
|---|---|---|
| 1960 | 1,974 | ~1,400–1,900 |
| 1980 | 3,177 | — |
| 2000 | 3,740 | ~3,800 |
| 2010 | **4,111** | **~3,900–4,000** |
| 2020 | 4,248 | ~4,000 |

2010 年前六国（km³/yr）：India 663、China 602、United States 490、
Indonesia 315、Pakistan 186、Japan 117。
参考值 India ~760、China ~600、USA ~480 —— **量级与排序均合理**。

### 数据来源构成（198 国）

| 来源 | 国家数 |
|---|---|
| FAO（AQUASTAT） | 118 |
| **「——」（无来源）** | **57** |
| UNdata | 25 + 5 |
| EUROSTAT | 22 + 5 |
| USGS | 3 |
| 政府统计 / 南非统计局 | 3 |

---

## 3. 为什么不能替代 ISIMIP

1. **只有总取水量，没有部门拆分。**
   VIC 需要 `MUN` / `MAN` / `LIV` 三个独立 sector 的 demand、gwfrac、consumption fraction。
   Yan 的产品无法提供其中任何一个的分项。
2. **没有未来情景。** 覆盖 1960–2020，SSP1-2.6 / SSP3-7.0 无对应数据。
3. **与 ISIMIP 不独立。** 118 个国家取自 FAO AQUASTAT，而 AQUASTAT 同样是
   ISIMIP water demand 模型（H08 / PCR-GLOBWB / WaterGAP）的率定与约束来源。
   两者共享上游统计，不构成真正独立的验证。
4. **57 个国家没有任何来源标注**，其数值完全由人均法重建，
   这些国家的值不宜用作校验基准。

---

## 4. 可行的交叉校验用法

**用途**：国家级与全球级**总取水量**的量级与趋势核对。

**做法**：待 domestic、industrial、irrigation 三个分项都建成后，
按国家求和与 Yan 的 `Total water withdrawal based on population` 比较，
并用其 `std` / `+` / `-` 列作为可接受区间。

**限制条件**：

- 必须**三个部门齐备**才能比。灌溉约占全球总取水的 70%，
  目前本地只有 ISIMIP 的 `domww` 与 `indww`；灌溉在 VIC 中是在线计算的，
  若要做总量比对需另取 ISIMIP 的灌溉取水量（`pirrww`/`airrww`）。
- **57 个无来源国家应排除**或单独标注。
- 差异不能直接判定谁对谁错，只能作为量级合理性与趋势一致性的提示。

---

## 5. 结论

- Yan et al. (2022) 的取水量部分**登记为交叉校验数据源，不进入生产链**。
- domestic / industrial 的正式数据源仍为 **ISIMIP3a `histsoc`（1979–2021）
  + ISIMIP3b SSP（2022–2100）**，与已冻结的决策一致。
- 同一数据集的**人口部分**继续作为降尺度 proxy 使用
  （见 `docs/WaterUse_人口proxy溯源.md`）。
