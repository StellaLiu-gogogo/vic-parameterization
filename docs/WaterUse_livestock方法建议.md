# Livestock water demand：背景、问题诊断与方法建议

> 日期：2026-08-14　　状态：**方案 B 已被证伪，需重新决策**
> 目的：为「是否沿用 Marin 现有 livestock 方法」提供决策所需的背景与推荐方案。

---

## 0. 更正（2026-08-14，必读）

用户已于 2026-08-14 批准 §2 的**方案 B**（ISIMIP WaterGAP2-2e `plivww`）。
该批准建立在我先前的一次网络检索结论之上，**该结论是错误的**。

直接查询 ISIMIP 官方 API 的核验结果：

| 变量 | ISIMIP3a + 3b 数据集数 |
|---|---|
| `pdomww` | 116 |
| `pmanww` | 116 |
| `pelecww` | 116 |
| `pirrww` | 116 |
| **`plivww`** | **0** |
| 关键词 `livestock` / `liv`（不限模型） | **0** |

> WaterGAP 2.2e 模型本身**确实包含 livestock 部门**
> （GMD 2024, doi:10.5194/gmd-17-8817-2024，五个用水部门：irrigation、domestic、
> thermal electricity、manufacturing、livestock），
> 但 **ISIMIP 的输出协议没有发布 livestock 变量**，任何模型都没有。
>
> ⇒ **方案 B 不可执行。** 推荐改为下面的**方案 C′**。

---

## 1. 现有方法到底在做什么（源码级拆解）

Marin 的 `calculateLivestockDemand.R`（historic 与 future 两版**逐行相同**）对
8 个畜种（buffalo, chicken, cattle, duck, goat, horse, pig, sheep）分别构造四张图：

```r
ct.s    <- (2.333 * 1e9 / cellStats(ct, sum) / 365) * ct    # service water
ct.mean <- (11.400 * 1e9 / cellStats(ct, sum) / 365) * ct   # drinking water
ct.min/ct.max <- 常数（温度敏感度，与 count 无关）
```

关键在归一化因子 `常数 × 1e9 / cellStats(count, sum)`：

> **全球总量 = 常数 × 1e9 / 365 m³/day，与畜群数量完全无关。**
> `count` 只决定空间分布形状，不决定总量。

硬编码常数（单位实为 km³/yr）：

| | Bf | Ch | Ct | Dk | Gt | Ho | Pg | Sh | 合计 |
|---|---|---|---|---|---|---|---|---|---|
| service | 2.333 | 0.046 | 2.333 | 0.046 | 4.163 | 2.333 | 4.163 | 4.163 | **19.58** |
| drinking | 1.360 | 0.930 | 11.400 | 0.930 | 0.770 | 11.400 | 0.690 | 1.110 | **28.59** |

设计总量 ≈ **48.2 km³/yr**，再由 `tas_monmax`（截断到 15–35 °C）在 25 °C 基准上下调整
drinking 部分。

### 由此产生的三个结构性后果

1. **没有年际变化**：historic 1979–2014 全球总量恒为 28.7 km³/yr（已数值验证）。
2. **没有情景响应**：SSP1-2.6 与 SSP3-7.0 的 livestock 总量差异只来自温度，
   不来自畜群或社会经济路径。
3. **空间分布冻结在 2015**：counts 来自 FAO GLW `5_*_2015_Da.tif` 单一年份，
   historic 1979 年与 future 2100 年用的是同一张 2015 年的畜群图。

### 另外两个实现缺陷

- **2014/2015 接缝跳变 1.97 倍**（28.7 → 56.5 km³/yr）。两版脚本算法相同，
  差异只能来自 count/mask/area 输入；而 future 版所需的
  `waterUseForcing/livestock/output/*_count.nc` **已不存在**
  ⇒ future livestock **不可复现**，无法定位跳变原因。
- `drink.map` 在畜种循环中**不重置**：在 `tas` 为缺测的格点上会残留上一个畜种的值，
  造成小范围重复计入（`calculateLivestockDemand.R` 畜种循环内 `sel` 未覆盖 NA 格点）。

