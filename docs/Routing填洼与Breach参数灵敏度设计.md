# Routing填洼与Breach参数灵敏度设计

> 状态更新：2026-07-30。104个单因子pilot、48个组合和全球候选QA均已完成；当前决定保留baseline参数，本文后续内容作为完整实验记录。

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

## 第一阶段结果（2026-07-29）

8个区域、13个参数组共104个任务均成功完成。以下数值是8个核心区的简单平均；
`zero direction`为8区合计，因此只能用于候选间相对比较，不能解释为全球出口数。

| 候选 | 平均被修改格点比例 | 平均绝对高程改变量 | 相对基准D8变化 | zero direction |
|---|---:|---:|---:|---:|
| baseline | 14.15% | 12.52 m | 0 | 1,205 |
| dist=25 | 14.17% | 12.52 m | 0.025% | 1,205 |
| dist=50 | 14.15% | 12.52 m | 0.006% | 1,205 |
| dist=200 | 14.15% | 12.52 m | 0.006% | 1,205 |
| max_cost=25 | 15.38% | 12.88 m | 1.98% | 1,204 |
| max_cost=50 | 15.11% | 12.80 m | 1.38% | 1,205 |
| max_cost=250 | 13.30% | 12.00 m | 1.44% | 1,205 |
| max_cost=500 | 12.44% | 11.22 m | 2.82% | 1,205 |
| flat=0 | 2.94% | 0.74 m | 14.28% | 27,869 |
| flat=0.0001 | 14.15% | 12.51 m | 0.041% | 1,205 |
| flat=0.01 | 14.19% | 12.55 m | 0.21% | 1,205 |
| no_fill | 6.47% | 0.95 m | 8.53% | 2,644 |
| min_dist | 11.55% | 9.40 m | 4.96% | 1,208 |

由此得到的阶段性判断：

- `flat_increment=0`会产生约2.8万个无方向格点，且D8变化达到14.3%，淘汰；
  正的平地微增量是必要的。
- `flat_increment=0.0001`与基准几乎相同，但人为梯度小一个数量级，进入第二阶段。
- `dist=25–200`在试验区内几乎不敏感。较短的25格搜索半径进入第二阶段，但
  全球试验仍需检查是否遗漏少量需要更长breach的地形。
- `max_cost=25/50`造成更多填高和更多地形修改，不进入第二阶段。
- `max_cost=250/500`减少总体地形修改，却允许更深的局地切割；例如部分区域的
  最大降低幅度明显超过基准。因此二者仅作为边界候选，不能仅凭平均改变量选优。
- `min_dist`明显减少地形修改，但约5%的D8方向改变，值得进一步测试。
- `no_fill`保留更多sink并改变8.5%的D8方向。它保留为内流区诊断边界，不作为
  当前首选生产配置。

原始逐区域统计见
`diagnostics/routing_breach_sensitivity/pilot_summary.csv`，汇总图见
`figures/routing/breach_sensitivity/pilot_summary.png`。

## 第二阶段组合设计

第二阶段仍先在同样8个带缓冲窗口运行，不直接开始全球生产：

| case | dist | max_cost | flat_increment | fill | min_dist | 用途 |
|---|---:|---:|---:|---|---|---|
| baseline | 100 | 100 | 0.001 | 是 | 否 | 现有strict基准 |
| conservative | 25 | 100 | 0.0001 | 是 | 否 | 更局地、较弱人为坡度 |
| balanced_250 | 25 | 250 | 0.0001 | 是 | 否 | 减少fill但限制深切割 |
| aggressive_500 | 25 | 500 | 0.0001 | 是 | 否 | breach较强的上限 |
| min_dist_250 | 25 | 250 | 0.0001 | 是 | 是 | 最短路径约束 |
| no_fill_diag | 25 | 100 | 0.0001 | 否 | 否 | 内流区诊断边界 |

只有通过空间图、主干流路径、内陆盆地和深切割极值检查的2–4个组合，才进入
全球候选。最终生产参数在全球QA结束前保持未决定状态。

## 第二阶段结果（2026-07-30）

48个组合任务均成功完成。8区平均结果如下：

| 候选 | 修改格点比例 | 平均绝对高程改变量 | 相对基准D8变化 | zero direction |
|---|---:|---:|---:|---:|
| baseline | 14.15% | 12.52 m | 0 | 1,205 |
| conservative | 14.17% | 12.51 m | 0.056% | 1,205 |
| balanced_250 | 13.40% | 12.00 m | 1.40% | 1,205 |
| aggressive_500 | 12.76% | 11.26 m | 2.49% | 1,205 |
| min_dist_250 | 9.52% | 6.50 m | 7.02% | 1,209 |
| no_fill_diag | 6.47% | 0.95 m | 8.56% | 2,646 |

