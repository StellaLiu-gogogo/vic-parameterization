# Natural Root-A / Root-B 全球 QA 与主产品建议

> 日期：2026-08-13  
> 状态：数值 QA 通过；建议 Root-B 作为科学主产品，Root-A 作为 legacy 敏感性对照。

> 2026-08-18 更新：Root-B 已进入实际 NAT-S bundle 并完成 Gate E1 五站点短期
> smoke；water balance 通过，但该 smoke 没有包含 Root-A 同 forcing 对照，且
> 森林+积雪站点存在未解释 energy residual。因此 Root-B 仍是科学主候选，尚未
> 因物理 smoke 而升格为唯一正式默认。

## 1. 对比边界

两套 root 使用相同的 final SoilGrids2/Cosby residual soil v10、相同的
static VIC14 Cv 和相同的 active domain。因此本次差异只来自 root 参数化。

- Root-A：旧5′ class-constant 兼容基线，第三层 root fraction 全部为0；
- Root-B：Zeng (2001) vegetation-specific 累积根分布，按当地三层
  soil thickness 积分，丢弃 soil bottom 以下的根后对 profile 内部分归一化。

机器验收：
`manifests/verification/root/root_a_b_soil_v10_comparison_v1.json`。
验收图：`figures/natural/root_a_b_v1/`。

## 2. 数值门禁

- active cells：2,188,551；
- Cv closure 错误：0；
- 负 root depth/fraction：0；
- Root-A fraction-sum 错误：0；
- Root-B fraction-sum 错误：0；
- Root-A dominant tile 总 root depth 超过 final soil profile：6 cells，
  占 active cells 的 0.000274%。

这表明旧 Root-A 与 final soil v10 并没有大范围几何冲突。早先基于旧
soil 得到的 32,350 cells 不应再用于描述 final soil v10。

## 3. Root-B 带来的主要物理变化

dominant tile 的 Root-B minus Root-A 第一层 root fraction：

- 全球均值 +0.0399；
- median 0（包含大量 barren cells）；
- p05 = -0.1225；p95 = +0.3512；
- 范围 -0.1226 至 +0.4129。

各类全球平均三层 root fraction：

| VIC class | Root-A | Root-B | Root-B soil-bottom以下根比例均值 |
|---|---:|---:|---:|
| 1 evergreen needleleaf | 0.300 / 0.700 / 0 | 0.688 / 0.297 / 0.015 | 0.021 |
| 2 evergreen broadleaf | 0.300 / 0.700 / 0 | 0.632 / 0.353 / 0.014 | 0.039 |
| 3 deciduous needleleaf | 0.300 / 0.700 / 0 | 0.703 / 0.260 / 0.037 | 0.058 |
| 4 deciduous broadleaf | 0.300 / 0.700 / 0 | 0.649 / 0.342 / 0.009 | 0.014 |
| 5 mixed forest | 0.300 / 0.700 / 0 | 0.580 / 0.404 / 0.016 | 0.029 |
| 6 closed shrub | 0.600 / 0.400 / 0 | 0.631 / 0.355 / 0.014 | 0.028 |
| 7 open shrub | 0.700 / 0.300 / 0 | 0.663 / 0.305 / 0.031 | 0.080 |
| 8 woody savanna | 0.700 / 0.300 / 0 | 0.710 / 0.278 / 0.012 | 0.017 |
| 9 savanna | 0.600 / 0.400 / 0 | 0.675 / 0.307 / 0.017 | 0.035 |
| 10 grassland | 0.800 / 0.200 / 0 | 0.759 / 0.232 / 0.009 | 0.010 |
| 12 cropland | 0.800 / 0.200 / 0 | 0.679 / 0.319 / 0.002 | 0.002 |
| 13 urban provisional | 0.800 / 0.200 / 0 | 0.680 / 0.318 / 0.003 | 0.003 |

Root-B 对 forest 的改动最大：第一层增加约 0.28--0.40。对 crop/urban
则从第一层向第二层转移约0.12。这将直接影响干旱响应、蒸腾、
soil moisture 和 latent heat，必须用严格能量平衡 smoke 验证。

## 4. soil-bottom 以下根的诊断

dominant tile 的 Zeng ecological root fraction below final VIC soil：

- mean 0.0255；median 0.00357；
- p95 0.1353；maximum 0.1405。

高值主要出现在高纬和 open-shrub 区。Root-B v1 不将这些不可达根强行塞入
最底层，而是丢弃后对 soil profile 内部分归一化。这比 VIC 默认的
“深层不可达根全部推入最底层”更符合当前 soil storage 约束。

## 5. 建议

### 科学主候选：Root-B

理由：

1. vegetation-type-specific，有全球观测文献依据；
2. 与 final soil v10 的当地三层厚度一致；
3. 显式使用第三层，而非旧参数的全部0根；
4. 显式记录并处理 soil-bottom 以下不可达根；
5. 数值门禁全部通过。

### 必须保留：Root-A

Root-A 是稳定的 legacy-compatible control，可用于判断 smoke 中的差异究竟来自
soil/pipeline 还是 root physics。它不应删除，也不应被描述为科学最优根系产品。

## 6. 运行决策门禁

建议同时组装 NAT-S-RootA 和 NAT-S-RootB，但按以下次序运行：

1. 两者 initialization/single-cell 门禁；
2. 代表流域与极端区域短期 smoke；
3. 1979 global full-year；
4. 比较 transpiration、soil moisture、latent heat、runoff/baseflow、
   `OUT_ENERGY_ERROR` 和温度求根收敛；
5. 若 Root-B 无系统性不收敛或明显非物理偏差，将 Root-B 设为正式默认；
   否则 Root-A 继续作为稳定 baseline，Root-B 进入调参分支。

class 13 urban 的 crop analogue 仍是 provisional 设置，但它同时存在于两套路线，
不阻塞此次 Root-A/Root-B 对照。
