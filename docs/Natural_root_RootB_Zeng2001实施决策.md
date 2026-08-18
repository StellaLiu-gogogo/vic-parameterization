# Natural Root-B：Zeng (2001) 实施决策

## 结论

Zeng (2001) 比旧 Root-A 更适合作为 natural run 的科学主候选，因为它基于全球根系观测，提供 IGBP vegetation-type-specific 的垂向根分布，并能用于任意数量的 soil layers。当前 MODIS `LC_Type2` 到 VIC14 的前10个自然植被类型与 IGBP 类型基本直接对应。

Root-A 不删除：它是旧5′流程的兼容基线。正式对比应为 Root-A 与 Root-B 使用完全相同的 soil、Cv、LAI、albedo、fcanopy 和 forcing。

## 公式

累计根比例：

`Y(d) = 1 - 0.5 * [exp(-a*d) + exp(-b*d)]`

`d` 为自地表向下的深度（m），`a/b` 为 vegetation-type-specific 系数（m-1）。某层 `[z_top,z_bottom]` 的原始根比例为 `Y(z_bottom)-Y(z_top)`。

## 为什么不能把完整生态根深直接交给 VIC

VIC `calc_root_fraction.c` 会把超出模拟 soil column 后尚未分配的根比例累加到最底层，然后将三层比例重新归一化。它不会增加 soil water storage，也不代表根真实进入更深土壤。

因此在薄土区直接使用完整 Zeng profile 会人为增加最底层取水权重。Root-B 采用：

1. 以最终 soil 产品的三个 layer thickness 定义局地界面；
2. 积分 Zeng 累积曲线得到三个 layer 内的根比例；
3. 丢弃 soil bottom 以下的不可达比例；
4. 将 soil profile 内的比例归一化为1；
5. 将 `root_zone_depth` 写成局地三个 soil-layer thickness，使 VIC 的再次离散严格回到同样的 layer fractions。

这使 Root-B 成为 **soil-dependent product**。在最终 soil 路线确定前，只锁定系数和算法，不生成最终全球 Root-B。

## 分类边界

- classes 1–10：使用 Zeng IGBP 对应系数；
- class 11 wetland：当前 `Cv>0.001` tile 为0，暂不生成有效 root；
- class 12 crop：使用 IGBP cropland 系数；
- class 13 urban：Zeng 没有真实 urban root physics；临时候选沿用 crop analogue，仅用于与旧流程兼容，必须单列敏感性/最终决策；
- class 14 barren：在当前 VIC parameter 结构中是最后一个 `Nbare` tile，保持零 root。不能使用论文中 IGBP barren/sparse-vegetation 系数，否则会把 VIC bare tile 改成 vegetated tile。

## Root-A 与 Root-B 验收比较

必须输出：

- 每类三层 root fractions 的全球分布和统计；
- 可达累计根比例 `Y(soil_bottom)`，表示有多少生态根分布落在模拟 soil profile 内；
- 被截断的 below-soil fraction；
- Root-B 与 Root-A 每层 fraction difference；
- 各重点流域、气候区和 thin-soil/high-latitude 区域图；
- transpiration、soil moisture、latent heat、runoff/baseflow、energy error 的 smoke-test 差异。

## 尚未决策

- urban 在 natural run 中保留 legacy-compatible tile，还是映射为潜在自然植被；
- 是否为 wetland 寻找独立 root parameter（当前 class 为空，不阻塞 baseline）；
- 最终采用哪套 soil 产品；Root-B 必须在该决定后分别生成并比较；
- Root-B 是否成为正式主产品，应由 representative-basin 和全球短期 smoke test 决定，而不是仅凭方法年代或直觉决定。