空间图揭示了平均值掩盖的风险：

- `min_dist_250`在刚果核心窗口改变约14.8%的D8，并形成大面积放射状地形
  重塑；在Amazon、Indus等区域局地下切约884–1039 m。该方案淘汰。
- `aggressive_500`比`balanced_250`改动范围更广，多个区域的最大下切达到
  约251–473 m，而相对基准D8变化接近后者两倍。该方案不进入全球阶段。
- `no_fill_diag`继续只作为内流区诊断边界，不进入全球阶段。
- `conservative`与基准几乎一致，可检验把搜索距离从100格缩到25格、同时把
  人为平地梯度降低一个数量级是否能保持全球拓扑。
- `balanced_250`减少被填高区域，但允许比基准更深的局部breach，是需要重点
  检查河网收益与地形代价的第二候选。

区域空间图位于`figures/routing/breach_sensitivity/combinations/`。全球阶段只
生成`conservative`和`balanced_250`两套新候选，并与已有strict baseline比较；
在完成全球拓扑、主要流域、内流区、海岸及HydroSHEDS一致性QA前不确定最终参数。

## 全球候选QA与阶段决定（2026-07-30）

全球QA使用2,188,551个active格点，并直接从Whitebox D8构造下游图。所有候选
均满足：

- D8编码合法；
- active格点没有流向domain外部；
- 没有多格环路；
- 非海岸出口均为9个；
- 日期线边缘出口均为16个（日期线周期修复仍作为独立后处理）。

结果如下：

| 候选 | 相对baseline D8变化 | 出口总数 | 与HydroSHEDS官方5′相同链接 | 一致率 |
|---|---:|---:|---:|---:|
| baseline | 0 | 20,369 | 938,613 | 42.8874% |
| local_search：只改dist=25 | 1,519（0.0694%） | 20,369 | 938,639 | 42.8886% |
| conservative | 1,932（0.0883%） | 20,370 | 938,703 | 42.8915% |
| balanced_250 | 33,416（1.5269%） | 20,376 | 938,394 | 42.8774% |

地形与出口细节：

- `local_search`仅有1,255格的breached DEM与baseline不同，但59个海岸出口
  消失、另59个邻近海岸格成为出口；独立参考只净增加26条相同链接。
- `conservative`相对baseline的平均绝对高程差仅0.0033 m，但因降低
  `flat_increment`，60个出口新生、59个出口消失，主要位于加拿大北极群岛；
  独立参考净增加90条相同链接，证据不足以支持这批海岸位移。
- `balanced_250`相对原DEM最大下切247.48 m，位置约为
  100.375°E、25.125°N；它改变更多D8且对官方5′参考的一致性反而降低。
- baseline本身相对原DEM最大填高达1,350.25 m（约89.375°E、42.625°N）。
  这说明`fill=true`仍会显著修改封闭盆地，但`no_fill`试验产生更多sink和大范围
  D8变化，因此不能仅凭最大填高取消fill。

### 阶段决定

strict的“5′ DEM直接生成D8”路线继续使用原baseline：

```text
dist=100
max_cost=100
flat_increment=0.001
fill=true
min_dist=false
```

理由不是baseline已被证明为理论最优，而是所有替代候选都没有表现出足够明确的
河网收益来抵偿新增的海岸出口移动或深切割。`local_search`、`conservative`、
`balanced_250`产物保留为可复核的敏感性结果，不作为当前生产配置。

这一决定只锁定breach/fill参数。以下工作继续独立处理：

1. 对6个证据明确的日期线格点做周期DEM推断修复；
2. 选择并应用最小有效routing坡度；
3. 将strict 5′ DEM-D8路线与HydroSHEDS 30″主流路径聚合路线进行最终比较；
4. 在正式routing NetCDF上运行主要流域路径、汇流面积、UH和VIC smoke test。

全球机器报告为
`diagnostics/routing_breach_sensitivity/global_candidates.json`；全球及八个区域
地图位于`figures/routing/breach_sensitivity/global_candidates/`。早期使用错误
栅格行方向的QA报告已隔离到`failed_attempts/qa_bad_raster_orientation/`，不得
用于解释结果。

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
