# VIC-WUR crop、irrigation 与 crop calendar 源码契约审计

> 审计日期：2026-08-06
>
> 状态：已按用户更正，唯一权威源码为 `vic_coupled/VIC`。第一阶段静态源码
> 审计完成。当前只实施 `IRRIGATION + WATERUSE`；WOFOST 线仅保留计划且接口
> 尚未冻结。Marin 的文件、代码和结果未作为来源、参考或验证基准。

## 1. 权威源码版本

- Git root：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- source root：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic`
- branch：`modflow_coupled`
- commit：`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
- commit date：`2026-07-20 14:45:28 +0200`
- subject：`Use nonrenewable withdrawals as pumping proxy`
- remote：`git@github.com:wur-wsg/VIC.git`

审计时 crop、irrigation、general 和 landuse 相关路径没有 tracked worktree/index
修改。本文不再把 `01oc_natural/02vic_src` 作为候选、参考或比较基准。源码文件
指纹见：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/manifests/source_audit/vic_wur_crop_irrigation_source_audit_20260806.json`

## 2. 初始化与逐时间步执行路径

`IRRIGATION=TRUE` 才验证、启动、初始化和 finalize irrigation；`WOFOST=TRUE`
才执行对应 crop/WOFOST 操作：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_setup.c:63-85`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_setup.c:130-152`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_setup.c:159-217`

每个时间步的关键顺序为：

1. WOFOST 开启时聚合 crop step variables；
2. irrigation 开启时在 `vic_run` 前更新 paddy/non-paddy 顶层 `Ksat`；
3. irrigation 计算 soil-moisture requirement；
4. WOFOST 开启时按 cultivation/planting offset 调整 requirement；
5. WATERUSE 开启时设置和分配 irrigation demand；
6. potential irrigation、WATERUSE 或 WOFOST 任一成立时施水；
7. 重新计算 shortage/water stress；
8. WOFOST 开启时运行 crop model。

证据：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_simulation.c:64-85`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_simulation.c:91-165`

## 3. 配置组合

当前有效配置矩阵仅保留：

1. `IRRIGATION=TRUE + WATERUSE=TRUE + WOFOST=FALSE`：当前优先分析和实施；
2. `IRRIGATION=TRUE + WATERUSE=TRUE + WOFOST=TRUE`：仅保留后续计划，当前不做
   数据分析、参数生产、smoke 或模型运行。

`WOFOST_DIST_SEASON=FALSE/TRUE` 暂不冻结。未来启动 WOFOST 阶段时，两者都
作为候选进行对照；当前倾向不构成执行授权。

### 3.1 当前实施：`IRRIGATION=TRUE`、`WATERUSE=TRUE`、`WOFOST=FALSE`

Crop/WOFOST 不分配、不初始化、不更新、不运行。

| 字段/状态 | 是否读取或使用 | 结论 |
|---|---|---|
| `Cc` | 否 | crop parameter file 不打开 |
| `crop_veg_class` | 否 | 没有 crop mapping |
| `plant_day/harvest_day` | 否 | 没有 WOFOST season 初始化 |
| `paddy` | 是 | 从 irrigation parameter 的 `paddy(irr_class)` 读取 |
| vegetation `Cv` | 是 | 需求、取水与输出按 irrigated tile `Cv` 加权 |
| soil moisture | 是 | 决定 requirement、flag 和 shortage |
| WOFOST management irrigation | 否 | `irr_wofost()` 不调用 |
| irrigation efficiency | 条件使用 | WATERUSE 路径使用；potential-only 不使用 |

当前配置由 `WATERUSE=TRUE` 保证进入 water-use demand、allocation 和
`irr_get_withdrawn()` 路径：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_simulation.c:153-159`

Management-only 不能通过 `Cc` 或 calendar 表达季节，只能使用 vegetation `Cv`
（包括可能的 land-use forcing）、soil moisture、irrigation mapping、`paddy`
和 WATERUSE 可用水。Version A 在 static/dynamic management `Cv` 未确定前不得
冻结。

### 3.2 后续计划：`IRRIGATION=TRUE`、`WATERUSE=TRUE`、`WOFOST=TRUE`、
`WOFOST_DIST_SEASON=FALSE`

读取并使用 `Cc` 和 `crop_veg_class`，但不从 crop NetCDF 读取
`plant_day/harvest_day`。Season 来自 WOFOST text/library 默认管理定义。

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_init.c:53-129`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/wofost_init.c:5-93`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/wofost_init.c:147-195`

每个 active crop class 的 12 个月 `Cc` 总和必须大于零，active class 数严格
等于 cell `Ncrop`；`crop_veg_class` 必须指向已分配、正 `Cv` vegetation tile。

当前不分析、不生产、不 smoke、不运行该组合。以下内容仅保留源码契约，供未来
恢复 WOFOST 阶段时使用。

### 3.3 后续计划：`IRRIGATION=TRUE`、`WATERUSE=TRUE`、`WOFOST=TRUE`、
`WOFOST_DIST_SEASON=TRUE`

