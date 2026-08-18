# Natural dynamic vegetation、Cv/Nveg 与 1979–2002 回填契约

## 1. 为什么要拆成三种试验

VIC-WUR 对“动态植被”有两条完全不同的代码路径，不能笼统地叫作一个
dynamic run：

1. `FROM_VEGHIST` 只覆盖 LAI、fcanopy 和 albedo；
2. `LANDUSE_FORCE TRUE` 通过 land-use plugin 更新 Cv，并迁移各 tile 中的
   water、snow、carbon 和 energy state。

因此 natural 验证锁定为三层：

- **NAT-S**：静态 Cv + 12月气候态 LAI/fcanopy/albedo；
- **NAT-P**：静态 Cv + 逐月动态 LAI/fcanopy/albedo（只测试物候变化）；
- **NAT-PCV**：逐月动态 LAI/fcanopy/albedo + 逐年动态 Cv（同时测试
  land-cover change 和状态迁移）。

NAT-S 是第一套正式 baseline；NAT-P 在 NAT-S 通过后运行；NAT-PCV 必须在
land-use conservation/restart smoke 通过后才能升格为正式实验。

## 2. 源码事实

权威源码为 `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`，branch
`modflow_coupled`，commit `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`。

- `drivers/image/src/vic_force.c:271--367` 首先以 parameter climatology 初始化，再从
  veg-history forcing 覆盖 LAI/fcanopy/albedo。
- 该路径不读 NDVI；NDVI 只是生成和 QA fcanopy 的上游观测。
- displacement 和 roughness 仍来自 parameter 中的12月 library，不会被
  veg-history 替换。
- image driver 要求每个 forcing 文件的时间步与 snow timestep 相同。当前
  WFDE5/VIC 设计是 daily，所以月度 vegetation 值必须在每年 forcing 文件中
  按日重复；不能只写12条月记录。
- `plugins/landuse/src/lu_force.c` 只能更新 parameter 初始时已分配的 tile。
  未分配 class 在 forcing 中出现 `Cv>0` 会直接 `log_err`。
- `plugins/landuse/src/lu_apply.c` 对新 Cv 归一化，并调整水、雪、碳与热状态。
  因此 NAT-PCV 不是单纯的面积权重替换。

## 3. Cv、Nveg 和 tile allocation

锁定 Cv 来源为 LC_Type2 的 VIC14 映射：排除 raw class 0 water，保留
`Cv>0.001`，其余置0后对逐年 terrestrial Cv 归一化。

这意味着水陆混合格中的 `Cv` 是“陆地部分内部的相对比例”，不是占整个
5′经纬格的绝对比例。例如 water=0.3、forest=0.42、grass=0.28，写入
VIC 后 forest=0.6、grass=0.4。当前未启用 lake model，被排除的水面不会
变成一个 open-water vegetation tile。

domain-inactive 水格的 Cv 写 `_FillValue`。但 canonical domain 中存在约1.4万个
active cell 被 MODIS 判为无 terrestrial Cv：这些格点无法归一化，当前仍是
bundle blocker。在完成与 coastline、inland water、routing 和 soil mask 的重叠审计前，
禁止默认填成 barren，也禁止悄然从 domain 删除。

当前存储状态必须明确区分：

- 旧5′ parameter：20年始终无 terrestrial Cv 的 `13,529` 个格全部填为
  class 14 barren `Cv=1`，其他class为0，且其中 `13,517` 个 `Nveg=0`；
- 新 static/dynamic Cv：这些格的14个class全部为 NaN/`_FillValue`，还没有
  实施 fallback；
- 新 LAI/fcanopy/albedo：因为使用 Cv-union mask，这些格目前也全部为
  NaN/`_FillValue`；
- 当前1979 veghist pilot会忠实复制上述缺测，所以只能验证I/O、时间轴与
  压缩，不得标记为 runnable final forcing。

### 3.1 Canonical active-water 最终 fallback 决策（2026-08-13）

