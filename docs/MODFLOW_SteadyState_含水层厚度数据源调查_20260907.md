# MODFLOW steady state：`damc`（含水层厚度）的语义、出处与替代数据源调查

日期：2026-09-07　　范围：调查，不改任何输入、不改 `mf6_steady_state.py`、不跑 steady state
任务书：`docs/prompts/prompt_aquifer_thickness_damc_provenance.md`

## 0. 结论摘要

1. **`damc_ave` 是 de Graaf et al. (2015) 的全球含水层厚度图**，不是沉积层厚度、不是基岩埋深，
   而是"**已划定的沉积盆地内、上部潜水含水层的总厚度**"，单位 m，由地形属性 + 对数正态随机场
   生成的 100 个实现中挑出的一个。出处在本机有一手证据链（§1）。
2. **NaN 不是"没测到"，是"这里按定义没有沉积含水层"**。该数据集把世界先分成
   "沉积盆地"与"沉积厚度可忽略的山地"，只给前者赋值。我用 de Graaf 自己的两张 DEM
   在我们的格网上**复原了这条判据**：厚度有值处地形起伏中位 **17.4 m**，缺口处 **133.1 m**，
   按论文的 50 m 阈值可复现 **82.9% 的缺口**、总体一致率 84.8%（§2）。
3. **`AQDEPTH_DEFAULT = 200 m` 的方向是反的，量级差约 20 倍。** 200 这个数是从 de Graaf
   原始 PCR 脚本逐字继承来的，不是本项目发明的，但也从来没有依据。同一批 PCR-GLOBWB 2
   产品里另一张厚度图在**我们缺的那些格上给出中位 9.4 m**（§3）。
4. **没有更好的 5 arcmin 全球含水层厚度产品**：迄今最新的同类模型（H08-GM v1.0，
   GMD 2025-12）仍然用 de Graaf et al. (2015)。本机上那张覆盖率更高的
   `thickness_05min.map` **查明是同一公式去掉盆地掩膜后的外推**，不是新信息（§3.2b）；
   唯一真正独立的候选是 Pelletier et al. (2016)（§4）。
5. **建议：改回退值 + 显式标注回退格**——不是换数据源（没有更好的），
   也不是维持现状（200 m 已被观测证伪）。回退值取 **20–50 m 的常数**（诚实、立即可做），
   或投入做 Pelletier 聚合（唯一能带来新信息的路）（§5、§6）。
6. **但改常数不是那根杠杆（§3.6，实测）**：`KD_MIN = 30 m²/day` 在 200 m 时
   就已绑定 55% 的回退格，薄化后绑 86%。单改常数：回退格水位中位浅 15.6 m，
   但"水头低于含水层底"从 86% 涨到 99%，baseflow 掉 13%。
7. **真正的病灶是排水高程，不是厚度（§3.7，本次最重要的发现）**：
   全域回退格的水位埋深与含水层厚度相关系数 **−0.045（零）**，
   与"排水高程低于格顶的落差"相关 **0.745**，中位只差 **6.7 m**——
   **模型算出来的"水位"就是 DRN 的排水高程**，而排水高程取洪泛面，
   在陡峭的 9 km 格里就是几百米下的谷底。回退格水位深与它们是回退格，
   **共同源于地形陡，彼此不是因果**。`icelltype 1` 现在必然不收敛
   （32.7% 的回退格排水高程在含水层底之下 → 脱水与边界开关形成极限环），
   **必须先修排水高程**（§3.7e）。

---

## 1. `damc_ave` 是什么

### 1.1 一手证据链（本机文件）

| # | 证据 | 位置 |
| --- | --- | --- |
| 1 | 原始 PCR-GLOBWB–MODFLOW 耦合脚本读 `damc_ave` | `02research_archive/GWM_flopy/04PCRmf/test_MODFLOW_2L.py:79` |
| 2 | 该路径是 `/lustre/backup/WUR/ESG/**graaf029**/PCRaster_dummy/toShare/inputMAPS/damc_ave` | 同上 |
| 3 | 同一脚本把结果写到 `/projects/0/dfguu/users/**inge**/modflow_coupling_global_natural_Climate/` | 同 `:403` |
| 4 | `07mf_input` 整批水文地质图同出于那个 `toShare/inputMAPS` 目录 | 同 `:76–87` |
| 5 | 我们的 notebook 明确用 `damc_ave.nc` 做 `aqdepth_ini` | `01oc_natural/99input_processing/02steady_state_mf_noDRN.ipynb` cell 1（`03`、`04`、`07` 同） |
| 6 | **数值验证**：`aqdepth_ini_oc.nc` 与 `isimip3b/inputmaps/damc_ave.nc` 在 domain 上**逐位相同**（max abs diff = 0，掩膜一致率 1.000000） | `outputs/.../qa/aqdepth_provenance.md` |

`graaf029` 是 Inge de Graaf 的 WUR 账号，`dfguu` 是 Utrecht 自然地理系在 SURF 上的项目号。
即：**这张图来自 de Graaf 的全球地下水模型输入包**，也就是 de Graaf et al. (2015/2017) 背后那一套。

`aqdepth_ini_oc.nc` 自身**没有任何 provenance 元数据**（只剩 `long_name = "GDAL Band Number 1"`），
因为链路是 `damc_ave.map`（PCRaster）→ GDAL 3.6.3 转 nc（2023-03-21）→ `sel(lat=slice(-56,84))`
切成 1680 行，最后一步把全局属性全丢了。这解释了审计里"元数据没有"的那一条。

### 1.2 定义、单位、生产方法（论文）

de Graaf, I. E. M., Sutanudjaja, E. H., van Beek, L. P. H., Bierkens, M. F. P.,
*A high-resolution global-scale groundwater model*, **Hydrol. Earth Syst. Sci. 19, 823–837, 2015**,
<https://doi.org/10.5194/hess-19-823-2015>（访问日期 2026-09-07；PDF 全文已存
`/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/degraaf2015.txt`）。

论文 §2.2 原文（节选，第 3–5 页）：

> "Since no globally consistent data set on aquifer thickness is available, this was estimated
> using predominantly terrain attributes. Based on the assumption that unconfined productive
> aquifers coincide with sediment basins below river valleys, the distinction was made between
> (1) **mountain ranges with negligible sediment thickness**, consisting mainly of hard rock with
> secondary permeability and (2) **sediment basins with thick sediment layers, presenting aquifers**."

生产步骤：