除 3.2 行为外，还读取每个 crop class × cell 的 `plant_day` 和
`harvest_day`，并转成 1900 非闰年的 day-of-year 日期：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/wofost_init.c:147-195`

读取位置没有完整验证日期范围、跨年季、season length、多季重叠或 calendar
与 `Cc` 一致性；这些必须由生产 QA 检查。

## 4. Irrigation mapping、Cv 与 efficiency

Irrigation parameter file 的 `irr_class` 维度定义 irrigation class 数，并映射到
vegetation tile：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_start.c:34-65`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:34-63`

非 WOFOST soil-demand 路径把各 irrigation tile/snow band 的
`requirement * Cv * AreaFract` 求和。WATERUSE 路径按需求加权 groundwater
fraction 和 efficiency，再用 `demand / efficiency` 得到 withdrawal demand：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:34-105`

三个 management tile 必须满足每格：

`rainfed + irrigated_nonpaddy + irrigated_paddy = master cropland Cv`

Rainfed tile 不应进入 irrigation mapping。

## 5. Paddy 与 non-paddy

`paddy(irr_class)=1` 将对应 active irrigation tile 标记为 paddy：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:69-110`

已确认差异：

1. Paddy `groundwater_fraction` 强制为 0；non-paddy 使用网格输入：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:144-165`。
2. 每个 `vic_run` 前先恢复默认顶层 `Ksat`，paddy 再设为
   `pow(Ksat, Ksat_expt)`：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_run.c:34-70`。
3. Paddy requirement 补顶层到 saturation 加 `PADDY_FLOOD_HEIGHT`；当前常量为
   0，因此没有显式正深度积水层。Non-paddy 补所有有根层到 field capacity：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_run.c:158-197`；
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/include/irrigation.h:33`。
4. Paddy 顶层未饱和时触发；non-paddy 根区低于 critical moisture 时触发：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_run.c:199-216`。
5. `EFFICIENT_IRRIGATION=TRUE` 时，non-paddy 施水上限是顶层 field capacity；
   paddy 上限仍为 saturation：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:218-269`。
6. Non-paddy leftover 可退回 routing；paddy 不走该分支：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:112-211`。
7. `Pbare` 只在 dynamic land-use 面积变化时参与 paddy balance redistribution：
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_apply.c:31-97`；
   `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_apply.c:304-312`。

当前 paddy 是“顶层饱和 + Ksat 修正 + 特殊取水来源/leftover”实现，不是显式
稻田水层模型。正式产品不得声称模拟了正水深积水层。

## 6. 多个 crop classes 共享 vegetation tile（后续 WOFOST 计划）

源码允许多个 crop classes 指向同一 tile。每步对每个 class 计算
`Cc * AreaFract * WOFOST Fcanopy`，LAI、albedo、fcanopy、height、resistance、
root 和 Wcr 先累加，再对部分变量按累计 coverage/root sum 归一化。Tile `Cv`
不会由 crop classes 重新求和：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_update_step_vars.c:41-151`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_update_step_vars.c:153-255`

映射到同一 irrigated tile 的 WOFOST irrigation 为：

`sum(List(management.Irrigation) * Cc(month))`

总量施加到同一个 VIC tile soil column：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:532-606`

共享 tile 的 crop classes 没有独立 VIC soil moisture state。源码也不检查同一
tile-month 的 `sum(Cc) <= 1`，生产 QA 必须检查：

- cell × month × vegetation tile 的 `sum(Cc) <= 1`；
- season/subcrop 不重复占地；
- active crop class 数与 `Ncrop` 一致；
- active class 映射到正 `Cv` tile；
- management irrigation 与 irrigation mapping 一致；
- crop vegetation `Cv` 与共享 master cropland 面积闭合。

## 7. Soil demand、WOFOST irrigation 与双入口（后续 WOFOST 计划）

WOFOST 开启后仍先计算 soil-moisture requirement，再按作物 cultivation 和
planting offset 关闭不应灌溉的 requirement：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_adjust_requirement.c:43-96`

取水入口为：

- `POTENTIAL_IRRIGATION=TRUE`：直接按 soil requirement 供水，并优先于其他入口；
- `WATERUSE=TRUE`：按 efficiency 放大 withdrawal，再按可用水分配；
- `WOFOST=TRUE`：额外应用 management irrigation × `Cc`。

非 potential 路径中 WATERUSE 与 WOFOST 可在同一步依次施水：

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:649-684`

当前阶段不执行该双入口。Version B 是否允许两个入口同时开启留待未来 WOFOST
阶段决定。

## 8. 当前 `IRRIGATION + WATERUSE` 冻结前门禁

1. 只建立 `IRRIGATION + WATERUSE + WOFOST=FALSE` 的最小合成初始化、单步和
   restart smoke；
2. 验证 rainfed、irrigated non-paddy、irrigated paddy 的 `Cv` 面积闭合；
3. 验证 paddy/non-paddy requirement、efficiency、withdrawal、施水、leftover、
   groundwater/surface-water 分配和 water balance；
4. 决定 Version A 使用 static 还是 dynamic management `Cv`；
5. 审计 WATERUSE forcing、irrigation efficiency、groundwater fraction、pumping
   和 routing/dam 接口；
6. MIRCA crop calendar/subcrop 只允许数据集级与文件级 provenance 登记，不做
   calendar 特征分析，也不用于当前产品。

以下工作明确延期：多个 crop classes 共享 tile 的数值 smoke、WOFOST 参数盘点、
crop grouping、calendar 聚类、`WOFOST_DIST_SEASON` 对照和双 irrigation 入口测试。

本审计不锁定 MODIS mosaic crop share、MODIS-MIRCA 空间冲突 fallback、Version B
类别或历史/未来外推规则。
