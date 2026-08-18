# Human-impact Version A 源码接口审计（阶段1）

> 审计目标：只确认 VIC-WUR 对 vegetation、land-use forcing、irrigation、crop calendar 和 WOFOST 的真实接口行为，不做全球生产。
>
> 结论先行：`LANDUSE_FORCE`、`IRRIGATION`、`WATERUSE`、`WOFOST` 不是同一个入口；它们按插件顺序串联，但各自读取的文件维度、索引语义和状态迁移逻辑不同。Human-impact 16-class 方案必须按源码接口设计，不能按旧参数文件经验推断。

## 1. Land-use forcing 接口

### 1.1 开关与文件要求

- `LANDUSE_FORCE` 由 landuse 插件解析并写入 `plugin_options.FORCE_LANDUSE`。
- 当 `FORCE_LANDUSE = TRUE` 时，forcing 文件前缀必须存在，否则直接报错。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_get_global_param.c:33-70`

### 1.2 年度 forcing 文件和 `veg_class` 维度

- `lu_start()` 直接打开 `<prefix><startyear>.nc`。
- 强制文件里的 `veg_class` 维度必须与 parameter file 的 `options.NVEGTYPES` 完全相等。
- 这里检查的是 `veg_class` 维度长度，不是“有多少个非零 tile”。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_start.c:33-68`

### 1.3 `Cv` 更新与 tile 预分配

- `lu_forcing()` 逐个 `veg_class` 读取 forcing。
- 对于已分配的 tile，写入 `lu_force[i].Cv[vidx]`。
- 如果 forcing 中某个 class 的 `Cv > 0`，但 parameter file 没有为该 class 预分配 `vidx`，VIC 直接报错退出。
- 这意味着 tile allocation 必须覆盖运行期 union，而不能只按某一年正值集合建模。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_force.c:65-95`

### 1.4 状态迁移

- `lu_apply()` 会在 `Cv` 改变后重分配 water-balance 状态。
- 迁移对象包括 `Wdew`、积雪水量、层土壤含水量和冰含量。
- 对于被删减的 tile，状态按 `Cv_change` 权重转移到新增 tile。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/landuse/src/lu_apply.c:34-245`

### 1.5 对 16-class 方案的直接约束

- `Cv` forcing 不是“装饰性 metadata”，而是会驱动状态迁移。
- 16-class bundle 必须保证全时段 union 预分配，否则未来年份新增 crop tile 会在 forcing 阶段失败。
- `Cv=0` 的 class 可以存在，只要对应 tile 已经分配。

### 1.6 初始化时的 `Cv` 归一化与阈值边界

- `veg_con_map[i].nv_active` 由 `local_domain.locations[i].nveg + options.Nbare` 组成，必要时再加上 above-treeline tile。
- `veg_con[i][k].Cv` 先按 `Cv > 0` 建立 active tile，再在 cell 内做总和归一化到 1。
- 初始化只检查 `Cv > 0`，不是 `Cv > 0.001`。
- `Nveg` 在运行时表示非 bare active vegetation tile 的数量；bare soil 通过 `options.Nbare` 另算。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_image/src/vic_alloc.c:117-168`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_image/src/vic_init.c:1126-1314`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_all/src/initialize_options.c:73-95`

## 2. Irrigation 接口

### 2.1 irrigation 参数文件映射

- irrigation 插件读取参数文件中的 `veg_class` 和 `paddy`。
- `veg_class` 在 irrigation 文件里是 1-based；源码内部会减 1 后去匹配 vegetation class。
- `paddy` 是按 irrigation class 判定，不是按 vegetation class 全局硬编码。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_alloc_free.c:33-89`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:33-213`

### 2.2 paddy 与 non-paddy 的区分

- `irr_set_paddy()` 读取 irrigation 文件中的 `paddy` 变量。
- `paddy == 1` 的 irrigation class 会被标记为 paddy。
- `irr_set_info()` 对 paddy class 强制 `groundwater_fraction = 0.0`。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:65-111`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:113-182`

### 2.3 WOFOST irrigation 计算路径

- `irr_wofost()` 按 crop class 的月度 `Cc` 加权灌溉需求。
- 需求是通过 `crop_con_map[iCell].veg_class[crop_class]` 找到对应 vegetation class，再映射到 irrigation class。
- 当 crop 的需求存在，但对应 vegetation class 没有被 irrigation plugin 映射时，源码会直接报错。

- `irr_run_requirement()` 通过当前 `Cv`、土壤含水量和 `paddy` 标志计算是否需要灌溉。
- `irr_potential()` 是独立的潜在灌溉分支。
- `irr_wateruse()` 是把 WU sector 供水分配到 irrigation demand 的分支。
- `irr_get_withdrawn()` 先处理 leftover，再按 `POTENTIAL_IRRIGATION` / `WATERUSE` / `WOFOST` 选择路径。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:531-644`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:1-220`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:220-380`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:646-686`

### 2.4 对基础版 16-class 的含义

- 基础版只要保留 `rainfed crop`、`irrigated non-paddy`、`irrigated paddy` 三类 management tile，就已经能表达 irrigation 物理差异。
- 但只保留这三类并不意味着 crop calendar 可以忽略：一旦 WOFOST 开启，`Cc` 会参与需求加权。

## 3. Crop / WOFOST 接口

### 3.1 crop 参数文件结构

- `crop_init()` 读取 crop NetCDF。
- `crop_veg_class` 把每个 crop class 映射到 vegetation class。
- `Cc(month, crop_class, lat, lon)` 以月为单位读取，并决定 crop 是否 active。
- 如果全年 `Cc` 和为 0，则该 crop 不算 active。
- 如果 active crop 数量与 `ncrop` 不一致，初始化直接报错。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_init.c:5-133`

