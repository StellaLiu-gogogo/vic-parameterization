# 裸地 Albedo 与 Nveg 源码追踪

> 状态更新：2026-07-30。源码结论仍有效：VIC使用植被类型特异的albedo；裸地和`Nveg`处理必须在最终组装时显式验证，不从单一网格albedo或动态类别数自行推断。

## 一、目的

本文记录两项会直接影响最终VIC vegetation参数组装的源码结论：

1. Dropper如何处理裸地Albedo；
2. VIC中的`Nveg`如何定义，以及static/dynamic Cv下应如何设置。

本文只记录已经从Dropper脚本和当前VIC源码确认的行为。尚未完成VIC
smoke test的设计选择会明确标记为“待验证”，不能被当作已经锁定的生产规则。

## 二、Dropper的裸地Albedo

### 2.1 最终参数中的处理

Dropper在最终vegetation参数组装阶段，将最后一个植被类型视为裸地，并把其
12个月Albedo全部强制设为`0.2`：

```r
albedo[, , dim(albedo)[3], ] <- 0.2
```

主要证据：

- `Scripts/Generate/VICparameters/vegetation/generateLin.R`第65行；
- `generateVliet.R`和`generateVlietDouc.R`采用相同规则；
- `Scripts/Support/generateFunctions.R`第340–344行的默认参数同样给普通植被
  `0.1`、最后一类裸地`0.2`。

因此，Dropper最终并未使用MODIS估算的裸地Albedo，而是采用全年固定`0.2`。

### 2.2 MODIS Albedo进入最终参数前的处理

Dropper的上游流程仍先按土地覆盖类型聚合MODIS Albedo：

1. `output.sum / output.count`计算类别均值；
2. 有效观测数`<=5`的结果设为缺测；
3. 对每个植被类别汇集数据；
4. 使用低于75%分位数的数据估计均值和标准差；
5. 高于`mean + 4 × sd`的值设为缺测；
6. 后续进行时间和空间插值；
7. 最终组装时再将裸地覆盖为固定`0.2`。

主要证据：

- `Scripts/Transform/MODIS/Spatial_aggregation/spatial_aggregation.R`
  第79–105行；
- `Scripts/Transform/MODIS/NoLandUse_aggregation/spatial_aggregation.R`
  第67–88行。

### 2.3 本工程后续规则

当前全球MCD43A3流程保留了class 16裸地的MODIS观测，没有覆盖为0或0.2。
最终需要保留并比较两套候选：

- `bare_albedo_dropper`：裸地12个月固定`0.2`；
- `bare_albedo_modis`：裸地使用MCD43A3多年static或dynamic Albedo。

在全球覆盖分析和VIC energy-balance smoke test完成前，不锁定最终选择。
需要重点比较能量不收敛次数、净辐射、地表温度、蒸散发和雪过程。

明确禁止把裸地Albedo设置为0。Albedo=0代表完全不反射短波辐射，不是一般
裸地的物理值。

## 三、Nveg的源码定义

### 3.1 Nveg是静态二维参数

VIC从parameter NetCDF读取：

```text
Nveg(lat, lon)
```

`Nveg`没有month或time维度。`drivers/shared_image/src/get_global_domain.c`
第343–365行在初始化阶段读取一次`Nveg`并写入每个location。

因此，即使运行使用dynamic Cv forcing，`Nveg`本身仍是静态参数。

### 3.2 Nveg不包含裸地

VIC内部的活动tile数定义为：

```text
nv_active = Nveg + Nbare
```

证据为`drivers/shared_image/src/vic_alloc.c`第117–135行。

Dropper的自然植被生成规则也是：

```r
Nveg <- sum(Cv[除最后一个裸地类别之外] > 0)
```

证据为：

- `generateLin.R`第76–79行；
- `generateFunctions.R`第384–387行。

因此，对于16个自然类别且class 16为裸地：

```text
Nveg = count(Cv[class 1:15] > 0)
```

不应使用“所有正Cv类别数减1”，因为该写法隐含假设裸地Cv始终大于0；当裸地
Cv等于0时会得到错误结果。

### 3.3 VIC对Nveg与Cv的一致性检查

VIC读取全部`Cv`后，仅为`Cv > 0`的类别建立活动tile映射。对应代码位于
`drivers/shared_image/src/vic_init.c`第1235–1283行。

随后VIC检查：

