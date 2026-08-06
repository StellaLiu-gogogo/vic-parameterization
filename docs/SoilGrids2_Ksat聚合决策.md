# SoilGrids2 Ksat空间聚合决策

## 决策

5′主产品的`Ksat`采用子格点面积加权算术平均。同一VIC格点内的高分辨率
土柱对垂向通量是并联支路，在相同水力梯度假设下，面积平均通量对应算术平均
conductivity。几何和调和平均保留为诊断变量，不作为主产品值。

## 全球证据

303个10° candidate tile的active-mask QA共包含6,172,341个有效layer-cell：

| 比值 | 全球加权均值 | 全球最小 | 全球最大 |
|---|---:|---:|---:|
| geometric / arithmetic | 0.9959999 | 0.6090997 | 0.9999727 |
| harmonic / arithmetic | 0.9920490 | 0.3536903 | 0.9999454 |

全球均值差异小，但局地异质性强的格点差异显著。因此正式QA必须继续输出
`Ksat_geometric/Ksat`和`Ksat_harmonic/Ksat`的极端值地图。

## 语义限制

该决策是尺度聚合假设，不表示Cosby PTF本身已经水文验证。后续water-balance或
runoff验证可将几何/调和版本作为敏感性试验，但不得覆盖算术平均prior。