### 量级参照

livestock 约 29–57 km³/yr，相当于 domestic（2014 约 500 km³/yr）的 **6–11%**，
全球总取水的约 1–2%。它不是主导项，但在畜牧密集且干旱的流域
（Sahel、印度西北、澳洲内陆、蒙古、美国 High Plains）可以是局地非灌溉需求的显著部分。

---

## 2. 可选方案

### 方案 A：维持现状（GLW 2015 静态 + 常数总量）

- 优点：零额外数据，代码已存在。
- 缺点：无年际/无情景/无法复现 future/接缝跳变。
- **评价：不推荐。** 即使接受「总量常数」的科学简化，接缝跳变与不可复现性也必须修掉。

### 方案 B（推荐）：ISIMIP WaterGAP2-2e `plivww` + GLW 空间降尺度

- **总量与时间**：使用 ISIMIP 的 WaterGAP2-2e 畜牧取水变量 **`plivww`**
  （potential livestock water withdrawal，0.5°，monthly）：
  - historic：ISIMIP3a `histsoc`，1901–2021；
  - future：ISIMIP3b `ssp126` / `ssp370`，2015–2100。
- **空间降尺度**：0.5° → 5′ 用 GLW4 2015 的 8 畜种加权密度作 proxy，
  与 domestic 用人口 proxy 的做法同构（remapcon 复制 + 权重和为 1 ⇒ 严格守恒）。
- **优点**：
  1. 与已在用的 industrial 拆分数据 (`pmanww` / `pelecww`) **同一数据族、同一版本、同一 DOI**；
  2. 有真实年际变化与 SSP 响应；
  3. historic 与 future 方法完全一致 ⇒ **接缝跳变自然消失**（与已确定的
     「1979–2021 用 histsoc、2022 起接 SSP」决策天然吻合）；
  4. WaterGAP 的畜牧需求本身基于国家畜群统计 + 单头需水量，已同行评议；
  5. 完整 provenance，可复现。
- **缺点**：livestock 总量变成 WaterGAP 单模型结果（domestic/industrial 用的是多模型平均）；
  需要新下载约 2 个 sector × 3 个实验的 0.5° monthly 文件（数据量很小）。
- **风险**：需确认 ISIMIP3a/3b 的 `plivww` 对 WaterGAP2-2e 确实全部可得；
  若某个实验缺失，退回方案 C。

### 方案 C（备选）：FAOSTAT 国家畜群 + 单头需水系数 + GLW 空间形状

- 总量 = Σ(国家畜群数 × 单头需水系数)，畜群数用 FAOSTAT 年度国家统计（1961– ）；
- 空间：GLW4 2015 密度在国家内归一化。
- 优点：总量有权威统计支撑，年际变化真实。
- 缺点：**未来期没有权威畜群预估**（需自造 SSP 假设）；单头系数需自行选定文献值，
  与现有 8 个 service/drinking 常数的来源无法对齐；工作量明显大于方案 B。

### 方案 D：GLW 多期（GLW2 2006 / GLW3 2010 / GLW4 2015）做时间插值

- **不推荐单独使用**。GLW 各版本的建模方法与输入统计不同，
  版本间差异不能解释为真实畜群变化；用它做时间序列会引入方法性伪趋势。
  GLW 多期只适合作为**空间 proxy 的敏感性检验**。

---

### 方案 C′（现推荐）：FAOSTAT 国家畜群 + 单头系数 + GLW4 空间形状 + SSP 畜牧产量缩放

这是方案 C 的完整化版本，补上了原方案 C 缺失的未来期驱动。

- **历史期总量（1961–2021）**：FAOSTAT `Crops and livestock products / Live animals`
  的国家年度存栏数，8 个畜种（cattle, buffaloes, sheep, goats, pigs, horses,
  chickens, ducks），乘以文献单头需水系数（drinking + service，随温度调节）。
