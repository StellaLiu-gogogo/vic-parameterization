# 新任务 Prompt：Human-impact crop、MIRCA、irrigation 与 crop calendar 生产线

请在以下工程中继续开发 human-impact crop parameterization：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter`

## 总原则

- 不得修改、覆盖或删除 `/lustre/nobackup/WUR/ESG/liu297/vic_global` 中任何既有参数、forcing、结果或旧代码。
- 所有新代码、文档、manifest、中间结果、QA和最终产品必须写入 `vic_parameter` 内部。
- 不使用 Marin 的文件、代码或结果作为来源、参考或验证基准；他的相关成果来源于Liu的工作。
- 可以只读参考 Liu 自己的旧工作：
  - `/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/08HumanImpact`
- 可以只读审计当前 VIC-WUR 源码：
  - `/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/99VICWUR`
  - 如果存在更新的实际运行源码，应先比较版本并记录commit/差异，再决定权威源码树。
- 必要时可以追踪 Dropper 的原始0.5°方法，但不得把其0.5°产物直接插值当5′正式产品。
- 优先Python；大内存或长任务提交Slurm；NetCDF无损压缩；每个生产阶段生成cartopy全球图和重点农业区局部图。
- 不自动删除原始数据。只有在中间产物完整、checksum和QA通过且用户明确同意后，才可清理。
- 任何会改变科学定义的含糊点都必须向用户确认，不得自行猜测。

开始前必须完整阅读：

- `vic_parameter/docs/HumanImpact_crop_MODIS_MIRCA与crop_calendar设计.md`
- `vic_parameter/docs/Natural参数Bundle组装契约.md`
- `vic_parameter/docs/decisions.md`
- `vic_parameter/docs/LAI_NDVI_VIC14正式验收.md`
- `vic_parameter/docs/裸地Albedo与Nveg源码追踪.md`

## 项目目标

建立共享同一cropland总面积基础的两个human-impact crop版本：

### Version A：management-only，不运行WOFOST

候选的三个crop vegetation tiles：

1. rainfed crop；
2. irrigated non-paddy crop；
3. irrigated paddy crop。

该版本用于明确研究灌溉management、paddy、water-use、dam和routing耦合的影响。

### Version B：有限WOFOST crop groups

运行WOFOST并考虑crop calendar，但只建立有明确calendar差异和参数支持的有限crop groups。不同subcrop/season可以成为不同crop classes并映射到相同vegetation tile；禁止仅因为MIRCA有23个名称就无证据地建立23或46个vegetation tiles。

两个版本必须从同一个审计通过的MODIS–MIRCA cropland master dataset派生，保证cropland总面积一致。

## 第一阶段：只读源码与数据契约审计

在写生产代码前，完成并记录：

1. 权威VIC-WUR源码版本、branch和commit。
2. 完整追踪以下配置组合的执行路径：
   - IRRIGATION=TRUE、WOFOST关闭；
   - IRRIGATION=TRUE、WOFOST开启、WOFOST_DIST_SEASON=FALSE；
   - IRRIGATION=TRUE、WOFOST开启、WOFOST_DIST_SEASON=TRUE。
3. 明确每种组合是否读取或使用：
   - `Cc`；
   - `crop_veg_class`；
   - `plant_day/harvest_day`；
   - `paddy`；
   - vegetation `Cv`；
   - soil moisture、WOFOST management irrigation和irrigation efficiency。
4. 明确paddy与non-paddy需水、施水和土壤/积水层行为的源码差异。
5. 验证多个crop classes映射到同一个vegetation tile时的面积、LAI、root和irrigation累加行为。
6. 写中文源码审计文档，带绝对文件路径和行号。

在该阶段完成前，不得锁定Version A接口或Version B类别。

## 第二阶段：MODIS–MIRCA逐格点面积比较

已有第一轮诊断表明全球总量接近但逐格点差异明显。必须重新做正式、公平、可复现的比较。

### MODIS输入

使用LC_Type2原始类别或当前生产线中尚未合并的中间产品，分别提取：

- raw class 12 cropland；
- raw class 14 cropland/natural mosaic；
- raw 12 + raw 14；
- mosaic采用25%、50%、75% crop share的敏感性。

不得只使用已经合并的VIC14 class 12而不说明mosaic假设。

### MIRCA输入

使用Liu目录中的MIRCA-OS原始5′数据，审计：

- 23 crop classes；
- irrigated/rainfed；
- 2000、2005、2010、2015；
- monthly growing area；
- subcrop/multiple seasons；
- crop calendar；
- maximum monthly和annual harvested产品。

主要土地占用比较量必须从monthly data重算：

`max_month(sum(all crops, irrigated + rainfed))`

同时保留以下诊断：

- rainfed total；
- irrigated paddy（初始定义为irrigated rice，需记录假设）；
- irrigated non-paddy；
- `max(ir)+max(rf)`上界；
- annual harvested area，仅用于多熟制诊断，不与物理土地覆盖混淆。

### 输出

为2005、2010、2015生成逐格点NetCDF和统计：

- MODIS和MIRCA fraction/area；
- difference和ratio；
- both/MODIS-only/MIRCA-only/neither；
- 超过grid area或effective land area标记；
- 按fraction阈值0、0.001、0.01、0.05、0.1的分层统计；
- 全球和大陆面积守恒；
- 重点农业区局部分析。

生成cartopy地图，至少包括全球、Indus、Ganges、North China Plain、Nile、Mississippi、Murray–Darling、Amazon/南美农业区。所有图名必须写明年份、变量、面积口径、MODIS mosaic假设和MIRCA定义。

阶段结束后向用户报告证据，但不要自行决定融合规则。

## 第三阶段：统一cropland master dataset设计

在用户确认融合规则后，实现master dataset。基本守恒约束：

`sum(crop management fractions) = MODIS-defined cropland fraction`

至少保留：

- MODIS cropland total及mosaic来源；
- MIRCA crop、management和season原始权重；
- rainfed、irrigated non-paddy、irrigated paddy fraction；
- crop/subcrop/season identity；
- planting、harvest、season length和跨年信息；
- 每个格点的MODIS-only/MIRCA-only fallback provenance；
- 原始面积、归一化前后面积和闭合误差。

不得让MIRCA在没有明确规则时扩大MODIS cropland；不得因为多熟制而重复占用同一时刻土地。

## 第四阶段：Version A

仅在非WOFOST源码路径明确后设计和生产：

- 3个management vegetation tiles；
- 对应Cv/Nveg；
- LAI、albedo、fcanopy、root和静态vegetation library参数；
- irrigation parameter中的irrigated classes和paddy flags；
- groundwater fraction、efficiency、offset的显式来源与版本；
- 如源码需要，生成兼容的月度management forcing。

逐步smoke：land-use only、irrigation only、irrigation+water-use、再加入dam/routing。

## 第五阶段：Version B crop grouping

先做MIRCA calendar inventory和聚类诊断，不立即生产。分类优先依据：

1. rainfed / irrigated non-paddy / irrigated paddy；
2. annual / perennial / fodder-continuous / paddy；
3. planting month、harvest month、season length、跨年和多熟制；
4. 是否存在可信、不同的WOFOST参数。

盘点WOFOST参数的来源、版本、许可、作物覆盖和缺失。只有同时具有calendar差异和参数支撑时才建议独立group。向用户提交候选grouping、合并损失和参数完备性，等待确认后再生产。

Version B至少生成：

- `Ncrop`；
- `Cc`；
- `crop_veg_class`；
- `plant_day/harvest_day`；
- 所选配置需要的TSUM、fertilizer/mineralization等参数；
- crop-specific到management vegetation tile的映射；
- 多熟制season classes。

必须检查`Ncrop`等于全年`Cc>0`的crop class数量、所有active crop映射到`Cv>0`的vegetation tile、播种/生长月份`Cc>0`。

## 第六阶段：双版本对照试验

两版本必须使用相同的：

- climate forcing；
- soil；
- terrain/snow bands；
- routing；
- dam/water-use参数；
- MODIS cropland总面积；
- simulation period和initial state策略。

比较：

- irrigation demand时序和总量；
- surface/groundwater withdrawal；
- reservoir release/storage；
- ET、soil moisture、runoff/baseflow；
- energy balance；
- paddy与non-paddy贡献；
- crop-calendar造成的季节峰值偏移。

## 工作与沟通要求

- 先列计划和审计结果，再生产。
- 每次科学假设写入`docs/decisions.md`之前须获得用户确认。
- 每个阶段有manifest、checksum、机器可读QA和地图。
- 不把旧输出“能打开”当作科学验收。
- 遇到类别定义、mosaic比例、fallback、calendar外推、参数来源或WOFOST配置不明确时停止该分支并向用户确认；其他独立的只读审计和代码测试可继续。
- 不处理climate forcing本身。

首先执行第一、第二阶段，向用户报告：

1. 非WOFOST irrigation路径的源码结论；
2. 公平的MODIS–MIRCA逐格点面积比较和地图；
3. 需要用户决定的最小问题集。

在用户确认前，不要开始正式crop class生产。