1. 6′ 格内取 30″ HydroSHEDS 最低高程作为**洪泛面高程**；
   `所有 (地表高程 − 洪泛面高程) ≤ 50 m 的格` 判为**沉积盆地**，其余为山地。
2. 盆地内用相对高程标准化得 `F'(x)`，转成标准正态分位 `Z(x)`。
3. 由 6 项美国区域地下水研究（Central Valley、Mississippi 等）得平均厚度区间，
   `lnD ~ U(50, 500)` m，变异系数 `CV_lnD` 全球固定。
4. `Y(x) = lnD·(1 + CV_lnD·Z(x))`，`D(x) = exp(Y(x))`；随机抽 100 个实现，
   用 Fan et al. (2013) 水头观测挑出表现最好的那一个 → 就是发布的这张图。

**语义**：沉积盆地内**上部潜水含水层的总厚度**，单位 **m**。
不是"沉积层厚度"，不是"基岩埋深"，也不是观测产物——是**为地下水模型定制的随机地形估计**。

### 1.3 与手上这张图对账（验证而不是相信）

| 项 | 论文/预期 | 我们的图（domain 内） | 判定 |
| --- | --- | --- | --- |
| 单位 | m | m（数量级一致） | ✓ |
| 平均厚度参数 `lnD` | U(50, 500) | p25–p75 = 215–441，p50 = 308 | ✓ 落在区间内 |
| 分布形状 | 对数正态、正偏 | min 16.55 / p95 728 / max 4,665，795,693 个唯一值 | ✓ 连续随机场，长右尾 |
| 缺测编码 | 山地无定义 | 原图 −999.9，GDAL 转成 NaN；39.5% 格 | ✓（见 §2） |
| 分辨率 | 论文写 6′ | 发布图 4320×2160 = **5 arcmin** | **不一致，见下** |

**没查清的一条（据实写明）**：论文通篇写 6′，但发布的 `damc_ave.map` 明确是 5 arcmin
（4320×2160、pixel size 0.0833333°）。是论文用词宽松，还是发布前重采样过，
公开文献里没查到说明；本机也没有随图附带的 README。**结论：分辨率以文件为准（5′），
论文的 "6′" 存疑但不影响使用。**

**另一条没查清的**：`damc` 这四个字母的字面缩写。同一包里是 `lkmc_ave`、`kl1B_ave`、
`kl2B_ave`、`StorCoeff_NEW`，`_ave` 与论文里"平均厚度 lnD"的参数化对得上，
但 `damc` 本身在论文、代码注释、本机任何文件里都没有展开。**查到这一步为止。**

---

## 2. NaN 意味着什么

**结论：意味着"该处没有（沉积）含水层"，是有意义的无定义，不是数据缺口。** 四条独立证据。

### 2.1 论文明写（§1.2 引文）

方法把山地与沉积盆地二分，**只给沉积盆地赋厚度**。山地被描述为
"negligible sediment thickness, consisting mainly of hard rock with secondary permeability"。

### 2.2 我在我们自己的格网上复原了那条判据 ← 本次最强的验证

用 de Graaf **自己的**两张 DEM（`isimip3b/inputmaps/dem_avg_05min.map`、
`dem_floodplain_05min.map`，与 `damc_ave.map` 同一批 PCRaster 包），
按论文的 `relief = 地表 − 洪泛面` 逐格重算，在 2,188,551 个 active 格上：

- 厚度**有值**处 relief 中位 **17.4 m**
- 厚度**缺失**处 relief 中位 **133.1 m**

| 阈值 (m) | 盆地&有值 | 盆地但缺 | 山地但有值 | 山地&缺 | 一致率 | 缺口召回 |
| --- | --- | --- | --- | --- | --- | --- |
| 30 | 919,266 | 74,624 | 404,842 | 789,819 | 0.7809 | 0.9137 |
| 40 | 1,050,482 | 110,790 | 273,626 | 753,653 | 0.8244 | 0.8718 |
| **50（论文值）** | 1,138,384 | 148,067 | 185,724 | **716,376** | **0.8475** | **0.8287** |
| 60 | 1,195,324 | 187,205 | 128,784 | 677,238 | **0.8556** | 0.7834 |
| 75 | 1,245,061 | 246,637 | 79,047 | 617,806 | 0.8512 | 0.7147 |

**论文写的 50 m 阈值就落在最佳点旁边**（最佳 60 m，一致率仅高 0.8 个百分点）。
用 `dem_min_05min.map` 代替洪泛面 DEM 结果几乎相同（50 m → 0.8470，最佳仍 60 m → 0.8555）。

剩下约 15% 不一致是预期内的：我们没有 de Graaf 用的那份 HydroSHEDS 30″ 原始数据，
而且论文是**先划出连片盆地再赋值**，不是逐格套阈值。
**这足以确认缺口的生成机制，而不只是形态相似。**

### 2.3 原始 PCR 代码把"有值"当作"是含水层"

`test_MODFLOW_2L.py` 里 `aqdepth > -999.9` 这个测试反复出现，注释写得很清楚：

```
:162  khoriz_l1_ini = ifthenelse(aqdepth >-999.9, max(khoriz_l1_ini,0.01), khoriz_l1_ini)
                                                    # minimum value for aquifer areas
:189  spe_yi_inp    = ifthenelse(aqdepth >-999.9, max(spe_yi_inp, 0.11), spe_yi_inp)
                                    # if in aquifer spec yield is miminal fine grained
:226  BASE_S3       = ifthenelse(aqdepth > -9999.9, max(Z0_floodplain, BASE_S3), BASE_S3)
                                                                        ## for aquifers
:366  totGW_used    = cover(ifthen(self.aqdepth_ini > -999.9, totGW), 0.0)
                                                          # limited for aquifer area
```

即 **−999.9 = "非含水层区"**，作者本人用它当"含水层掩膜"。

**但这套逻辑在原始实现里就是死代码**：`:94` 先做了
`aqdepth = cover(ifthenelse(aqdepth > 0.0, aqdepth, 200.0), 200.0)`，
所以后面 `aqdepth > -999.9` 恒真（`:366` 那条用的是未覆盖的 `aqdepth_ini`，但被注释掉了）。
审计 §2.7 已经在 BASE_S3 那一支发现同一个 bug。
**结论：de Graaf 的设计意图写在代码注释里，但从未真正生效，并被我们原样继承。**

### 2.4 缺口不是这批产品共有的掩膜

在 domain 内实测（`qa/aqdepth_provenance.md`）：

