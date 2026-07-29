# Routing填洼与Breach参数灵敏度设计

## 目的与保护原则

现有strict路线在5′ masked DEM上运行：

```text
BreachDepressionsLeastCost
dist=100
max_cost=100
flat_increment=0.001
fill=true
```

WhiteboxTools帮助将这些参数定义为搜索距离、最大breach cost、平地微增量和
剩余洼地填充开关，但没有说明这组值对全球5′河网最优。所有灵敏度产物只写入
`vic_parameter/work/routing_breach_sensitivity/`，不修改strict目录和旧routing。

## 参数含义

- `dist`：breach路径最大搜索距离，单位为格点。5′网格上100格可达约
  500–900 km，已不是局部尺度。
- `max_cost`：允许的最大breach cost。它限制为打通洼地需要改变地形的代价。
- `flat_increment`：Whitebox为平地引入的极小高程梯度。它可能改变大面积
  平原、湖区和三角洲的D8方向。
- `fill`：对未能breach的剩余洼地进行填充。关闭后可能保留真实内流区，也可能
  留下大量非预期sink。
- `min_dist`：优先最短breach路径的可选开关；现有基准未启用。

## 第一阶段：单因素筛选

保持其他参数为基准值，一次只改变一个因素：

| 组 | 候选 |
|---|---|
| 基准 | `dist=100, max_cost=100, flat_increment=0.001, fill=true` |
| dist | 25、50、200 |
| max_cost | 25、50、250、500 |
| flat_increment | 0、0.0001、0.01 |
| fill | false |
| min_dist | true |

共13个候选。先在带缓冲区的Amazon、Congo、Nile、Mississippi、Yangtze、
Ganges–Brahmaputra、Indus、Mekong窗口运行；统计只使用内部核心区，避免裁剪
边界影响。

## 第二阶段：少量组合

第一阶段每个因素只保留1–2个合理水平，再组合成不超过6个全球候选。不会运行
13个候选的全因子组合。

## 强制QA

每个候选必须报告：

1. breached DEM相对原DEM的修改格点数、降低/抬升幅度及空间分布；
2. D8方向相对基准改变数量和偏转角；
3. outlet总数、海岸出口、内陆出口和日期线出口；
4. 多格环路、非法下游、流域断裂；
5. 主要流域最终河口、主干流路径和汇流面积单调性；
6. 与HydroSHEDS 30″主流路径和官方5′方向的一致率；
7. Cartopy全球图与八个重点流域放大图。

候选不能仅因为“出口更少”而胜出；过强breach可能错误打通真实内流盆地，过强
fill也可能移动分水岭。最终选择需要同时考虑河网精度和地形修改幅度。