- **未来期总量（2022–2100）**：用 SSP 数据库（IIASA）中
  `Agricultural Production|Livestock` 的 SSP1 / SSP3 区域产量指数，
  对 2021 年国家存栏做缩放。历史与未来使用**同一套单头系数与同一空间 proxy**，
  接缝处只有驱动数据换手，不换算法 ⇒ 不会出现 Marin 那样的 1.97 倍跳变。
- **空间降尺度**：GLW4 2015 的 8 畜种密度，在**国家内部**归一化，
  保证国家总量守恒（与 domestic 用人口 proxy 同构）。
- **温度调节**：保留（与 legacy 同源），但需补上文献依据；
  且必须修掉 legacy 里 `drink.map` 在畜种循环中不重置的残留 bug。

**优点**：总量有权威统计支撑、有真实年际变化、有情景响应、historic/future 方法一致、
provenance 完整可复现。
**缺点**：单头系数需自行选定并写明文献；SSP 畜牧产量→存栏数的换算是一个额外假设，
必须在 known limitations 中明写。
**工作量**：明显大于方案 B，需新增 FAOSTAT 与 SSP 数据库两个 raw 数据源。

### 方案 F（最小修补，保底）

保留 legacy 的「常数总量 + GLW4 2015 静态分布」设计，但：
(a) historic 与 future 统一用**同一份** count 输入与同一脚本 ⇒ 消除 1.97 倍跳变；
(b) 修掉 `drink.map` 残留 bug；(c) 在 known limitations 明写
「livestock 全球总量为规定常数，不随时间与情景变化」。

**优点**：一天内可完成，风险最低。
**缺点**：仍然没有年际变化与情景响应。
考虑到 livestock 只占全球取水约 1–2%，这在科学上是可接受的简化。

---

## 3. 推荐

> **推荐方案 C′**；若希望优先控制工期与风险，**方案 F** 是可接受的保底选项。
> 两者都必须消除 2014/2015（新口径下为 2021/2022）接缝跳变。

配套要求（无论选哪个方案）：

1. 必须消除 2014/2015（新方案下为 2021/2022）接缝跳变，并在 QA 中给出接缝前后
   全球/重点流域的时间序列放大图。
2. GLW4 2015 作为空间 proxy 时必须做守恒验证（0.5° 单元内 5′ 求和 == 原值）。
3. 保留 sector-specific diagnostic：livestock demand、gwfrac、consumption fraction
   各自独立成品，不只交合并结果。
4. 温度调节项若保留，需明确其文献依据；若用方案 B 则 WaterGAP 内部已含气候依赖，
   **不应再叠加一次温度调节**（否则重复计入）。
5. 若最终仍决定采用「常数总量」，必须在 known limitations 中明确写明
   「livestock 全球总量为规定值，不随时间与情景变化」。

---

## 4. 需要用户回答的一句话

> livestock 是否改用 **方案 B（ISIMIP WaterGAP2-2e `plivww` + GLW4 空间降尺度）**？

（若同意，我会先只读核查 ISIMIP 仓库中 `plivww` 对 `histsoc` / `ssp126` / `ssp370`
的可得性与 DOI，再提交下载与生产设计。）


---

## 6. 方案 C′ 的落地状态（2026-08-17）

### 6.1 历史期驱动：FAOSTAT —— 已完成

- 数据：FAOSTAT bulk `QCL`（Production: Crops and livestock products，normalized），
  `Stocks` 元素，8 畜种，**207 国、1961–2024、73,471 条**。
- 存放：`data/raw/water_use/faostat/`，含 zip SHA256 与
  `manifest_faostat_livestock.json`。
- 代码：`src/vic_parameter/wateruse_livestock.py`，测试 `tests/test_wateruse_livestock.py`（11 项）。

**两个必须处理的坑（均已编码 + 测试覆盖）**

1. **单位混用**：鸡、鸭为 `1000 An`，其余六种为 `An`。
2. **聚合区重复计数**：Area Code **351「China」包含 41「China, mainland」**
   及台湾、港澳。不剔除时 2015 年全球猪存栏为 14.71 亿，比 FAO 公开值高约 50%；
   剔除后为 **9.94 亿**。