### 3.2 crop 不是独立 vegetation tile

- crop class 只是管理/日历层；真正被 VIC 运行的是 vegetation tile。
- `crop_veg_class` 必须指向已存在且 `Cv > 0` 的 vegetation tile。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_init.c:91-129`

### 3.3 WOFOST 开启时如何驱动 vegetation 属性

- `crop_update_step_vars()` 会把 crop 状态汇总回对应 vegetation tile。
- 对 crop tile，源码显式使用 crop 状态覆盖或重算：
  - `fcanopy`
  - `LAI`
  - `albedo`
  - `displacement`
  - `roughness`
  - `root`
  - `Wcr`
  - `rmin`
  - `rarc`
  - `rad_atten`
  - `RGL`
- 当 crop 没有生长时，会退回 soil/canonical crop fallback。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/crop_update_step_vars.c:41-240`

### 3.4 WOFOST season 参数

- `WOFOST_DIST_SEASON = TRUE` 时才读取 `plant_day` 和 `harvest_day`。
- 关闭后，VIC 使用 WOFOST library 默认 season，而不是每格空间化 season。

### 3.5 WOFOST 关闭时的含义

- `plugin_simulation()` 里 irrigation 和 WOFOST 都是独立开关；没有证据表明 WOFOST 关闭时 crop calendar 会继续驱动 WOFOST irrigation 路径。
- 但是 `irr_wateruse()` 仍然依赖 WOFOST crop management 数据结构中的 `List(cgrid->mng->Irrigation)`，所以“WOFOST 关闭”不等于“管理层完全无关”。
- 这说明基础版如果只关 WOFOST，仍需确认 crop management 文件是否参与 water-use 的 irrigation demand 计算；不能假设 crop calendar 完全无效。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_simulation.c:33-84`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:431-526`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_use.c:531-644`

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/crops/src/wofost_init.c:147-195`

### 3.5 WOFOST 与插件调度顺序

- `plugin_force()` 中 land-use 在 water-use 和 WOFOST 之前执行。
- `plugin_update_step_vars()` 中 WOFOST 先更新 crop 状态，再更新 irrigation。
- `plugin_run()` 中 irrigation 需求计算先于 water-use 和 routing。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/general/src/plugin_simulation.c:33-84`

## 4. VIC 文档层面的约束

### 4.1 `veg_class` / `Cv` 的语义

- `veg_class` 是 vegetation library 的引用索引，不是独立物理变量。
- `Cv` 是 grid cell 内 vegetation tile fraction。
- `Nveg` 是 tile 数量，文档没有要求它必须等于“全局 class 数”。
- 实际源码里 `Nveg` 对应 `veg_con[0].vegetat_type_num`，而 `veg_con_map[i].nv_active` 则包含 `Nbare`。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/docs/Documentation/Drivers/Classic/VegParam.md:7-25`

证据补充：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/vic_run/src/vic_run.c:111-135`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_all/src/update_step_vars.c:53-56`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_all/src/compute_derived_state_vars.c:75-87`

### 4.2 crop 参数文档

- crop 文件明确把 `crop_veg_class` 定义为 vegetation class。
- `Cc` 是月度覆盖率。
- `plant_day` / `harvest_day` 仅在 `WOFOST_DIST_SEASON` 打开时需要。

证据：
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/docs/Documentation/Drivers/Image/CropParam.md:7-41`

## 5. 对本项目的直接结论

1. Human-impact 16-class 里的 `12/14/15/16` 不是简单编号问题，而是三层接口共同定义的结果：vegetation tile、irrigation mapping、crop calendar。
2. `rainfed crop` 不应进入 irrigation mapping，但仍可能进入 crop/WOFOST 逻辑。
3. `irrigated paddy` 的差异不是“多一个 crop 名称”，而是 irrigation 参数文件里的 `paddy` 逻辑和需求分配行为。
4. 只要运行期可能出现新增 `Cv > 0` 的 class，parameter bundle 就必须使用 union 预分配。
5. 任何“把 crop 直接写成 vegetation class”的做法都必须同时满足：
   - vegetation tile 已分配；
   - irrigation 映射已定义；
   - crop class 的月度 `Cc` 和管理参数已一致。

## 6. 下一步审计清单

- 把 source audit 扩展到 `veg_class` 连续性、`Nveg` 统计、`Cv > 0.001` 阈值和 bare soil 语义；
- 补齐 land-use forcing 与 restart/state 的完整迁移证据；
- 继续追踪 WOFOST 关闭时 irrigation 的非 WOFOST 分支，避免把 crop calendar 的作用范围说大。
