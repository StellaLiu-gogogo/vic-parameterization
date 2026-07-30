# Snow band 参数源码追踪与重构计划

> 状态更新：2026-07-30。Python实现、真实HydroSHEDS DEM代表性格点pilot、QA和地图均已完成；尚未发布最终全球snow-band参数文件。

## 1. 结论摘要

当前5 arc-minute参数中的snow band并非直接来自Dropper的半度ETOPO5产品。
它来自本项目旧流程中的30 arc-second DEM：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/05Elevation/input/hyd_glo_dem_30s.tif`

旧流程将每个5′格点中的10×10个DEM像元按照1000 m高程间隔分组。
全域最终最多需要5个band，因此现有参数文件的`snow_band`维度为5。

Marin最终版本、当前natural参数和旧的combined参数中以下变量逐字节一致：

- `AreaFract`
- `Pfactor`
- `elevation`
- `elev`
- `Nelev`

因此Marin后续的vegetation、root、soil修改没有改变snow-band参数。

## 2. 历史来源追踪

### 2.1 Dropper半度参考路线

Dropper脚本：

- `.../VIC_support/Scripts/Generate/VICparameters/elevation/saveETOPO.R`
- `.../VIC_support/Scripts/Generate/VICparameters/elevation/generateETOPO.R`
- `.../VIC_support/Scripts/Support/generateElevationFunctions.R`

其输入为ETOPO5，目标分辨率为0.5°，每1000 m建立一个band。每个band：

- `elevation`为band内DEM像元平均高程；
- `AreaFract`为band内有效DEM像元数占全部有效像元数的比例；
- `Pfactor`直接复制`AreaFract`；
- `elev`为格点全部有效DEM像元的平均值；
- `Nelev`为有效band数量。

### 2.2 当前5′历史路线

直接脚本：

- `00pre_analysis/downscaling5min/05Elevation/01GenerateElevationBand.R`
- `00pre_analysis/downscaling5min/05Elevation/02GenerateNC.R`

关键设置：

- 输入：`hyd_glo_dem_30s.tif`；
- 输入分辨率：30 arc-sec；
- 输出分辨率：5 arc-min；
- 每个输出格点理论上包含100个输入像元；
- band宽度：1000 m；
- band边界从每个格点的最低有效高程开始；
- 无效DEM像元在格点统计中被忽略；
- `Pfactor = AreaFract`；
- 脚本曾对domain外缺测值执行空间最近邻填补。

DEM的本地GeoTIFF信息显示：

- WGS84经纬度网格；
- 43200×16800；
- 经度−180°至180°；
- 纬度−56°至84°；
- NoData为32767；
- 有效高程范围约−415 m至8247 m。

文件名暗示它是HydroSHEDS的hydrologically conditioned DEM，但目录内没有版本、
下载地址、license或checksum记录。因此其精确数据版本仍未确认。

## 3. 现有参数文件接口

Marin v2参数文件的相关结构：

| 变量 | 维度 | 单位 | 含义 |
|---|---|---|---|
| `snow_band` | 5 | band | 固定的band维度 |
| `Nelev` | lat, lon | index | 有效band数；主要用于诊断 |
| `elev` | lat, lon | m | 格点平均高程 |
| `elevation` | snow_band, lat, lon | m | 各band平均高程 |
| `AreaFract` | snow_band, lat, lon | fraction | 各band面积比例 |
| `Pfactor` | snow_band, lat, lon | fraction | 分配到各band的降水比例 |

现有文件范围：

- `Nelev`: 1–5；
- `AreaFract`: 0–1；
- `Pfactor`: 0–1；
- `elevation`: −413.92–8230 m；
- `elev`: −413.92–6489.47 m；
- `AreaFract`与`Pfactor`沿band之和均约为1。

## 4. VIC源码实际行为

证据位置：

- `drivers/shared_image/src/vic_start.c`
- `drivers/shared_image/src/vic_init.c`
- `drivers/shared_all/src/initialize_parameters.c`
- `drivers/shared_image/include/vic_driver_shared_image.h`

规则如下：

1. global config设置`SNOW_BAND TRUE`时，shared-image driver从参数文件的
   `snow_band`维度取得固定band数量。
2. 当band数量大于1时，VIC读取`AreaFract`、`elevation`和`Pfactor`。
3. VIC没有在初始化snow band的代码中读取`Nelev`；零面积band自然不会运行。
4. `AreaFract`必须非负且总和为1。容差为`1e-5`；不闭合时VIC会归一化，
   总和为0则报错。
5. band面积加权平均高程若不同于`elev`，VIC会用band加权均值覆盖格点高程。
6. `Tfactor`不需要写入参数文件。VIC运行时计算：

   `Tfactor = (band elevation - grid-cell elevation) × LAPSE_RATE`

   默认`LAPSE_RATE = -0.0065 °C m-1`，也可由配置覆盖。
7. 参数文件中的`Pfactor`在读取阶段被解释为“各band获得的总降水比例”，
   必须沿band之和为1。随后VIC内部再除以`AreaFract`，转换成局地降水乘数。
8. 因此历史设置`Pfactor = AreaFract`表示所有有效band使用相同的降水乘数1，
   即只对温度做高程订正，不引入降水的地形增强。
9. 若`AreaFract = 0`，对应`Pfactor`必须为0。

## 5. Python重构已实现的安全规则

新增代码：

- `src/vic_parameter/snowbands.py`
- `tools/build_snowbands.py`
- `tools/qa_snowbands.py`
- `slurm/build_snowbands_hydrosheds.slurm`
- `tests/test_snowbands.py`

实现特点：

- Python/rasterio逐纬度行读取，不一次加载完整DEM；
- band计算复现旧R脚本的“格点最低高程起算、右闭合1000 m区间”；
- 输出维度顺序使用VIC实际接口：`snow_band, lat, lon`；
- `Pfactor`明确保存“降水比例”，不是VIC内部乘数；
- NetCDF4、deflate level 4、shuffle、Fletcher32；
- 输出存在时拒绝覆盖；
- 先写`.partial`文件，全部通过后原子改名；
- active-domain内缺DEM会明确失败，不静默最近邻填补；
- Cartopy QA检查和显示`Nelev`、平均高程、band高差和面积闭合误差；
- 核心单元测试覆盖平坦格点、边界值、缺测值和band数超限。

目前没有提交全球生产任务。

## 6. 已确认的科学选择（2026-07-29）

### A. DEM数据源

固定使用现有HydroSHEDS 30 arc-second `hyd_glo_dem_30s.tif`。生成器记录输入
绝对路径和SHA256。现有目录仍缺下载地址、版本和license，后续应补充这些元数据，
但不再更换DEM。

### B. band规则

固定使用1000 m高程间隔，允许最多8个band。

“删除后面的空band”在VIC/NetCDF接口下采用以下严格含义：

1. 每个格点的非空band压紧到索引`1..Nelev`；
2. NetCDF不能为每个格点使用不同长度的维度，因此`snow_band`仍是全局固定维度；
3. 生成前先扫描所有active格点，输出维度取全域`max(Nelev)`；
4. 若全域最大值小于8，删除全域都为空的尾部band；
5. 若任一格点需要超过8个band，任务明确失败，不合并或截断；
6. 某格点在全局维度内的剩余空band设置`AreaFract=0`、`Pfactor=0`；
7. 空band的`elevation`设置为该格点`elev`，使运行时`Tfactor=0`。

VIC主物理循环明确只求解`AreaFract > 0`的band。因此第6条是源码支持的
“每格删除空band”等价表达，而不是向三维NetCDF写可变长数组。

### C. 降水高程订正

第一版固定`Pfactor = AreaFract`，即无降水地形增强。后期可以用独立、有证据
支持的orographic precipitation方案替换，但该增强不属于当前第一版。

### D. 海岸及domain外格点

已确认：

- inactive格点全部写`_FillValue`，不执行最近邻填补；
- 海岸格点只在有效陆地DEM像元内归一化；
- 生成报告记录每个active格点的有效DEM像元数，并单列不足100像元的海岸格点；
- active land-mask格点若没有任何有效DEM像元，任务失败；
- 保留所有负高程，不裁剪为0。

### E. 与soil/domain的`elev`接口

`elev`采用格点内有效DEM像元的简单算术平均，保持兼容路线。`elevation`的
`AreaFract`面积加权均值必须与该简单平均在VIC的`1e-5`容差内一致，并作为
强制QA。soil elev、snow band和routing共享同一HydroSHEDS DEM及同一land mask；
最终bundle不得由soil路线再次覆盖成另一套高程。

## 7. 下一步

2026-07-29已用真实HydroSHEDS DEM完成第一轮代表性格点pilot：

- 喜马拉雅格点为active，100/100个有效DEM像元，得到2个非空band；
- 安第斯格点为active，100/100个有效DEM像元；
- 死海盆地格点为active，平均高程约−379.06 m，负高程被正确保留；
- 荷兰海岸格点为active，仅22/100个有效陆地DEM像元，算法只在这22个
  像元内重新归一化；
- 四个格点的band面积和均为1，加权band高程与`elev`残差为0或机器精度。

报告和地图分别为
`diagnostics/tables/snowbands_real_dem_pilot.json`与
`figures/snowbands/snowbands_real_dem_pilot.png`。该pilot只读抽取代表格点，
不是正式参数产品。

后续步骤：

1. 对现有历史参数运行只读基准QA；
2. 提交一个新的HydroSHEDS全域生成任务（当前仍未提交）；
3. 比较新旧`Nelev`、`elev`、`elevation`、`AreaFract`、`Pfactor`；
4. 核对日期线、全部海岸active cells、高山区和负高程盆地；
5. 通过后再把snow-band产物接入natural参数bundle组装器。