**验证**：2015 年全球总量（百万头）牛 1451、猪 994、绵羊 1186、山羊 982、
水牛 200、马 55、鸡 21,887、鸭 1096 —— 与 FAO 公开数字一致。

`interpolate_and_extend()` 只做内部线性插值与边缘保持，
**显式拒绝线性外推**（传 `method="linear"` 抛异常），符合「未经确认不得外推」的约束。

### 6.2 未来期驱动：SSP 畜牧产量 —— 不可得

- 旧版 **SSP Database v2.0（2018）** 含 `Agricultural Production|Livestock`
  （IMAGE / MAgPIE / GCAM / AIM 输出），但其公开 bulk 下载地址现已 301 重定向到新门户。
- **现任门户（SSP v3, 2024）以 ScenarioMIP 核心变量为主（人口、GDP、城市化、排放、能源），
  用户登录后确认其中没有 livestock 数据。**
- 匿名 API 路径全部不可用（`ssp.ece.iiasa.ac.at/api/v1/*` 只返回 `heartbeat` 健康检查桩）。

### 6.3 建议：v1 采用「保持 2021 年存栏」

理由：

1. 方案 C′ 相对 legacy 的科学增益，几乎全部来自
   **(a) 真实国家存栏驱动总量、(b) 真实年际变化、(c) 接缝两侧同一套方法**——
   这三点**仅靠 FAOSTAT 即可在 1961–2021 全部实现**。
2. **第一套正式 historical human-impact run 为 1979 年起**，
   该时段完全被 FAOSTAT 覆盖，不依赖 SSP。
3. SSP 缩放只为未来期一个占全球取水 **1–2%** 的分项增加情景差异。
4. 若保留温度调节项，未来期 livestock 仍随气候变化，只是不随社会经济路径变化。

**必须写入 known limitations**：
「2022–2100 的畜群存栏保持 2021 年水平，livestock 需求在未来期不含社会经济路径差异；
SSP1-2.6 与 SSP3-7.0 之间的 livestock 差异仅来自气温。」

### 6.4 备选（需用户另行签字）

用门户中**确实存在**的 SSP 人口与人均 GDP，按文献中的饱和型肉类消费—收入关系
（如 Bodirsky et al. 2015）构造缩放因子。这是**引入一个新模型假设**，
不属于「复刻已有方法」，需单独立项与审阅，不在 v1 范围内。


---

## 7. legacy 常数的出处已追到（2026-08-17）

### 7.1 原始实现是 Droppers 的，不是 Marin 的

`/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Generate/waterUseForcing/Livestock/saveLivestockDemand.R`
（30′，1979–2016）是这套常数的原始实现。Marin 的两版 R 脚本是它的移植。

### 7.2 文献出处：Mekonnen & Hoekstra (2012)

Mekonnen M.M. & Hoekstra A.Y. (2012), *A Global Assessment of the Water Footprint
of Farm Animal Products*, **Ecosystems 15: 401–415**, doi:10.1007/s10021-011-9517-8。

论文原文（已下载核对）：

- 全球农场动物生产总水足迹 **2,422 Gm³/yr**（1996–2005）；
- 其中 **drinking water 占 1.1%**、**service water 占 0.8%**；
- 正文明确写出 **"the direct water footprint of livestock (46 Gm³/y, this study)"**。

对照 legacy 硬编码常数：

| | legacy 合计 | M&H 2012 |
|---|---|---|
| service | **19.58 km³/yr** | 0.8% × 2422 = **19.4 km³/yr** |
| drinking | **28.59 km³/yr** | 1.1% × 2422 = **26.6 km³/yr** |
| 合计 | **48.2 km³/yr** | **46 km³/yr** |

service 项吻合到 1% 以内。**可以认定 legacy 常数源自 M&H (2012)**
（其 drinking/service 部分继承自 Chapagain & Hoekstra 2003, 2004）。

