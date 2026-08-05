# Cosby 11类缺失 silt 处理方案

> 冻结日期：2026-08-05。适用产品：`vic_soil_fao_wise_cosby_5m_v1`。
> 本文只处理归档11行`cosby.1984.csv`没有纯`silt`水力参数的问题，不改变其他
> 11类的历史数值。

## 1. 证据边界

- 归档USDA分类器包含12个几何多边形，包括`silt`。
- 归档生产查表只有11行，没有`silt`。
- 早期Cosby派生陆面参数表通常覆盖11个USDA类别；后续Noah等实现才补入`silt`，
  且后续文献未找到该精确补充值的可靠原始出处。
- VIC 4文档及后续全球VIC产品存在完整12类Schaake/VIC查表，但整张表与本归档
  11类表数值不同，不能称为对缺失一行的无缝补全。
- 已保存0.5° topsoil分类中纯`silt`数量为0；这不能证明原生5′分类中也为0。

## 2. 互斥方案

| ID | 处理 | 历史兼容性 | 优点 | 风险 | 建议用途 |
|---|---|---:|---|---|---|
| `strict_missing` | 纯`silt`保持缺测并强制失败 | 最高 | 不引入无证据数值 | 无法形成完整产品 | 分类审计默认门禁 |
| `inherit_silt_loam` | 复制归档`silt loam`全部参数 | 中 | 与部分Noah历史扩展思路接近 | 纯`silt`与`silt loam`物理差异被忽略；并非归档规则 | 敏感性试验 |
| `vic12_silt_only` | 只引入VIC/Schaake 12类表的`silt`行 | 中低 | 有现成VIC参数 | 混合两张来源和尺度明显不同的表；界面不连续 | 敏感性试验 |
| `continuous_cosby_local` | 使用实际sand/silt/clay按Cosby连续回归计算 | 中 | 物理输入连续、无需虚构类别继承 | 与其余11类离散查表的方法不完全一致 | **主候选的条件式补充方案** |
| `nearest_legacy_class` | 按纹理中心距离映射到最近11类 | 低 | 实现简单 | 距离度量和中心点任意，可能产生边界跳变 | 不推荐 |
| `replace_full_vic12` | 全部类别改用完整VIC/Schaake 12类表 | 无 | 内部表一致且覆盖完整 | 不再是FAO/WISE历史兼容路线 | 独立方法敏感性产品 |

## 3. 冻结决策

1. tile和全球分类审计首先采用`strict_missing`，输出纯`silt`数量、active-mask数量、
   经纬分布和相邻类别。
2. 若active mask内纯`silt`为0，正式历史路线不启用任何补充方案。
3. 若数量大于0，主候选采用`continuous_cosby_local`，但必须输出
   `hydraulic_source_flag=silt_continuous_cosby`，并单独报告其面积比例和参数跳变。
4. 同时生成`inherit_silt_loam`与`vic12_silt_only`的参数差异诊断，不生成完整VIC
   产品，除非后续明确要求敏感性模拟。
5. `replace_full_vic12`必须使用独立product ID，禁止仍称作历史兼容版本。

## 4. 参考来源

- Cosby et al. (1984), *Water Resources Research*, 20(6), 682–690,
  https://doi.org/10.1029/WR020i006p00682
- VIC 12类表的公开复现：Chaney et al.相关全球VIC参数产品，
  https://pmc.ncbi.nlm.nih.gov/articles/PMC8357956/
- Noah默认表来源演变审计：Dai et al. (2019),
  https://doi.org/10.1016/j.geoderma.2016.09.022
- 本地归档：`vicsoil_global/soilprogram/source.usda.triangle.zip.gz`、
  `cosby.1984.csv`历史副本及`texture2prop.awk`。