| 层 | 自身缺口 | 与 aqdepth 缺口重叠 | 覆盖 aqdepth 缺口 |
| --- | --- | --- | --- |
| `ksat_log` | 63,736（2.9%） | 7,358 | **857,085（99.15%）** |
| `KQ3` | 65,519（3.0%） | 7,404 | 857,039 |
| `sy` | 80,549（3.7%） | 10,668 | 853,775 |
| `conflayers` | 1,797,733（82.1%） | 788,340 | 76,103 |

山区的岩性/K/退水/给水度**都有值，唯独厚度没有**——与"厚度产品在基底上按定义无值"一致。
（`conflayers` 的 82% 不是缺口：它是"有无弱透水层"的布尔图，两个唯一值，设计如此。）

---

## 3. `AQDEPTH_DEFAULT = 200 m` 对不对

**结论：方向是反的，量级差约 20 倍。**

### 3.1 这个 200 是哪来的

不是本项目发明的，是**从 de Graaf 原始脚本逐字继承**的：

```
test_MODFLOW_2L.py:94   aqdepth = cover(ifthenelse(aqdepth > 0.0, aqdepth, 200.0), 200.0)
                                          ## over land max 200 m, over sea 200m
  → 02/03/04/07*.ipynb   aqdepth = np.where(aqdepth >= 0, aqdepth, 200)
  → mf6_steady_state.py:134  AQDEPTH_DEFAULT = 200.0        （用在 build_dis :304）
```

那句注释描述的是这行代码**做了什么**，不是**为什么是 200**。论文里没有任何地方
为山地给出 200 m 的厚度依据；恰恰相反，论文把山地描述为"沉积厚度可忽略"。

**顺带记录（不在本任务范围）**：`03Update_steady_state_mfDRN.ipynb` 比其他 notebook 多一行
`aqdepth = np.where(aqdepth > 500, 500, aqdepth)`，即历史上有人把厚度截到 500 m
（正好是论文 `lnD ~ U(50,500)` 的上界）。`mf6_steady_state.py` 有 `--aqdepth-cap` 参数
但默认 `None`，所以**当前生产构建没有上限**，最大用到 4,665 m。

### 3.2 第二张 PCR 厚度图给出的答案：中位 9.4 m——但它不是独立证据

> **2026-09-07 修订。** 本节初稿把 `thickness_05min` 当作"独立产品"，**这是错的**，
> 已按 §3.2b 的实测更正。结论的方向不变，但这条证据的分量要降级。

`inputmaps_vicwurmf/thickness_05min.nc` 是 **PCR-GLOBWB 2 官方输入发布**里的
`global_05min/groundwater/**aquifer_thickness_estimate**/thickness_05min.map`
（元数据完整，指向 Sutanudjaja et al. 2018, GMD 11, 2429）。它和 `damc_ave` 是**两张不同的图**
（逐格无一相同，掩膜一致率 0.859），但覆盖率高得多。

在 domain 内实测（`/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/gapfill.json`）：

| | 在 `damc_ave` **缺失**的格上 | 在 `damc_ave` **有值**的格上 |
| --- | --- | --- |
| 有值格数 | **855,639 / 864,443 = 99.0%** | 1,256,765 |
| p25 / **p50** / p75 | 0.20 / **9.38** / 27.5 m | 134 / **360** / 709 m |
| < 10 m 的比例 | **54.7%** | 1.3% |
| 贴近下限 1e−4 m | 13.9% | 0.06% |
| 均值 | 121 m（被 1.8% 的 >2 km 长尾拉高） | 927 m |

对照 `damc_ave` 有值处 p50 = 308 m：两张图在"有含水层"的地方量级一致（360 vs 308 m），
在我们缺的那些格上第二张图给出 9.4 m 量级。**但见下节：这两张图是同一个公式，
所以这不是独立佐证。**

### 3.2b `thickness_05min` 是什么：同一个估计式，去掉盆地掩膜

按 §1.2 的方法，`ln D = lnD̄ · (1 + CV·Z)`，`Z = Φ⁻¹(1 − F/50)`，`F` 是地形起伏。
所以 `ln(厚度)` 必须是 `Z` 的线性函数。在 `0 < F < 50 m` 的有效区内实测
（`/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/whatis.json`）：

| 图 | 拟合格数 | 截距 → 隐含 D̄ | 斜率 → 隐含 CV | R² |
| --- | --- | --- | --- | --- |
| `damc_ave` | 1,110,446 | 5.634 → **280 m** | 0.295 → 0.052 | 0.294 |
| `thickness_05min` | 1,199,723 | 5.747 → **313 m** | 0.729 → 0.127 | 0.270 |

**两张图的 D̄ 都落在论文的 `lnD ~ U(50,500)` 里**，斜率不同——即**同一公式的两个不同
Monte-Carlo 实现**。（R² 只有 0.27–0.29，因为我用来重建 `F` 的 DEM 未必是原作者用的那两张，
且论文是在划定的盆地内计算分位；但两图结构相同这一点不受影响。）

决定性的是**越过 50 m 判据之后的行为**：

| 地形起伏 F | 格数 | `thickness_05min` p25/p50/p75 (m) | 贴 1e−4 下限 | `damc_ave` 有值比例 |
| --- | --- | --- | --- | --- |
| 0–50（论文有效区） | 1,199,723 | 198 / **391** / 789 | 0.0% | — |
| 50–75 | 202,967 | 16.1 / 32.2 / 68.3 | 0.7% | 52.0% |
| 75–100 | 126,419 | 9.4 / 16.3 / 34.4 | 2.9% | 30.0% |
| 100–200 | 264,883 | 0.83 / 9.4 / 17.0 | 10.4% | 12.2% |
| 200–500 | 235,513 | 1e−4 / 0.83 / 9.4 | 25.7% | 3.0% |
| > 500 | 66,306 | 1e−4 / **0.010** / 1.75 | **40.1%** | 0.7% |

**六个数量级的单调衰减，末端 40% 的格贴在 0.1 毫米。** 这不是测量，是 `Φ⁻¹` 在
`F' = 1 − F/50 → 0` 时发散。另一端对称：贴 2e4 上限的格只占 0.06%，中位起伏 4.96 m
（`F' → 1`）。

**结论：`thickness_05min.map` 就是同一个 de Graaf 估计式，在全球每一格上求值，
没有沉积盆地掩膜。** 它在山区的数值是公式外推到作者明确声明无效的区域之后的渐近尾巴。