**畜种分组也对上了**：M&H 明确
*"include 'buffaloes' in the category of 'beef cattle' and 'asses and mules' in the
category of 'horses'"*。这正是 Droppers 脚本里把水牛、马与牛共用一个速率的原因。

### 7.3 Marin 的移植**改变了算法语义**（严重）

Droppers 原版（速率在组内共享，用代表畜种归一化）：

```r
liv$ct.s <- (2.333e9 / sum(liv$ct) / 365) * liv$ct
liv$bf.s <- (2.333e9 / sum(liv$ct) / 365) * liv$bf   # 用 ct 归一化
liv$ho.s <- (2.333e9 / sum(liv$ct) / 365) * liv$ho   # 用 ct 归一化
ho.i     <- (11.400e9 / sum(liv$ct) / 365)           # 马用牛的 drinking 速率
```

Marin 版（改成每个畜种用**自己**的总数归一化）：

```r
bf.s    <- (2.333e9 / cellStats(bf, sum) / 365) * bf   # 改用 bf 自身
ho.s    <- (2.333e9 / cellStats(ho, sum) / 365) * ho   # 改用 ho 自身
ho.mean <- (11.400e9 / cellStats(ho, sum) / 365) * ho  # 改用 ho 自身
dk.mean <- (0.930e9 / (cellStats(dk,sum)/100) / 365) * (dk/100)  # 改用 dk 自身
```

**后果**：Droppers 版中 2.333 km³/yr 是「牛+水牛+马」这一组的**速率基准**，
组总量 ≈ 2.7 km³/yr；Marin 版则强制让每个畜种的全球总量都等于该常数，
三者合计 **7.0 km³/yr（约 2.6 倍）**，且马的 service 速率被抬到
`2.333e9 / 0.055e9 / 365 ≈ 116 L/头/天` —— 物理上荒谬。

⇒ 这是一次**静默的算法变更**，不是移植。它很可能是
2014/2015 接缝处 1.97 倍跳变的成因之一（另一半原因是 future 的 count 文件已丢失，无法复核）。

### 7.4 对 v1 的结论

1. **系数基准采用 M&H (2012) 的 drinking / service 水足迹**，并**保留其畜种分组**
   （水牛归 beef cattle，驴骡归 horses）。
2. 改为**显式的单头系数**（m³/头/年），不再用「全球总量 ÷ 全球头数」的隐式归一化——
   后者正是 Droppers→Marin 出错的地方。
3. 单头系数 × FAOSTAT 国家存栏 ⇒ 国家总量；再用 GLW4 在国家内部归一化到 5′。
4. 温度调节项的系数（`(73.2−44.1)/10/73.2` 等）出处仍**未追到**，
   分母 73.2 / 28.3 / 12.9 / 9.6 / 25.8 疑似某文献表中的基准值。
   **在追到出处前，该项标注为待定**；若最终无法溯源，需用户决定是否保留。


---

## 8. 系数与国家总量：端到端验证通过（2026-08-17）

### 8.1 系数来源已落实

**Chapagain A.K. & Hoekstra A.Y. (2003)**, *Virtual water flows between nations in
relation to trade in livestock and livestock products*,
Value of Water Research Report Series **No. 13**, UNESCO-IHE Delft。
本地副本：`data/raw/water_use/literature/ChapagainHoekstra2003_ValueOfWaterReport13.pdf`
（sha256 见同目录 `SHA256SUMS`）。

- **Table 3.8**（p.29）drinking water requirement，L/头/天，分 industrial / grazing；
- **Table 3.9**（p.30）service water requirement，同上；
- 一次文献来源在报告中列全（Pallas 1986、Irwin 1992、Alberta 1996/2000、AAFC 2000、
  Jermar 1987、Kammerer 1982、Kollar & MacAuley 1980、World Bank 1996、NDSU 1992 等；
  service water 主要为 Alberta 1996 与 Jermar 1987）。

成年畜种系数（L/头/天，工业 / 放牧）：