- 正Cv tile数不能大于`Nveg + Nbare`；
- 正Cv tile数不能小于`Nveg`。

对应代码为`vic_init.c`第1284–1297行。

因此，parameter文件中的`Nveg`必须与用于初始化的正值`Cv`严格一致。

## 四、Static Cv下的Nveg

对于static vegetation：

```text
Nveg(cell) =
    最终static Cv中，非裸地且Cv严格大于0的类别数量
```

需要在计算前应用最终确认的`Cv`最小比例阈值。阈值以下的类别若被归零，就不能
继续计入`Nveg`。

最终QA至少检查：

1. `Nveg == count(Cv_nonbare > 0)`；
2. `0 <= Nveg <= NVEGTYPES - Nbare`；
3. `Cv`闭合；
4. 裸地单独由`Nbare`处理；
5. 所有活动非裸地tile均有合法root参数。

## 五、Dynamic Cv下的Nveg

### 5.1 Nveg不会随forcing变化

VIC在初始化时根据静态`Nveg`分配`veg_con`、状态变量和vegetation history
内存。运行过程中dynamic land-use插件更新`Cv`，但不会重新分配vegetation
tile。

### 5.2 forcing不能引入未分配类别

`plugins/landuse/src/lu_force.c`第69–90行读取dynamic Cv forcing。如果某类别
forcing为正，但该类别在初始化时没有活动映射，VIC会报错：

```text
Vegetation class ... is not allocated, but Cv forcing > 0
```

因此dynamic运行的`Nveg`不能只根据2003年、初始年份或某一个代表年份计算。

### 5.3 正确的概念规则

先计算整个模拟期的类别并集：

```text
potential_class(cell, class) =
    any(Cv(time, class, cell) > final_threshold)
```

然后：

```text
Nveg_dynamic(cell) =
    count(potential_class(cell, nonbare classes))
```

裸地仍不计入`Nveg`。

### 5.4 基础parameter Cv的初始化问题

只有`Nveg`取并集仍不够。VIC初始化映射时还要求对应类别在基础parameter
`Cv`中大于0。如果某类别初始`Cv=0`、以后forcing才变为正，该类别不会得到
映射，forcing阶段会报错。

候选解决办法是：

1. 基础parameter覆盖整个模拟期可能出现的类别并集；
2. 对初始年份为0、未来可能出现的类别设置极小的正占位值；
3. 从模拟第一个时间步就提供dynamic Cv forcing；
4. 在第一次物理计算前用forcing覆盖占位Cv。

该方案尚未完成源码时序确认和smoke test，属于待验证设计，不能直接进入生产。
验证内容包括：

- dynamic Cv forcing是否在第一次水量/能量计算前应用；
- 极小占位值是否影响初始状态分配和Cv归一化；
- 新出现和消失类别的水量、能量及碳状态转移；
- static与dynamic的`Nveg`、`vidx`和`veg_class`映射。

若占位值方案会影响初始化，则需修改VIC初始化逻辑，使tile分配依据显式
potential-class mask，而不是基础Cv是否大于0。任何源码修改都应作为独立分支和
独立测试任务，不能直接修改当前生产VIC。

## 六、当前执行决策

1. 裸地LAI：`0`；
2. 裸地fcanopy：`0`；
3. 裸地Albedo：保留固定`0.2`与MODIS观测两套候选；
4. static `Nveg`：最终非裸地正Cv类别数量；
5. dynamic `Nveg`：全模拟期可能出现的非裸地类别并集数量；
6. `Nveg`始终为二维静态参数；
7. dynamic Cv基础parameter的占位/分配方案必须先完成VIC smoke test；
8. 最终组装器不得沿用“所有正Cv类别数减1”的旧写法。

## 七、源码位置索引

Dropper：

- `/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Generate/VICparameters/vegetation/generateLin.R`
- `/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Support/generateFunctions.R`
- `/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Transform/MODIS/Spatial_aggregation/spatial_aggregation.R`
- `/lustre/backup/WUR/ESG/dropp001/VIC_support/Scripts/Transform/MODIS/NoLandUse_aggregation/spatial_aggregation.R`

当前VIC：

- `/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/02vic_src/drivers/shared_image/src/get_global_domain.c`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/02vic_src/drivers/shared_image/src/vic_alloc.c`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/02vic_src/drivers/shared_image/src/vic_init.c`
- `/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/02vic_src/plugins/landuse/src/lu_force.c`