负责人决定保留 canonical active domain，不从 domain/routing 中删除这些格点。
每个年份中，若 active cell 没有 finite positive terrestrial composition，则显式写为：

- VIC class 14 barren `Cv=1`；
- classes 1–13 `Cv=0`；
- `Nveg=0`（bare tile 不计入 Nveg）；
- static Cv 中仍无有效 terrestrial composition 的 active cell 使用相同规则。

该规则是 canonical-domain numerical compatibility fallback，不得解释为 MODIS 观测到的
barren，也不代表 lake physics。新产品必须保留 `cv_barren_fallback_flag`，并将
“每个 active cell 的 Cv finite、nonnegative 且和为1”设为硬门禁。

与之配套的 bare canopy 候选锁定为 LAI=0、fcanopy=0、albedo=0.2。albedo=0.2
是旧流程/Dropper 的 bare compatibility 常数，必须标记为fallback，不冒充 MODIS
water/barren 观测。修正 Cv 后需重新生成受影响的 static/dynamic
LAI/fcanopy/albedo 和正式 veghist。

- NAT-S/NAT-P：parameter 使用 2003–2022 static climatological Cv；
- NAT-PCV：parameter 的静态 `Nveg` 和 tile allocation 使用 2003–2022 所有年份
  `Cv>0` 的 class union；
- `Nveg` 是二维静态分配信息，不随年份变化；运行中变化的是已分配
  tile 的 `Cv`；
- union tile 即使在 start year `Cv=0`，也必须有完整 root、LAI、fcanopy、
  albedo 和 vegetation-library 值。

## 4. 1979–2002 规则

MODIS 观测从2003年开始。根据负责人“保持原状，不做线性外推”的决定，
早期不制造趋势：

- LAI/fcanopy/albedo：1979–2002 每年重复 2003–2022 的12月气候态；
- Cv：1979–2002 每年重复 2003–2022 static climatological Cv；
- 2003–2022：NAT-P/NAT-PCV 使用已验收的真实逐月 canopy 和逐年 Cv；
- 不做线性趋势外推，不倒序复制2003年的逐月异常，也不将月气候态平均成
  无季节变化的年常数。

这是“季节性保留、年际异常为零”的 backcast，必须在 NetCDF 属性和 manifest
中标记为 reconstructed，不得标记为 observed。

## 5. 文件接口

### 5.1 Vegetation history

VIC image driver 按 `<prefix><year>.nc` 逐年打开文件。每年文件必须使用：

- `time, veg_class, lat, lon`；
- daily `time`，calendar 与 VIC global configuration 完全一致；
- `LAI`、`fcanopy`、`albedo` 可合并在同一文件；
- global parameter 中三个 `FORCE_TYPE` 可指向同一 prefix；
- 按日重复当月值，不在月与月之间做线性插值。

### 5.2 Annual Cv forcing

- 每年一个 `<prefix><year>.nc`；
- `coverage(time,veg_class,lat,lon)`，每年一条记录；
- `PLUGIN_FORCE_TYPE CV coverage YEAR <prefix>`；
- 所有 active cells 的 Cv 和为1；
- annual Cv 不做月间插值，在新年第一个 forcing 时刻更新。

## 6. 必须通过的 QA/smoke gates

1. 逐年文件 time/calendar 与 daily snow timestep 一致；
2. union active tile 的所有 vegetation-history 记录 finite，范围合法；
3. 1979–2002 同一月在不同年完全一致，且与 static climatology 一致；
4. 2003–2022 按日值与对应月的已验收 dynamic 产品一致；
5. NAT-P 单格/小区域 strict-energy smoke 通过后才进行全球；
6. NAT-PCV 额外检查 land-use apply 前后水、热、雪与碳守恒，以及 restart
   断点前后一致性。

## 7. 当前定位

本文件锁定接口和回填规则，但不宣布 NAT-PCV 已验收。第一套可运行
natural bundle 优先 NAT-S；这能把 soil/root/energy-balance 问题与 land-use state
transfer 问题分离。