| | 饮用 | 服务 |
|---|---|---|
| 肉牛 | 38 / 22 | 11 / 5 |
| 奶牛（泌乳） | 70 / 40 | 22 / 5 |
| 猪 | 14 / 8 | 50 / 25 |
| 绵羊 | 7.6 / 6.0 | 5 / 5 |
| 山羊 | 3.8 / 3.5 | 5 / 5 |
| 肉鸡 | 0.18 | 0.09 |
| 蛋鸡 | 0.30 | 0.15 |
| 马 | 45 | 5 |

CH2003 无水牛与鸭类别；按 M&H (2012) 的归类，水牛并入 beef cattle，鸭沿用肉鸡。
配置文件：`configs/water_use/livestock_water_coefficients_ch2003.yaml`。

> **附带解开的谜**：legacy 脚本里的 `/100` 因子源于**家禽数值是「每 100 只」**。
> 证据：legacy 温度三元组的家禽值 13.2 / 25.8 / 50.5 除以 100 得 0.132 / 0.258 / 0.505，
> 正落在 CH2003 的 0.18（肉鸡）–0.30（蛋鸡）区间。

### 8.2 温度项：v1 不采用（用户 2026-08-17 决定）

legacy 的五组温度三元组（牛 44.1/73.2/102.3、猪 17.2/28.3/46.7、绵羊 8.7/12.9/20.1、
山羊 7.6/9.6/11.9、家禽 13.2/25.8/50.5）**不在 CH2003 中，出处未能追到**。
v1 不使用该项；若将来需要温度依赖，应改用有出处的关系重建，不沿用来源不明的数字。

### 8.3 肉牛/奶牛拆分（用户 2026-08-17 决定）

FAOSTAT 只报单一 `Cattle` 存栏，而 CH2003 的肉牛与奶牛饮水量相差近一倍。
用 FAOSTAT `Milk Animals`（element **5318**，item `Raw milk of cattle`，单位 `An`）
按国按年给出泌乳牛数：

`dairy_share = MilkAnimals / CattleStock`，截断到 `[0, 1]`。

全球 2015 年泌乳牛 **2.695 亿头**，占牛存栏 14.51 亿的 **18.6%** —— 与公开数字一致。

### 8.4 端到端验证：与 M&H (2012) 对比

用 CH2003 系数（mixed = industrial 与 grazing 的均值）× FAOSTAT 国家存栏：

| 年份 | 全球 drinking + service（km³/yr） |
|---|---|
| 1961 | 30.37 |
| 1980 | 43.06 |
| 2000 | 48.46 |
| 2005 | 50.46 |
| 2015 | 54.96 |
| 2021 | 57.72 |

**M&H (2012) 对 1996–2005 的参考值为 46 km³/yr**，本重建同期约 **49 km³/yr**，
偏高约 **6.5%**。

差异可解释：M&H 按国家与畜种分别加权三种养殖系统的实际份额，
而本 v1 对所有国家统一取 mixed（工业与放牧的简单平均）。
**这是一次独立重建能达到的相当好的一致性，方法链视为验证通过。**

2005 年分畜种（km³/yr）：牛 21.76、猪 16.01、绵羊 4.76、山羊 2.62、水牛 2.46、
鸡 1.67、马 1.08、鸭 0.11。猪偏高由 CH2003 的 service water（50/25 L/天）主导，
反映猪舍冲洗用水。

### 8.5 仍待决定

1. **养殖系统权重**：v1 统一用 mixed。若要逼近 M&H，需要按国按畜种的
   industrial/grazing/mixed 份额来源（M&H 2012 附录，非机读）。
2. **鸡的肉鸡/蛋鸡拆分**：v1 全部按肉鸡系数（0.18 + 0.09）。
   蛋鸡系数近乎两倍，若蛋鸡占比可观则会低估。FAOSTAT `Laying`（element 5313）可供拆分。
3. 鸭沿用肉鸡系数（CH2003 无鸭类别）。


---

## 9. 空间降尺度：完成并通过守恒验证（2026-08-17）

### 9.1 国界 fractional coverage（相对 legacy 的实质改进）