旁证：PCR-GLOBWB 2 自己的 5′ 配置（[`config/setup_05min.ini`](https://github.com/UU-Hydro/PCR-GLOBWB_model/blob/master/config/setup_05min.ini)）写着

```
estimateOfTotalGroundwaterThickness = .../aquifer_thickness_estimate/thickness_05min.nc
minimumTotalGroundwaterThickness    = 100.
maximumTotalGroundwaterThickness    = None
```

**先把所有低于 100 m 的值抬到 100 m 再用**——原作者自己也不信那条尾巴；
而且 `groundwater.py` 只用它算储量（`厚度 × Sy`）和 productive-aquifer 范围
（`kSatAquifer × 厚度 > 阈值`），**从不用它定 MODFLOW 的层几何**。

**这条证据因此降级为"与结论一致"，不是"独立佐证"。**
"200 m 方向反了"这个结论仍然成立，但它现在站在两条**彼此独立**的腿上：
§1.2 的论文语义（"沉积厚度可忽略的山地"）与 §3.3 的 Jasechko 观测。

### 3.3 观测已经证伪了 200 m

（前序工作，`vic_infra/runs/2026-09.md` 中 Jasechko 井深对比条目）：
回退格上模型比观测**深 90–102 m**，中位绝对误差 92–103 m，秩相关 **0.08–0.12**（毫无技巧）；
厚度有真值处偏差 +6–8 m、误差 14–15 m、秩相关 0.36–0.38。

### 3.4 有依据的建议值

> **2026-09-07 修订**：初稿把"用 `thickness_05min` 逐格填"列为首选。
> §3.2b 查清它是同一公式的外推之后，**这条降为不推荐**，改为下面的 A / B。

- **A. 常数方案（推荐，立即可做）**：把 200 m 换成 **20–50 m** 的常数。
  依据是 §1.2 的论文语义（"沉积厚度可忽略的山地"、硬岩次生渗透率）与结晶基底上
  风化/裂隙带的常规量级。**优点是诚实**：这些格点本来就没有厚度信息，
  一个明确标注的常数不会假装成空间场。
- **B. Pelletier et al. (2016)（推荐，若愿意投入）**：30″ 的"基岩之上可渗透层厚度"，
  在山地按坡地风化层建模，**语义有文档、在山区有定义、与 de Graaf 完全独立**。
  这是唯一能给这些格点提供**真正新信息**的候选。代价：~1 GB 下载 + 30″→5′ 聚合。
- **C. 用 `thickness_05min` 逐格填：不推荐。** §3.2b 表明它在这些格上是同一个
  de Graaf 公式外推到无效区的尾巴（中位 9.4 m，40% 的高起伏格贴 0.1 mm 下限），
  PCR-GLOBWB 自己都要先抬到 100 m 才用。若加 `clip(·, 10, 100)`，**中位 9.4 m 意味着
  一半以上的格直接取下限 10 m**——那实际上就是 A 的常数方案，却披了一层空间场的外衣，
  反而更难交代。
- **按岩性分区：数据不支持，不建议。** 我实测了 `ksat_log` 的 7 类
（`qa/aqdepth_provenance.md`）：各类缺口比例 12.7%–54.6%，
  而各类**有值处**厚度 p50 只在 254–401 m 之间，类间几乎不分离：

| ksat_log 类 | domain 格数 | 缺口 | 缺口% | 占总缺口 | 有值处厚度 p25/p50/p75 (m) | 缺口/有值中位海拔 (m) |
| --- | --- | --- | --- | --- | --- | --- |
| −15.96 | 82,326 | 20,388 | 24.8% | 2.4% | 227 / 335 / 464 | 657 / 123 |
| −14.41 | 493,505 | 196,769 | 39.9% | 22.8% | 203 / 291 / 399 | 595 / 157 |
| −13.43 | 549,325 | 266,590 | 48.5% | 30.8% | 188 / 254 / 344 | 760 / 282 |
| −12.37 | 475,343 | 142,168 | 29.9% | 16.4% | 246 / 355 / 500 | 838 / 168 |
| −12.22 | 299,174 | 163,229 | 54.6% | 18.9% | 192 / 269 / 377 | 806 / 238 |
| −11.33 | 147,513 | 58,116 | 39.4% | 6.7% | 221 / 319 / 432 | 667 / 234 |
| −10.52 | 77,629 | 9,825 | 12.7% | 1.1% | 294 / 401 / 518 | 822 / 351 |

  岩性类**不预测厚度**（这本来就符合 §1.2 的方法——厚度由地形而非岩性生成），
  所以按 `ksat_log` 分区只会把噪声编码成参数表。任务书 §4.5 提的这条便宜方案，
  **实测结论是不可行**；同样的力气花在 §3.4 第一条上更值。

### 3.5 一条重要的限定：改厚度不会自动修好水位

- `--icelltype 0` 是承压式，水头可以无限落到含水层底之下。**只要 icelltype=0，
  回退格报出的"水位埋深"就仍然是数值产物，与厚度取什么值无关。**
- `build_npf` 里 `k = max(KD_MIN, k*thick)/thick`（`KD_MIN = 30 m²/day`，每层）。
  **导水系数被地板托住，不随厚度等比下降**：厚度从 200 m 降到 20 m，
  上层 kD 仍然至少 30 m²/day。所以"薄含水层 → kD 变小 → 水头抬升"这条链
  在多数回退格上会被地板截断。
- 同时含水层**底面会抬高** 180 m，**"水头低于含水层底"的格数大概率增加**
  （当前全域 429,796 格，其中 392,695 格是回退格）。

  两个效应方向相反，先验判断不出净效果。**已实测，见 §3.6。**

### 3.6 把常数从 200 m 改成 50 m，究竟改变了什么（实测）

任务书要求的调查已经完成；本节是负责人 2026-09-07 追问"改成 20–50 m 会改变什么"
之后补做的。**没有改仓库里的任何脚本**：把 `mf6_steady_state.py` 复制到 scratch、
只改 `AQDEPTH_DEFAULT`，与仓库原版跑同一个窗口对照。

#### (a) 机制层面，可以闭式算准

`--icelltype 0` 下含水层底不进流动方程（不会脱水），所以**厚度只能通过导水系数
影响水头**。`build_npf` 令 `k = max(KD_MIN, k_raw·b)/b`，求解器看到的每层导水系数
就是 `max(30, k_raw·b)`。在 857,193 个有 K 值的回退格上
（`qa/aqdepth_fallback_sensitivity.json`，脚本 `qa_aqdepth_fallback_sensitivity.py`）：

| | D = 200 m（现状） | D = 50 m | D = 20 m |
| --- | --- | --- | --- |
| 上层触地板 `KD_MIN` | 92.2% | 98.9% | 98.9% |
| 下层触地板 | 55.0% | 86.1% | 86.1% |
| 总导水系数 T 的 p50 / p75 | 60 / 122.8 | 60 / **60** | 60 / **60** |
| **T 与 200 m 逐位相同** | — | **55.0%** | **55.0%** |
| T 变化处的比值 p25/p50/p75 | — | 0.26 / 0.49 / 0.63 | 0.13 / 0.49 / 0.63 |

三条结论：

1. **超过一半（55.0%）的回退格，导水系数逐位不变。** `KD_MIN = 30 m²/day` 的地板
   在 200 m 时就已经绑定，薄化只是绑得更紧。这些格点**在流动方程里对这次改动完全没有响应**，
   变的只有一个不进方程的底面高程。
2. **50 m 与 20 m 几乎是同一个选择。** 因为 `ksat_log` 是 7 值查表
   （K ∈ {0.01, 0.033, 0.31, 3.6, 5.1, 40, 256} m/day），两者的地板绑定集合完全相同，
   只有最低几类的 T 比值不同。**纠结 20 还是 50 没有意义。**
3. 改完之后 **86.1% 的回退格 T 恰好等于 60 m²/day**——
   山区含水层的事实参数不是 `AQDEPTH_DEFAULT`，是 `KD_MIN`。

#### (b) 水头层面，实跑对照

窗口 **35°S–20°S, 75°W–64°W**（安第斯/阿塔卡马，选它是因为回退格占 64%，
且含太平洋海岸线所以有 CHD——藏北窗口因内陆无 CHD 直接建包失败）。
15,259 个 active 格，其中回退 9,813、厚度有真值 5,446。两次都 `Normal termination`，
水量残差 −3.3e−4% / −1.5e−4%。

| 量 | D = 200 | D = 50 | 差 |
| --- | --- | --- | --- |
| **回退格（9,813）** | | | |
| 埋深均值 | 865.9 m | 797.8 m | **−68.0 m** |
| 埋深中位 | 665.4 m | 627.7 m | −37.8 m |
| ΔWTD p25 / p50 / p75 | | | −116.3 / **−15.6** / −0.002 |
| 变浅 / 变深 格数 | | | 7,655 / 2,133 |
| **水头低于含水层底** | 8,450（86.1%） | **9,756（99.4%）** | **+1,306** |
| **厚度有真值（5,446）** | | | |
| 埋深均值 | 170.2 m | 153.8 m | −16.3 m |
| 埋深中位 | 37.54 m | 37.42 m | **−0.12 m** |
| 变化 < 1 mm | | | 1,672（31%） |
| **水量预算** | | | |
| `RIV_leakage_in` | 3.911e7 | 3.072e7 | **−21%** |
| `RIV_baseflow_out` | −6.848e7 | −5.980e7 | **−13%** |
| `DRN_out` | −3.803e7 | −3.881e7 | +2% |
| `RCH_in` | 6.906e7 | 6.906e7 | 不变（应当如此）|

#### (c) 结论：**方向对，但这不是那根杠杆**

- **水位确实变浅**，回退格均值 −68 m——方向与 Jasechko 观测（模型偏深 90–102 m）一致。
  但分布极偏：**中位只有 −15.6 m，p75 ≈ 0（四分之一的格几乎不动），还有 22% 反而变深**，
  均值是被 p5 = −280 m 的尾巴拉出来的。
- **"水头低于含水层底"这个病反而更重**：回退格从 86.1% 升到 **99.4%**。
  底面抬高 150 m，而水头只上来几十米。承压式下这在算术上合法，
  但意味着改完之后**几乎每一个回退格报出的"埋深"都仍然不是水位**。
- **baseflow 掉 13%**——这会经 `RIV+DRN → discharge_mf` 直接进 VIC routing，
  是一个真实的耦合后果，不能只当作水头指标看。
- 厚度有真值的格也跟着动了（均值 −16.3 m，中位 ≈ 0），是邻域 T 变化的侧向传导。

**因此建议的优先级要改**（§5 已同步）：改常数是**正确性**修正，不是**性能**修正。
真正控制这些格点的是 `KD_MIN = 30 m²/day` 与 `icelltype = 0`；
只改 `AQDEPTH_DEFAULT` 而不动那两个，得到的是"水位浅了一点、底面穿透率从 86% 涨到 99%"。

**窗口限定**：这是一个干旱山区窗口、有无流边界，回退格占比 64%（全域 39.5%），
全球量级会更小。要引全球数字必须跑全球对照。

---

### 3.7 `icelltype` 怎么搞——以及为什么试它反而找到了真正的病灶

负责人 2026-09-07 追问 `icelltype` 该怎么处理。答案是：**现在还不能动它，
而尝试动它的过程暴露出：前面几节争论的厚度根本不是控制这些格点水位的东西。**

### (a) 直接翻 `icelltype 1` 会不收敛，四种常规补救都无效

脚本本来就接好了（`icelltype = [1, 0]`，即上层可转换、下层仍承压，
并自动加 `NEWTON UNDER_RELAXATION`）。在 §3.6 的安第斯窗口上试了四种配置，**全部失败**：

| 配置 | 结果 |
| --- | --- |
| `--icelltype 1`（原容差） | 300 次外迭代不收敛，残差卡在 1.6e10 不动 |
| `--dvclose 1.0 --rclose 1e4 --outer-max 1000` | 同样卡死 |
| `--dvclose 10 --rclose 1e5 --outer-max 2000` | 同样卡死 |
| 从 `icelltype 0` 解**热启动** | 前三步 649 → 98 → 52 m，**然后锁进极限环** |

热启动明显有用（冷启动第一步就卡在 −1229 m），但最终仍在
`dvmax = −1120.8327 m` 上逐位重复几百次——这是**极限环**，不是收敛慢。

### (b) 极限环的原因：排水高程在含水层底之下

把卡住的那两个格取出来看（`flopy` 直接读建好的模型）：

| | cell (1, 39, 61) | cell (1, 60, 57) |
| --- | --- | --- |
| 格顶高程 | 3,979.84 m | 3,794.94 m |
| 含水层底（200 m） | 3,779.84 m | 3,594.94 m |
| **DRN 排水高程** | **2,747.77 m** | **2,365.87 m** |
| **排水高程低于格顶** | **−1,232.07 m** | **−1,429.07 m** |
| DRN 传导度 | 693,429 m²/day | 97,039 m²/day |

**排水高程比含水层底还低 1,032 m / 1,229 m。** 而求解器报的 dvmax
第一步是 **−1,429.82 m**、最终极限环是 **−1,120.83 m**——与这两个落差逐位对应。

机制：承压式（`icelltype 0`）下水头可以一路掉到排水高程，数值上稳定、物理上荒谬；
换成可转换单元后，含水层在到达排水高程之前就被抽干，DRN 随之关闭，
水头反弹，下一次迭代又被拉下去——**开关型边界 + 脱水单元 = 极限环**。

### (c) 于是查了全域：**水位坐在排水高程上，与厚度无关**

`qa_drain_elevation_control.py`，产物 `qa/drain_elevation_control.json`：

| 量（全域） | 回退格（864,443） | 厚度有真值（1,324,108） |
| --- | --- | --- |
| 排水高程低于格顶 p50 / 均值 | **128.5 / 189.4 m** | 18.1 / 26.1 m |
| 水位埋深 p50 / 均值 | **177.5 / 274.1 m** | 24.2 / 41.3 m |
| **中位（埋深 − 排水落差）** | **+6.7 m** | +2.4 m |
| corr(埋深, 排水落差) | **0.745** | 0.610 |
| 埋深落在排水高程 ±10 m | **53.0%** | 76.5% |
| 埋深落在排水高程 ±50 m | 69.8% | 91.8% |
| **corr(埋深, 含水层厚度)** | — | **−0.045** |
| 排水高程在含水层底之下 | **32.7%** | 0.8% |

**水位埋深与含水层厚度的相关系数是 −0.045，即零。** 与排水落差的相关是 0.745，
而且中位数只差 6.7 m——**模型算出来的"水位"就是排水高程**。

DRN 覆盖全部 2,188,551 个陆地格，排水高程取洪泛面（审计 §2.7）。
在 5 arcmin（约 9 km）的陡峭格里，洪泛面是谷底，比格平均高程低几百米。
所以**报出来的"水位埋深"在一阶上就是格内地形起伏，不是水文结果**。

### (d) 这解释了此前所有的观察，并把因果关系颠倒了过来

- 回退格水位深，**不是因为给了 200 m 厚度**，而是因为它们是**陡峭格**，
  洪泛面低，排水高程就低。
- 而它们之所以是回退格，也正因为陡峭（§2.2：de Graaf 的 50 m 起伏判据）。
  **缺口与深水位有共同原因（地形陡），彼此不是因果。**
- 这就是为什么 §3.6 改厚度只挪动了中位 15.6 m——厚度本来就不是那根杠杆。
- 也解释了 Jasechko 的偏差：井在谷底，模型比的是格平均高程减谷底排水高程。
- 还解释了 §3.5 那个"承压式下埋深是数值产物"的判断**方向偏了**：
  真正的产物不是承压近似本身，而是**把谷底排水高程施加到整格上**。

### (e) 因此 `icelltype` 的处理顺序

1. **先修排水高程，不要先动 `icelltype`。** 32.7% 的回退格排水高程在含水层底之下，
   这在任何非承压表述里都无解。最小改动是让排水高程不低于含水层底
   （`drn_elev = max(Z0_floodplain, top − aqdepth + 余量)`），
   但更值得问的是**陡峭格里的洪泛面高程本身该不该这么用**——
   审计 §2.9 已把 `dem_floodplain` 的分位数定义列为"provenance 不明"，
   而脚本里已经有 `CPR_RELIEF_MAX = 25 m` 这个常数在为毛细上升做同类的起伏判定，
   说明代码本身已经知道格内起伏是问题，只是没有用到 DRN 上。
2. **再谈 `icelltype`。** 排水高程可达之后 Newton 才有机会。届时还需要：
   - **热启动**（实测有效：前三步 649 → 98 → 52 m）；
   - **RCH 打在第 1 层**（`build_rch` 写死 `[0, i, j, v]`），而第 1 层只有厚度的 10%
     （200 m 时是 20 m），在山区完全干——补给要穿过一个干单元；
   - `KD_MIN` 的地板是按**整层厚度**算的，部分饱和时保护不到，
     `icelltype 0` 赖以稳定的那个机制在 `icelltype 1` 下失效。
3. **厚度常数最后改**，它是三者里最小的杠杆。

**不要在修排水高程之前翻 `icelltype`，也不要指望只改厚度。**

---

## 4. 候选数据源对照

关键列是"能否覆盖我们缺的 **864,443** 格"。

| 候选 | 是什么 | 分辨率 | 覆盖缺口 | 语义是否对得上 MODFLOW 含水层厚度 | 许可 | 获取 | 体量 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **PCR-GLOBWB 2 `thickness_05min`**（`aquifer_thickness_estimate`） | PCR-GLOBWB 2 的 "estimate of total groundwater thickness"，用于化石地下水储量与"productive aquifer area" | **5′，与我们同格网** | **855,639 / 864,443 = 99.0%** | 部分：单位同为 m，但值域 1e−4 – 20,000 m，有值处 p95 = 3.7 km → 含深盆地总厚度，**必须设上下限** | PCR-GLOBWB 2 输入包，Zenodo `10.5281/zenodo.1045338`；模型 GPLv3 | **已在本机**：`01oc_natural/99input_processing/inputmaps_vicwurmf/thickness_05min.nc` | 37 MB | **不作为输入**（§3.2b：同一公式的外推，非独立信息）；作诊断与一致性旁证有用 |
| **Pelletier et al. (2016)** | 基岩之上可渗透层厚度：土壤 + 完整风化层 + 沉积层，分坡地/谷底/低地三种地貌分别建模 | 30″ | 是（全陆地有值） | 山地那一半**物理上最贴近**（风化层）；但坡地被模型上限约束、且不是"含水层"厚度 | 开放，EOSDIS Data Use guidance（无限制） | `doi:10.3334/ORNLDAAC/1304`，ORNL DAAC | ~985 MB，6 个 GeoTIFF | **唯一能提供新信息的候选**（与 de Graaf 完全独立，需 30″→5′ 聚合），见 §5 选项 B |
| Shangguan et al. (2017) 基岩埋深 | ML（13 万剖面 + 160 万钻孔）预测 absolute depth to bedrock | 250 m | 是 | 基岩埋深 ≠ 含水层厚度；在硬岩区可作**上界** | ISRIC SoilGrids（CC-BY / ODbL，需按发布页确认） | `data.isric.org`，SoilGrids250m 2017-03 | 大（250 m 全球） | 备选，代价高于收益 |
| GLHYMPS 2.0（Huscroft et al. 2018） | 渗透率与孔隙度两层图，基于 GUM + SoilGrids 基岩埋深 | 多边形 | — | **不是厚度产品** | CC-BY 4.0（以 Borealis 页面为准） | `doi:10.5683/SP2/TTJNIU` | — | 不解决厚度；可用于核对硬岩 K |
| GLiM（Hartmann & Moosdorf 2012） | 全球岩性图 | 多边形 ~1:3.75M | — | 不是厚度 | CC-BY | — | — | **已经在用**：`ksat_log` 就是 GLiM×Gleeson 查表 |
| Zamrsky et al. (2018) | 全球海岸线未固结含水层厚度 | 海岸断面 | **否**（只有海岸带） | 对得上 | CC-BY，PANGAEA | `doi:10.1594/PANGAEA.880771` | 小 | 与我们的缺口不相干 |
| GLOBGM v1.0（Verkaik et al. 2024） | 30″ PCR-GLOBWB–MODFLOW，5′ 版的后继 | 30″ | — | 同一血统；论文明说山区只模拟 mountain block，不解析坡地/山间小谷含水体 | 模型 GPL；数据 Yoda `10.24416/UU01-44L775` | — | 大 | **没有带来新的厚度产品** |
| H08-GM v1.0（GMD 18, 9653, 2025-12） | 迄今最新的全球 5′ 地下水模型 | 5′ | — | **仍然用 de Graaf et al. (2015) 的厚度图** | 代码/输入 Zenodo `10.5281/zenodo.15709184` | — | — | **反证：目前没有更好的 5′ 产品** |

**§4 的总结论**：截至 2026-09，**不存在比 de Graaf (2015) 更好的全球 5 arcmin 含水层厚度产品**，
最新的同类模型仍在用它。"换数据源"这条路在强意义上走不通。
但**同一批 PCR 产品里已经有一张能补 99% 缺口的同格网图，不需要下载**。

（检索工具：WebSearch / WebFetch，访问日期均为 2026-09-07。论文正文均取自
Copernicus 官方 PDF/HTML；GLHYMPS 2.0 的具体许可条款只查到二手描述，**未在 Borealis
页面上亲眼确认**，若要接入需先自行核对。）

---

## 5. 明确建议：**先修排水高程，再谈 icelltype，最后改回退值**

任务书问的是"换数据源 / 改回退值 / 维持现状"三选一：

| 选项 | 判断 |
| --- | --- |
| 换数据源 | **不可行**。没有更好的全球 5′ 含水层厚度产品（§4）。 |
| **改回退值** | **该改，但它是三件事里最小的一件**。200 m 无依据且已被观测证伪（§3.3），
所以改是对的；但 §3.6 实测它只挪动回退格水位中位 15.6 m，§3.7 又证明水位根本由排水高程决定。 |
| 维持现状 + 显式标注 | **标注要做且优先做，维持现状不行**。 |

> **2026-09-07 三次修订**：§3.7 发现水位埋深与厚度相关 −0.045、与排水落差相关 0.745，
> 所以优先级是**排水高程 → icelltype → 厚度**，而不是原来写的以厚度为主。

> **2026-09-07 二次修订**：§3.6 实测之后，优先级重排。改常数是**正确性**修正，
> 不是**性能**修正——真正控制回退格的是 `KD_MIN` 与 `icelltype`。

具体做法（**属于下一个任务，本次不实施**）：

1. **先加标注，这一步无风险、收益最大**：在 steady-state 输出里加
   `aqdepth_is_fallback` 掩膜，让所有下游统计都能按"厚度有真值 / 回退"拆开报。
   仅此一步就解决了"全域均值 133 m 被无约束高山格主导"的报数问题，
   而且**不改变任何数值结果**。
2. **再修 DRN 的排水高程**——§3.7 实测这才是控制水位的东西
   （corr 0.745，中位差 6.7 m；而厚度相关是 −0.045）。
   最小改动是不让排水高程低于含水层底；更彻底的做法是重新审视
   陡峭格里洪泛面高程的用法（审计 §2.9 已列其 provenance 不明）。
3. **然后才是 `KD_MIN` 与 `icelltype`**。§3.6(a)：`KD_MIN = 30 m²/day`
   在 200 m 时已绑定 55% 的回退格、薄化后 86%。§3.7(a)：`icelltype 1`
   在排水高程修好之前必然不收敛，四种常规补救都无效。
   两者都是 PCR 遗留的数值稳定化手段，需要负责人拍板。
4. **最后把回退常数改掉**：200 m → 20–50 m（§3.4-A），
   通过 `--aqdepth-default` 暴露成参数，保留复现旧行为的能力。
   §3.6(b) 显示它单独能让回退格水位中位浅 15.6 m、均值浅 68 m，
   但会把"水头低于含水层底"从 86% 推到 99%，**必须与第 2 步同时做**，
   否则只是把一个说不清的数换成另一个说不清的数。
5. 若要真正的新信息，做 §3.4-B 的 Pelletier 聚合。
6. **验收标准**：先 subset smoke，再全球 steady state，
   然后**限定在回退格上**重跑 Jasechko 对比——秩相关应从 0.08–0.12 上升，
   中位偏差应从 +90～102 m 收缩。同时报 baseflow 的变化（§3.6(b) 那个窗口是 −13%），
   因为它经 `discharge_mf` 直接进 VIC routing。

代价：无下载；`mf6_steady_state.py` 少量改动；
一次 subset smoke（实测 7 s，两个配置合计）+ 一次全球 steady state（实测 8 min 21 s）+ 一次对比。

---

## 6. 这些格点在 MODFLOW 里更合理的表示

任务书 §5 要求：若结论是"NaN 意味着无沉积含水层"，给出更合理的表示，并说明是否破坏 domain 一致性。

### 6.1 不要设为非 active

两条理由：

1. **会破坏与 VIC 的逐格一致。** domain 必须保持 2,188,551 格：在线耦合是
   VIC 的 `OUT_GWRECHARGE` 逐格喂给 MODFLOW 的 RCH、再把 RIV+DRN 合并回
   `discharge_mf` 驱动下月 routing。去掉 864,443 格等于**静默丢掉 39.5% 的补给**，
   而且两个模型的格网映射会从"恒等"变成"需要掩膜"，这是结构性倒退。
2. **原作者的设计本来就保留它们为 active。** 论文明说山地块的水头**是**按硬岩
   次生渗透率的 Darcy 流模拟的，只有其上的**上层滞水**（perched water tables）
   不进地下水模型、改由陆面模型当作 storm flow / interflow 处理：

   > "Note that for mountain ranges low permeabilities are calculated that represent the
   > permeabilities of the bedrock... As a result perched water tables that develop in these
   > soils are not included in the simulated lateral groundwater flow. Instead, runoff associated
   > with these perched water tables is taken care of in the land-surface model (PCR-GLOBWB)
   > as storm flow or interflow from the second soil reservoir."

### 6.2 正确的表示是"薄含水层 + 硬岩 K"

- **K 已经是对的**：`ksat_log` 在 99.15% 的缺口格上有值，携带的正是 GLiM/Gleeson 的
  结晶岩、火山岩类渗透率（§2.4）。
- **只有厚度是错的**：应为几十米量级而非 200 m（§3）。
- 因此**唯一要改的是厚度**，K 不动、domain 不动、格数不动。

### 6.3 顺带发现：`SY_FLOOR` 应当只在含水层区生效

原始 PCR 代码 `:189` 的意图是
`ifthenelse(aqdepth > -999.9, max(spe_yi_inp, 0.11), spe_yi_inp)`——
**给水度地板 0.11 只在含水层区抬**。因为 `:94` 的 cover-first bug，它实际上全域生效，
并被我们继承：`mf6_steady_state.py` 的 `build_npf` 里是无条件的
`sy = np.maximum(sy, SY_FLOOR)`。

一旦 §5 第 1 步的回退掩膜存在，这就是**一行修复**，可以恢复原作者写在注释里的意图。
（本次不改。同理，审计 §2.7 记的 BASE_S3 死代码也源自同一个 cover-first bug。）

---

## 7. 复核用的产物

| 产物 | 位置 |
| --- | --- |
| 检查脚本（可复用、无写死路径） | `vic_parameter/scripts/modflow_steadystate/qa_aqdepth_provenance.py` |
| 估计式同一性检验（§3.2b） | `vic_parameter/scripts/modflow_steadystate/qa_aqdepth_estimator_identity.py` |
| 同一性检验结果 | `.../qa/aqdepth_estimator_identity.json` |
| 回退厚度敏感性（§3.6a，闭式，无需跑模型） | `vic_parameter/scripts/modflow_steadystate/qa_aqdepth_fallback_sensitivity.py` |
| 敏感性结果 | `.../qa/aqdepth_fallback_sensitivity.json` |
| **排水高程是否才是控制项（§3.7c）** | `vic_parameter/scripts/modflow_steadystate/qa_drain_elevation_control.py` |
| 排水高程结果 | `.../qa/drain_elevation_control.json` |
| `icelltype 1` 的四次失败尝试（§3.7a） | `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/smoke/{n200,n50,lo1,lo2,wm1,wm2}/` |
| 200 m vs 50 m 对照实跑（§3.6b） | `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/smoke/`（scratch 副本，仓库脚本未改） |
| 出处比对 + 岩性交叉表 + 判据复原 | `vic_parameter/outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/qa/aqdepth_provenance.{json,md}` |
| 判据复原（改用 `dem_min` 的对照） | 同目录 `aqdepth_criterion_mindem.{json,md}` |
| `thickness_05min` 补缺口的统计 | `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/gapfill.json` |
| de Graaf (2015) 全文（文本） | `/lustre/scratch/WUR/ESG/liu297/aqdepth_prov/degraaf2015.txt` |
| slurm 作业 | 42641775 / 42641778 / 42641795 / 42641796（出处比对与判据）、42641797（缺口覆盖统计）、42641813 / 42641820（估计式同一性）、42641855/856/860 / 42641871（回退敏感性）、42641862/863/864（对照实跑）、42641867/870（逐格对比）、42641890/891（icelltype 1 尝试）、42641893（卡住格点诊断）、42641895/42641914（排水高程控制检验） |

脚本用法示例见其 docstring；`--candidate` / `--companion` / `--crosstab` /
`--criterion-surface|floodplain` 都是可重复的通用参数，能直接读 PCRaster `.map`。

## 8. 参考文献

- de Graaf, I. E. M., Sutanudjaja, E. H., van Beek, L. P. H., Bierkens, M. F. P. (2015).
  *A high-resolution global-scale groundwater model.* HESS 19, 823–837.
  <https://doi.org/10.5194/hess-19-823-2015>
- de Graaf, I. E. M., van Beek, R. L. P. H., Gleeson, T., Moosdorf, N., Schmitz, O.,
  Sutanudjaja, E. H., Bierkens, M. F. P. (2017). *A global-scale two-layer transient
  groundwater model.* Adv. Water Resour. 102, 53–67.
- Sutanudjaja, E. H., et al. (2018). *PCR-GLOBWB 2: a 5 arcmin global hydrological and
  water resources model.* GMD 11, 2429–2453. <https://doi.org/10.5194/gmd-11-2429-2018>
- Verkaik, J., et al. (2024). *GLOBGM v1.0: a parallel implementation of a 30 arcsec
  PCR-GLOBWB-MODFLOW global-scale groundwater model.* GMD 17, 275–300.
- *Development of a global 5 arcmin groundwater model (H08-GMv1.0).* GMD 18, 9653, 2025.
- Pelletier, J. D., et al. (2016). *A gridded global data set of soil, intact regolith, and
  sedimentary deposit thicknesses.* JAMES 8, 41–65. 数据：<https://doi.org/10.3334/ORNLDAAC/1304>
- Shangguan, W., et al. (2017). *Mapping the global depth to bedrock for land surface
  modeling.* JAMES 9, 65–88.
- Huscroft, J., Gleeson, T., Hartmann, J., Börker, J. (2018). *GLHYMPS 2.0.* GRL 45, 1897–1904.
- Hartmann, J., Moosdorf, N. (2012). *The new global lithological map database GLiM.* G3 13.
- Zamrsky, D., Oude Essink, G. H. P., Bierkens, M. F. P. (2018). *Estimating the thickness of
  unconsolidated coastal aquifers along the global coastline.* ESSD 10, 1591–1603.
- Fan, Y., Li, H., Miguez-Macho, G. (2013). *Global patterns of groundwater table depth.*
  Science 339, 940–943.（de Graaf 用于挑选最优实现的观测集）