legacy 用 `rasterize()` 把国界直接烧到 5′ 网格，**每格只归属一个国家**。
新做法把每个 5′ 格细分成 **10×10 个 30″ 子格**，在子格上烧多边形再统计面积占比，
输出稀疏三元组 `(country, cell, fraction)`。

- 工具：`tools/build_wateruse_country_fractions.py`（Slurm 42082902，4 min 45 s）
- 产品：`work/water_use/country/country_fractions_5min_nogl.nc`（1.6 MB）
- 245 国、2,299,332 对；**27,937 个边界格点被两国以上共享**；
  单格占比之和最大 1.0；**21,576 个 active 格点不属于任何国家**（占 0.99%，
  多为海岸线与岛屿，TM_WORLD_BORDERS 未覆盖）。

国家用 **UN M49 码**标识，与 FAOSTAT `AreaCodes.csv` 的 `M49 Code` 字段直接对接。

### 9.2 降尺度公式

```
weight(c, i) = GLW4_density_species(i) × country_fraction(c, i)
demand(i)    = Σ_c National(c, species) × weight(c,i) / Σ_i weight(c,i)
```

逐畜种用**该畜种自己的** GLW4 密度作 proxy。三条防坑规则（均有测试）：

1. 某国境内 proxy 全为 0 → **回退到面积均分**，不丢总量；
2. inactive 格点权重置零，份额在**同一国家内**重分配，不外溢也不丢失；
3. 国家在网格上完全缺席 → 显式报告，不静默。

### 9.3 历史国界不一致：必须处理，否则 1980 年丢 12.7%

FAOSTAT 对历史年份报告**已解体国家**，而 TM_WORLD_BORDERS 是 2008 年版本，
只有后继国。首次运行时 1980 年有 **5.50 km³/yr（12.7%）** 无法映射：

| FAOSTAT 实体 | M49 | 1980 年需求 |
|---|---|---|
| USSR | 810 | **4.245 km³/yr** |
| Ethiopia PDR | 230 | 0.585 |
| Yugoslav SFR | 890 | 0.290 |
| Czechoslovakia | 200 | 0.234 |
| Belgium-Luxembourg | 58 | 0.151 |
| Serbia and Montenegro（1992–2006） | 891 | — |
| Sudan / South Sudan（2011 后拆分，方向相反） | 729 / 728 | 0.810 / 0.362 |

解决办法：`DISSOLVED_STATE_SUCCESSORS` 把已解体国家映射到**后继国领土的并集**，
按同一 proxy 分配，总量守恒。后继国码已逐一核对确实存在于多边形集合中。

### 9.4 守恒验证结果

| 年份 | 国家总量 (km³/yr) | 网格总量 | 相对误差 | 未映射 |
|---|---|---|---|---|
| 1979 | 42.328 | 42.320 | **−0.019%** | 0 |
| 1990 | 47.113 | 47.100 | −0.029% | 0 |
| 2000 | 48.787 | 48.771 | −0.033% | 0 |
| 2015 | 55.426 | 55.414 | −0.022% | 0 |
| 2021 | 58.243 | 58.232 | −0.018% | 0 |
| 2050 | 58.243 | 58.232 | −0.018% | 0（沿用 2021 存栏 ✓） |

残余 −0.02% 为**整国落在 active domain 之外**的小岛国，量级约 0.01 km³/yr，
已按用户要求单独记账。

有需求的格点约 191 万个；2015 年陆地平均 9.6e-4 mm/day，最大 0.236 mm/day。

### 9.5 已知限制

1. **GLW4 只有 2015 一个年份**，空间分布形状在 1961–2100 全期固定，
   只有国家总量随时间变化。比 legacy（总量也固定）好，但畜群的空间迁移未体现。
2. Sudan / South Sudan 的内部边界被抹平（两国总量按 GLW 密度分布在原苏丹全境）。
3. 0.99% 的 active 格点不属于任何国家，其 livestock 需求为 0。
4. 养殖系统统一取 mixed（见 §8.5）。
