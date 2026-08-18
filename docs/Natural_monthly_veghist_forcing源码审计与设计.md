# Monthly vegetation-history forcing 源码审计与接口设计

> 审计日期：2026-08-13
> 权威源码：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> 审计基准 branch：`modflow_coupled`；commit：`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
> 实施 branch：`monthly_veghist_forcing`
> 实施 worktree：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC_monthly_veghist`
> 状态：**已实施并通过全部验证（2026-08-13）**
> 实施 commit：`6b2dc8f2`（源码）、`6398ecc3`（测试套件）
> 测试套件：`VIC_monthly_veghist/tests/monthly_veghist/`（含 README 交付说明）
> 机器可读摘要：`Simulation/monthly_veghist_test/suite/monthly_veghist_summary.json`

## -1. 验证结果速览（2026-08-13）

在 4×4 cell、14 veg_class、2003（平年）+2004（闰年）共 731 天上：

| 检验 | 结果 |
|---|---|
| monthly vs daily-expanded，12 个输出变量逐日 | **bitwise identical**（11696 点/变量，max abs diff = 0） |
| 等价性测试自身的敏感性 | 每月内恒定、12 月值互不相同、2003-01 ≠ 2004-01 ✅ |
| 输出 vs 源 monthly 文件（Cv 加权） | 24 个月全部一致 |
| MPI 1 rank vs 4 rank | **bitwise identical** |
| 连续 vs 分段 restart（2003-07-15 月中、2004-01-01 年末） | **bitwise identical** |
| 旧 daily 3-token 配置：baseline(`c0350feb`) vs 新二进制 | **bitwise identical** |
| 10 个畸形输入用例 | 全部按契约失败/警告 |
| ASan + UBSan（完整 2 年 monthly 运行） | **0 report** |

§11 中唯一待定的暂停条件（"monthly 与 daily 不能等价"）**已关闭：等价，且是逐位等价**。

## 0. 负责人确认结果（2026-08-13）

| 事项 | 决定 |
|---|---|
| 接口语法 | **方案 A**：`FORCE_TYPE <VAR> <ncvar> [<FREQ>] <prefix>` |
| 年文件完整性 | **必须完整 12 条记录** |
| time 时间戳 | **每月第一天 00:00** |
| 文件组织 | **一年一个 `<prefix>YYYY.nc`** |
| active tile 上的 FillValue/NaN | **`log_warn` + 回退当月 parameter climatology**（非 `log_err`） |

**FillValue 决定的边界说明（重要）**：该回退**仅适用于 active tile 上的个别无效值**。
以下情形仍为**硬 `log_err`**，不回退：

- 年文件缺失、`time` 维长 ≠ 12、月份重复/乱序/缺失；
- 文件 `calendar` ≠ global calendar；
- `veg_class` 维长 ≠ `NVEGTYPES`；
- forcing 起始日期晚于模拟起始日期。

即：**"结构性错误 → 终止"，"个别像元坏值 → 警告 + 气候态回退"**。
这与原始需求清单中"文件缺失时不得回退到 parameter climatology"并不冲突。

回退实现细节见 §6.4（含警告计数上限）。

---

## 1. 结论先行

1. **当前 image driver 的 `FROM_VEGHIST` 路径确实无法读取 monthly 文件**，原因有两处硬约束，
   缺一不可解：`get_forcing_file_info()` 强制 `force_steps_per_day == snow_steps_per_day`
   （[vic_force.c:577](../../vic_coupled/VIC/vic/drivers/image/src/vic_force.c)），
   以及 `vic_force()` 每步无条件 `forceoffset[f] += NF`
   （[vic_force.c:384](../../vic_coupled/VIC/vic/drivers/image/src/vic_force.c)）。
2. **VIC-WUR 的 plugin 层已经有一套完整、可用的 MONTH/YEAR frequency 机制**，语法为
   `PLUGIN_FORCE_TYPE <VAR> <ncvar> <FREQ> <prefix>`。它已经在生产中被 land-use
   `FORCING_CV`（YEAR 频率、4 维 `time,veg_class,lat,lon`）验证过。**推荐把该语法约定
   平移到 core `FORCE_TYPE`，但重新实现索引逻辑，不复制 plugin 代码**——理由见 §4.3，
   plugin 版本存在两个已确认缺陷。
3. 推荐接口为 **方案 A：`FORCE_TYPE` 增加可选的第 3 个位置参数（频率 token）**：

   ```
   FORCE_TYPE  LAI       lai       MONTH  /path/to/veghist_
   FORCE_TYPE  FCANOPY   fcanopy   MONTH  /path/to/veghist_
   FORCE_TYPE  ALBEDO    albedo    MONTH  /path/to/veghist_
   FORCE_TYPE  AIR_TEMP  tas              /path/to/met_        # 旧语法，等价于 STEP
   ```

   靠 token 数区分新旧语法（3 token = 旧 = STEP，4 token = 新），**现有 global parameter
   文件一字不改即可继续运行**。
4. **不需要改动 state/restart 格式**：`veg_hist` 不进 restart 文件，restart 通过重设
   `STARTYEAR/STARTMONTH/STARTDAY` 实现，monthly 索引可以由 `forceskip` 完全确定。
   这一条消除了用户清单中"需要暂停确认"的一个触发条件。
5. **不需要改动气象 forcing 的公共逻辑**：met 变量走 STEP 分支，代码路径与现在完全一致。
6. **bitwise 一致是可以达到的**，前提是 monthly 与 daily-expanded 两个文件用相同 dtype
   存储相同数值（见 §7.2 的论证）。

---

## 2. 现状审计

### 2.1 FORCE_TYPE 解析与 forcing file 注册

| 环节 | 位置 | 现状 |
|---|---|---|
| 关键字分发 | `vic/drivers/image/src/get_global_param.c:354` | `FORCE_TYPE` → `set_force_type(cmdstr)` |
| token 解析 | `vic/drivers/shared_image/src/set_force_type.c:52` | `sscanf(cmdstr, "%*s %s %s %s", optstr, ncvarname, ncfilename)` — **固定 3 token，无频率字段** |
| 变量名登记 | `set_force_type.c:127-134` | 写入 `param_set.TYPE[type].varname` |
| 前缀登记 | `set_force_type.c:136-143` | 写入 `filenames.f_path_pfx[type]` |
| 元素数 | `set_force_type.c:145` | 恒为 `N_ELEM = 1` |

`N_FORCING_TYPES = 15`（`vic_driver_shared_all.h:88-106`），`MAX_FORCE_FILES = 15`
（`vic_def.h:70`），两者相等，因此任何新的 `[MAX_FORCE_FILES]` 数组都能一一对应。

**注意**：`set_force_type()` 位于 `shared_image`，理论上被所有 image 系 driver 共享；
本仓库只有 image driver，无兼容负担。

### 2.2 get_forcing_file_info()

位置：`vic/drivers/image/src/vic_force.c:514-593`。

流程：
1. 读 `time` 前两个值（`start=0, count=2`）、`units`、`calendar`；
2. `str_to_calendar()` 解析日历；`parse_nc_time_units()` 解析单位与 origin；
3. `num2date()` 得到文件首记录日期 → 写入
   `global_param.force{year,month,day,sec}[file_num]`；
4. 按 `time_units` 用 **首两个记录的间隔** 反推 `force_steps_per_day`；
5. **硬检查 1**（`:577-584`）：`force_steps_per_day != snow_steps_per_day` → `log_err`；
6. **硬检查 2**（`:585-588`）：文件 calendar != global calendar → `log_err`。

**monthly 文件在此必然失败**：daily 运行时 `nc_times[1]-nc_times[0] ≈ 31`（天），
`nearbyint(1./31.) = 0` → `force_steps_per_day = 0` → 与 `snow_steps_per_day = 1` 不等 →
`log_err`。这与用户描述完全一致。

次生影响：`force_steps_per_day = 0` 还会导致 `make_dmy()` 跳过该文件的 forceskip 计算
（见 2.3），以及 `get_global_param.c:840` 的 `SEC_PER_DAY / 0` 除零。

### 2.3 make_dmy() 中的 forceskip

位置：`vic/drivers/shared_all/src/make_dmy.c:87-101`。

```c
for (i = 0; i < MAX_FORCE_FILES; i++) {
    if (param_set.force_steps_per_day[i] != 0) {
        force_dmy = {global->force{sec,year,day,month}[i]};
        force_num = date2num(...);
        global->forceskip[i] = round((start_num - force_num)
                                     * param_set.force_steps_per_day[i]);
    }
}
```

即 forceskip = （模拟起始日期 − 文件首记录日期）× 每日记录数。这个公式**只对
"记录间隔固定为 1/force_steps_per_day 天" 成立**，对月记录不成立（月长不等）。
必须为 MONTH 单独实现。

`make_dmy()` 在 `vic_image_init.c:40` 被**所有 MPI rank** 调用。非 root rank 的
`param_set` 从未被广播（`vic_start.c:158-180` 只广播 `NF/NR/global_param/options/param`），
其 `force_steps_per_day` 保持初始 0，因此非 root **跳过**上述循环、沿用从 root 广播来的
`forceskip`。这是一个"靠巧合正确"的行为——新代码必须保持同样的性质：
**MONTH 的 forceskip 也必须在 root 上算好、随 `global_param` 广播，且非 root 的重算路径
必须同样被跳过。**

### 2.4 NF、NR、snow_steps_per_day、model_steps_per_day

- `NF` = 每个 model step 内的 snow sub-step 数；`NR` = 存放 step 平均/合计的下标（= NF 当 NF>1，否则 0）。
- 本项目 daily 运行：`MODEL_STEPS_PER_DAY = 1`、`SNOW_STEPS_PER_DAY = 1` → `NF = 1`、`NR = 0`。
- `vic_force()` 中所有读取循环都是 `for (j = 0; j < NF; j++)`，索引 `... + j`。
  **对 MONTH 变量，`+ j` 必须去掉**：同一 model step 内的所有 sub-step 共享同一个月记录。

### 2.5 forceoffset 的初始化、递增与年度重置

| 时机 | 位置 | 行为 |
|---|---|---|
| 初始化 | `initialize_global.c` | 0 |
| 首年文件打开 | `get_global_param.c:830-837` | 打开 `<prefix><startyear>.nc`，读 info |
| 跨年重置 | `vic_force.c:81-102` | `dmy[current].year != dmy[current-1].year` → `forceoffset=0`、`forceskip=0`，关旧文件、开新文件 |
| 每步递增 | `vic_force.c:384` | **无条件** `forceoffset[f] += NF` |
| 末步关闭 | `vic_force.c:376-380` | `current == nrecs-1` 时 `nc_close` |

**跨年重置逻辑对 monthly 恰好是对的**：新年第一步 `forceskip=forceoffset=0` → 索引 0 →
1 月，正是年文件的第一条记录。所以 §5 的实现只需改"递增"这一处，跨年逻辑可原样复用。

### 2.6 年度 forcing 文件切换

文件名恒为 `<prefix>%4d.nc`（`get_global_param.c:831`、`vic_force.c:94-96`）。
**一年一个文件是硬约定，不可绕过**，除非改文件名生成逻辑。因此 monthly 文件也必须
一年一个（每个 12 条记录），不能是单个跨 20 年的 240 记录文件。这直接回答了用户的
"一个全年 12-record 文件还是每年一个 12-record 文件"——**必须每年一个**。

### 2.7 LAI/FCANOPY/ALBEDO 读取循环

位置：`vic_force.c:294-367`。三段结构完全相同：

```c
for (j = 0; j < NF; j++) {
    d4start[0] = forceskip[LAI] + forceoffset[LAI] + j;      // time
    for (v = 0; v < options.NVEGTYPES; v++) {
        d4start[1] = v;                                       // veg_class
        get_scatter_nc_field_double(&filenames.forcing[LAI],
                                    param_set.TYPE[LAI].varname,
                                    d4start, d4count, dvar);
        for (i = 0; i < ncells_active; i++) {
            vidx = veg_con_map[i].vidx[v];
            if (vidx != NODATA_VEG) veg_hist[i][vidx].LAI[j] = dvar[i];
        }
    }
}
```

其前置为 `vic_force.c:271-292`：**先**用 parameter 的当月气候态填满 `veg_hist`，
`FROM_VEGHIST` 再覆盖。因此若某变量的 `*_SRC` 不是 `FROM_VEGHIST`，自动落回 parameter
climatology——这是既有行为，monthly 改动不得影响它。

`d4count = {1, 1, n_ny, n_nx}`，即**每个 veg_class 一次 netCDF 读取**。global 5min
（1680×4320）× 14 class × 3 变量 = 每步 42 次全球读取。daily 运行下这是每天 42 次；
改成 monthly 后可以做到**每月 42 次**，I/O 减少约 30 倍——这是本次改动除存储外的第二个收益。

### 2.8 NetCDF time/calendar 解析

- `str_to_calendar()`（`input_tools.c:255`）支持 `standard/gregorian/proleptic_gregorian/
  noleap/365_day/366_day/all_leap/360_day/julian`；
- `parse_nc_time_units()`、`date2num()`、`num2date()`、`leap_year()` 均在
  `vic/drivers/shared_all/src/vic_time.c`，**已经是日历感知的**，不硬编码格里高利月长；
- `num2date()` 返回 `dmy_struct{year, month, day, day_in_year, dayseconds}`。

**结论：现有 calendar 工具足以可靠表示 monthly 索引**，不触发用户清单中"calendar 工具
不足"的暂停条件。实现时**必须**用 `num2date()` 逐条解析 12 个 time 值取 `month`/`year`，
**禁止**用 `nc_times[1]-nc_times[0]` 之类的差分推断月份。

### 2.9 MPI root 读取与 scatter

`get_scatter_nc_field_double()`（`vic_mpi_support.c:2159-2179`）：仅 root `nc_open`/读，
然后 `scatter_field_double()` 分发。非 root 的 `filenames.forcing[f].nc_id` 无效但也不使用
（`vic_force.c:88`、`:374` 都有 `mpi_rank == VIC_MPI_ROOT` 保护）。

`forceskip`/`forceoffset`/`forceyear`/`forcemonth`/`forceday`/`forcesec` 全部在
`mpi_global_struct_type` 中（`vic_mpi_support.c:174-201`），随 `global_param` 广播。
**新增的 `forcefreq[MAX_FORCE_FILES]` 必须同步加入该 MPI 类型，否则多 rank 下会静默出错。**

`compare_ncdomain_with_global_domain()` 在 `vic_start.c:97-103` 对每个已注册 forcing 文件
校验 lat/lon 域一致性——monthly 文件同样会被校验，无需额外工作。

### 2.10 restart / state 恢复时 current 与 dmy 的行为

- image driver 的 restart **不保存 `current`**：`current` 恒从 0 开始
  （`vic_image.c:150`）。
- restart 靠 global parameter 的 `INIT_STATE <file>` + 重设 `STARTYEAR/STARTMONTH/STARTDAY`
  实现，`dmy[0]` 即重启日期。
- `veg_hist` **不在 state 文件中**（`state_metadata.c` 无 LAI/FCANOPY/ALBEDO 条目）。

**推论（重要）**：只要 `forceskip` 是"由 `STARTDATE` 与文件首记录日期"纯函数式算出的，
restart 分段运行与连续运行的 monthly 索引就必然一致，**无需任何 state 格式改动**。
这是设计上最关键的一条：monthly 索引必须是 `(dmy[current], 文件首记录)` 的纯函数，
不能依赖累计计数器的历史。§5.3 的实现据此设计。

### 2.11 daily / subdaily / monthly forcing 共存对 param_set 的影响

`param_set` 是**按 forcing type 索引的数组**（`param_set_struct`，
`vic_driver_shared_all.h:483-492`），每个变量独立持有 `force_steps_per_day[]`、
`FORCE_DT[]`。因此 met 走 STEP、veg 走 MONTH **不存在共享标量冲突**。

唯一的耦合点是 `get_forcing_file_info()` 里那句全局性的
`force_steps_per_day != snow_steps_per_day` 检查——必须改成按频率分支，
**且 STEP 分支必须保持一字不变**，否则会影响气象 forcing（触发用户的暂停条件）。

### 2.12 多个 FORCE_TYPE 指向同一 NetCDF prefix / 重复 handle

**当前行为（已确认）**：`get_global_param.c:816-841` 对每个 `file_num` 独立
`nc_open()`，`vic_force.c:88-101` 跨年时对每个 `file_num` 独立 `nc_close()`+`nc_open()`，
`vic_force.c:376-380` 末步对每个 `file_num` 独立 `nc_close()`。

即：**LAI、FCANOPY、ALBEDO 指向同一 prefix 时，同一文件会被打开 3 个独立的 `nc_id`。**

这是**安全的**：
- netCDF-C 允许同一文件多个只读 handle；
- 每个 handle 的关闭是独立配对的（开 3 次、关 3 次），不会出现"错误关闭"；
- `forceoffset` 是按 type 索引的独立计数器，**不会互相污染**。

代价仅为 3 倍的文件句柄和元数据缓存。global 场景下 3 个 handle 完全可接受。

**设计决定：不引入 handle 共享/引用计数。** 理由：共享需要引入引用计数与 alias 表，
是对公共 forcing 文件管理逻辑的实质改动，属于用户清单中"显著改变文件管理"的暂停条件；
而收益（省 2 个句柄）微不足道。§8 会把这一点列为"已评估并主动放弃"的选项。

### 2.13 FillValue / NaN 的当前行为

`get_nc_field_double()`（`vic/drivers/shared_image/src/get_nc_field.c`）**不做任何
fill/NaN 检查**，`scatter_field_double()` 也不做。`_FillValue`（NC_FLOAT 默认
`9.96921e+36`）会**原样进入 `veg_hist[i][vidx].LAI`**。

因此用户提到的"静默变成 0"**不是**当前行为——当前行为是**静默变成 1e36**，
后果更隐蔽也更严重（能量平衡会爆掉但可能不报错）。

唯一相关的既有保护是 `vic_force.c:433-442` 对 `fcanopy < MIN_FCANOPY` 的下限钳制
（会 `log_warn` 并抬到 `MIN_FCANOPY`），**只管下限，不管上限，也不识别 fill**。

**设计决定：新增显式校验（见 §6.4），对 active tile 上的非有限值或超出物理范围的值
`log_err` 终止。** 这属于新增保护，不改变既有 daily 路径的数值行为（daily 路径若本来就
干净，新检查不会触发）。

### 2.14 plugin 现成 MONTH 机制的可复用性

plugin 层已有：
- 频率枚举 `FORCE_STEP/FORCE_DAY/FORCE_MONTH/FORCE_YEAR`（`plugin_def.h:229-238`）；
- 4-token 语法 `PLUGIN_FORCE_TYPE <VAR> <ncvar> <FREQ> <prefix>`
  （`plugin_set_force_type.c:53, 143-159`）；
- 月边界递增与 `forcerun` 门控（`plugin_forcing_utils.c:216-255`）；
- MONTH 的 12-record 校验（`plugin_get_forcing_file.c:171-181`）。

**但该实现有两个已确认缺陷，不可直接复制进 core：**

**缺陷 1 — forceskip 下溢**（`plugin_get_forcing_file.c:245-247`）：
```c
plugin_global_param.forceskip[type] = start_dmy.month - force_dmy.month;
```
`forceskip` 是 `unsigned int`。若模拟从 3 月开始而文件首记录是 6 月（或任何
`start_month < force_month` 的情形），结果下溢成约 42 亿。而且完全没有考虑年份差。
本项目场景（文件首记录固定 1 月、模拟从任意月开始）恰好 `start ≥ force`，所以生产中
没暴露，但这是一颗定时炸弹。

**缺陷 2 — 递增采用"步首"语义而非"步末"语义**（`plugin_forcing_utils.c:216-234`）：
plugin 在 `plugin_start_forcing()` 里比较 `dmy[current]` 与 `dmy[current-1]` 来递增，
core 则在 `vic_force()` 末尾无条件 `+= NF`。两套语义混在一个 `vic_force()` 调用里
容易出错。更重要的是，plugin 的累计式递增**依赖 `current-1` 存在**，是有状态的；
而 §2.10 已论证 monthly 索引必须是纯函数才能保证 restart 一致性。

**设计决定：沿用 plugin 的*语法约定*（token 位置、MONTH/STEP 关键字）以保持用户体验
一致，但在 core 中用*纯函数式索引*重新实现（§5.3），不复制 plugin 的计数器逻辑。**

---

## 3. 备选接口方案对比

### 方案 A（推荐）：`FORCE_TYPE` 增加可选频率 token

```
FORCE_TYPE  LAI  lai  MONTH  /path/veghist_
FORCE_TYPE  AIR_TEMP  tas  /path/met_       # 旧语法保留
```

- **侵入性**：改 `set_force_type.c` 解析 + `get_forcing_file_info()` 加分支 +
  `vic_force.c` 索引分支 + `make_dmy.c` 加 MONTH 分支 + `global_param` 加一个数组
  + MPI 类型加一块。约 6 个文件。
- **向后兼容**：完全兼容。token 数判别，旧文件 0 改动。
- **错误检测**：强。可在解析期就拒绝 `FORCE_TYPE PREC prcp MONTH ...`
  （MONTH 白名单仅 LAI/FCANOPY/ALBEDO）。
- **粒度**：每变量独立，支持 monthly LAI + daily albedo 混用。
- **一致性**：与 `PLUGIN_FORCE_TYPE` 语法完全对齐，用户无需记两套。

### 方案 B：独立全局开关 `VEGHIST_FREQ MONTH`

- **优点**：解析最简单（一个 bool/enum），完全不碰 `FORCE_TYPE` 语法。
- **缺点**：
  1. 粒度粗——三个变量被绑成一组，无法 monthly LAI + daily albedo；
  2. 语义分散——"这个文件是月的"这个事实写在离 `FORCE_TYPE` 很远的地方，
     配置文件可读性差，也更容易出现"改了 FORCE_TYPE 忘了改 FREQ"的静默错配；
  3. 与 plugin 已有约定不一致，用户要记两套心智模型；
  4. 若将来要给 CATM 或 CHANNEL_IN 加频率，这个开关无法扩展。
- **结论：不推荐**，除非用户明确偏好最小解析改动。

### 方案 C：把 veg-history 读取整体迁进一个新 plugin

- **优点**：core 零改动，直接复用 plugin 频率框架。
- **缺点**：
  1. `veg_hist` 的所有权要从 core 转到 plugin，而 `vic_force.c:271-292` 的
     climatology 初始化、`:429-445` 的 fcanopy 钳制、`:466-482` 的 NR 平均都在 core，
     必须拆散或重复；
  2. plugin hook 顺序在 `vic_run()` **之后**（`plugin_force()` 在 `vic_force()` 末尾，
     但 `plugin_run()` 在 `vic_run()` 之后），时序需要仔细论证；
  3. 破坏 `FROM_VEGHIST` 这一 upstream VIC 概念的连续性，未来 merge upstream 冲突大；
  4. 实际上是**更大**的侵入，只是侵入点换了地方。
- **结论：不推荐。**

### 选择依据小结

| 判据 | A | B | C |
|---|---|---|---|
| 代码侵入性 | 中（6 文件、局部分支） | 小 | 大 |
| 向后兼容性 | 完全 | 完全 | 完全 |
| 错误检测能力 | 强（解析期白名单） | 弱 | 中 |
| 与既有约定一致 | 高 | 低 | 中 |
| 可扩展性 | 高 | 低 | 高 |

**采用方案 A。**

---

## 4. 新 global parameter 语法（定稿）

```
# 频率 token 可选；省略 = STEP = 现有行为
FORCE_TYPE  <VARNAME>  <nc_varname>  [<FREQ>]  <path_prefix>
```

- `<FREQ>` ∈ `{STEP, MONTH}`（本期实现范围）。
  - `DAY`、`YEAR` 关键字**保留但拒绝**（`log_err` 明确说明"暂未在 core 实现"），
    以免与 plugin 语法产生"看着支持其实不支持"的错觉。
- `MONTH` 白名单：`LAI`、`FCANOPY`、`ALBEDO`。其他变量指定 `MONTH` → 初始化期 `log_err`。
- 若某变量声明了 `MONTH`，但对应的 `LAI_SRC`/`FCAN_SRC`/`ALB_SRC` 不是 `FROM_VEGHIST`
  → `log_err`（避免"配了但没生效"的静默失效）。
- 反之 `*_SRC = FROM_VEGHIST` 而频率为 STEP → 保持现有 daily 行为，不报错。

最小示例 global parameter 片段：

```
MODEL_STEPS_PER_DAY   1
SNOW_STEPS_PER_DAY    1
RUNOFF_STEPS_PER_DAY  1
STARTYEAR  2003
STARTMONTH 1
STARTDAY   1
ENDYEAR    2003
ENDMONTH   12
ENDDAY     31
CALENDAR   PROLEPTIC_GREGORIAN

LAI_SRC    FROM_VEGHIST
FCAN_SRC   FROM_VEGHIST
ALB_SRC    FROM_VEGHIST

FORCE_TYPE  AIR_TEMP  tas      /data/met/met_
FORCE_TYPE  PREC      prcp     /data/met/met_
FORCE_TYPE  PRESSURE  ps       /data/met/met_
FORCE_TYPE  SWDOWN    dswrf    /data/met/met_
FORCE_TYPE  LWDOWN    dlwrf    /data/met/met_
FORCE_TYPE  VP        vp       /data/met/met_
FORCE_TYPE  WIND      wind     /data/met/met_
FORCE_TYPE  LAI       lai      MONTH  /data/veghist/veghist_
FORCE_TYPE  FCANOPY   fcanopy  MONTH  /data/veghist/veghist_
FORCE_TYPE  ALBEDO    albedo   MONTH  /data/veghist/veghist_
```

---

## 5. monthly NetCDF 契约与索引算法

### 5.1 文件契约

- **一年一个文件**：`<prefix><YYYY>.nc`（§2.6 论证为硬约束）。
- 维度：`time = 12`、`veg_class = NVEGTYPES`、`lat`、`lon`。
- 变量：`lai(time, veg_class, lat, lon)`、`fcanopy(...)`、`albedo(...)`，
  三者可同文件也可分文件（§2.12 已论证同文件安全）。
- `time` 必须带合法 `units`（`<unit> since <origin>`）与 `calendar`。
- **时间戳约定：每月第一天 00:00**（推荐）。
  - 理由：`get_forcing_file_info()` 用首记录构造 `force{year,month,day,sec}`，
    月初 00:00 使 `forceday=1, forcesec=0`，与 met 文件的 `STARTDAY` 语义对齐，
    也让 `forceskip` 的月差计算无需处理"记录时间戳落在月中导致跨月归属歧义"。
  - 月中（如 15 日）也能工作，因为索引只用 `month`/`year` 字段；但会让
    `forceday=15` 与 met 的 `forceday=1` 不一致，日志和排错时容易误判。**定为月初。**
- `veg_class` 长度必须等于 parameter 文件的 `NVEGTYPES`（沿用
  `lu_start.c:54-61` 的校验模式）。
- lat/lon 由既有 `compare_ncdomain_with_global_domain()` 校验。

### 5.2 启动期校验（全部为 `log_err` 硬失败）

1. `time` 维长必须 == 12；
2. 逐条 `num2date()` 解析 12 个 time 值，要求 `year` 全部等于文件名年份，
   `month` 严格为 1,2,...,12（**由此同时覆盖"重复"、"缺月"、"乱序"三种错误**）；
3. 文件 `calendar` == `global_param.calendar`（沿用既有检查）；
4. `veg_class` 维长 == `options.NVEGTYPES`；
5. 覆盖范围：模拟期跨越的**每一个年份**都必须存在对应文件。
   - 当前 core 是"跨年时才 open"（`vic_force.c:94-101`），末年缺文件要跑到那一年才报错。
   - **改进：在初始化期预检 `startyear..endyear` 每个 `<prefix><YYYY>.nc` 的存在性**
     （只 `nc_open`/`nc_close`，不读数据），让缺文件在第 0 步就失败而不是第 300 天。

关于"首尾年份只包含模拟月份子集"：**不允许**。契约要求每个年文件都是完整 12 条。
理由是 §5.3 的索引依赖"记录 k ↔ 月份 k+1"这一恒等式；允许子集会引入偏移量协商，
显著增加出错面。生产侧生成完整 12 月文件的成本可忽略（1979–2002 本来就是
climatology 回填，2003–2022 本来就是完整逐月）。

### 5.3 索引算法（纯函数式）

对频率为 MONTH 的变量 `f`：

```
forceskip[f]  = (startyear  - forceyear[f]) * 12 + (startmonth - forcemonth[f])
forceoffset[f] = dmy[current].month - startmonth        // 仅在起始年内
d4start[0]    = forceskip[f] + forceoffset[f]           // 注意：不加 j
```

跨年后（`vic_force.c:81-102` 既有逻辑）`forceskip = forceoffset = 0`，此时改为：

```
forceoffset[f] = dmy[current].month - 1                 // 0..11
d4start[0]     = 0 + (dmy[current].month - 1)
```

两式可统一写成**一个纯函数**，这是实现的核心：

```c
/* 返回 monthly forcing 在当前年文件中的 time 索引 */
static size_t
monthly_force_index(size_t f, dmy_struct *dmy_cur)
{
    if (dmy_cur->year == global_param.forceyear[f]) {
        /* 起始年：文件首记录未必是 1 月（虽然契约要求是，但不假设） */
        return (size_t)(dmy_cur->month - global_param.forcemonth[f]);
    }
    /* 后续年份：文件从 1 月开始 */
    return (size_t)(dmy_cur->month - 1);
}
```

**这个函数只依赖 `dmy[current]` 和文件首记录，不依赖任何累计状态**，因此：
- 月内每一天返回同一值（要求 3 ✅）；
- 1/31 → 2/1 自动切换（要求 4 ✅）；
- 闰年 2/29 与 2/28 返回同一值（要求 6 ✅，因为完全不看 day）；
- 12/31 → 次年 1/1：跨年逻辑关文件开新文件，`month=1` → 索引 0（要求 5 ✅）；
- 非 1 月 1 日起始：`forcemonth[f]` 由文件首记录给出，差值正确（要求 7 ✅）；
- **restart 与连续运行必然一致**（要求 7 ✅），因为不存在需要恢复的计数器；
- 日历无关（要求 6 ✅），不涉及任何月长常数。

`forceoffset[f] += NF` 那一行（`vic_force.c:384`）对 MONTH 变量**跳过**，
STEP 变量保持不变。

**下溢防护**：`dmy_cur->month - forcemonth[f]` 在起始年若为负说明文件首记录晚于
模拟起始月 → 初始化期就应 `log_err`（校验 5.2 的第 5 条 + 一条显式的
"forcing 起始晚于模拟起始"检查）。这正是 §2.14 缺陷 1 的修复。

### 5.4 get_forcing_file_info() 的 MONTH 分支

```
if (forcefreq[f] == FORCE_MONTH):
    # 不推导 force_steps_per_day，也不与 snow_steps_per_day 比较
    param_set->force_steps_per_day[f] = 0        # 显式标记为"非按日"
    param_set->FORCE_DT[f]            = MISSING  # 避免 get_global_param.c:840 除零
    执行 5.2 的 12-record 校验
else:
    # 原样保留现有 STEP 逻辑，一行不改
```

`get_global_param.c:838-841` 的 `FORCE_DT = SEC_PER_DAY / force_steps_per_day` 必须
加 MONTH 分支，否则除零。

`make_dmy.c:88` 的 `if (force_steps_per_day[i] != 0)` 因为 MONTH 下该值为 0 而
**自动跳过**——所以 MONTH 的 forceskip 需要在 `make_dmy()` 里单独加一个 MONTH 分支
（在 root 上算，随 `global_param` 广播；非 root 的 `forcefreq` 也已广播但
`force_steps_per_day` 为 0，需要确保非 root 不会重算出错误值——最稳妥的做法是
在 MONTH 分支同样加 `param_set` 有效性判据，或干脆把 MONTH forceskip 计算移到
`get_global_param()` 内部，与文件打开同处，天然只在 root 执行）。

**实现决定：把 MONTH 的 forceskip 计算放在 `get_forcing_file_info()` 内**（root-only
调用路径），不动 `make_dmy.c`。这样 `make_dmy.c` 零改动，减少一个文件的侵入面。

---

## 6. 需要改动的文件清单

| 文件 | 改动 | 风险 |
|---|---|---|
| `vic/vic_run/include/vic_def.h` | `global_param_struct` 加 `unsigned short int forcefreq[MAX_FORCE_FILES]` | 低 |
| `vic/drivers/shared_all/include/vic_driver_shared_all.h` | 加 `FORCE_FREQ_STEP/MONTH` 枚举 | 低 |
| `vic/drivers/shared_all/src/initialize_global.c` | `forcefreq[i] = FORCE_FREQ_STEP` | 低 |
| `vic/drivers/shared_image/src/set_force_type.c` | 4-token 解析 + MONTH 白名单 | 中（解析兼容性） |
| `vic/drivers/shared_image/src/vic_mpi_support.c` | `mpi_global_struct_type` 加 `forcefreq` 块 | **高**（漏了会静默出错） |
| `vic/drivers/image/src/vic_force.c` | `get_forcing_file_info()` MONTH 分支；三段 veghist 读取的索引分支；`forceoffset += NF` 的频率门控；FillValue 校验 | **高** |
| `vic/drivers/image/src/get_global_param.c` | `FORCE_DT` 除零防护；`*_SRC` 与频率的一致性校验；多年文件存在性预检 | 中 |
| `vic/drivers/image/src/display_current_settings.c` | 打印每个 forcing 的频率 | 低 |

**明确不改**：`make_dmy.c`、`vic_run/`、任何 plugin、routing、MODFLOW、state/restart
读写路径。

### 6.4 FillValue / 物理范围校验（新增，按 §0 决定）

在三段 veghist 读取的 `dvar[i]` 赋值处，对 `vidx != NODATA_VEG` 的 active tile 判定
有效性：

```c
static bool
veghist_value_is_valid(double v, unsigned short int type)
{
    if (!isfinite(v)) return false;
    switch (type) {
        case LAI:     return (v >= 0.0 && v <= VEGHIST_LAI_MAX);   /* 20.0 */
        case FCANOPY: return (v >= 0.0 && v <= 1.0);
        case ALBEDO:  return (v >= 0.0 && v <= 1.0);
        default:      return true;
    }
}
```

无效时**不写入** `veg_hist`，从而保留 `vic_force.c:271-292` 已经填好的当月
parameter climatology，并发一条限流警告：

```c
if (!veghist_value_is_valid(dvar[i], LAI)) {
    warn_veghist_invalid(LAI, i, v, d4start[0]);   /* 见下方限流 */
} else {
    veg_hist[i][vidx].LAI[j] = dvar[i];
}
```

**警告限流**（沿用 `rout_basin_run.c:30-48` 的 `ROUT_LEAKAGE_WARN_LOG_LIMIT` 模式）：

```c
#define VEGHIST_INVALID_WARN_LOG_LIMIT 20ULL
```

前 20 条逐条打印（含 cell、veg_class、time index、变量名、原始值），第 20 条时
额外打印一次"后续同类警告将被抑制"。同时维护一个**全程累计计数器**，在
`vic_image_finalize()` 前打印总数，确保大规模坏数据不会因为限流而被完全掩盖。

**注意实现顺序依赖**：该回退能成立，完全依赖 `vic_force.c:271-292` 的 climatology
初始化在每个 model step 都先跑一遍。这一点也是 §10.5 的 I/O 缓存优化必须
重新论证的原因——若引入"月内跳过读取"的缓存，climatology 重填与坏值回退的
交互必须重新验证。

**行为变化说明**：既有 daily 路径若数据干净，数值结果不变；若数据带 fill，
原为"静默传播 1e36"，现变为"警告 + 使用 climatology"。这是修正，但属行为变化，
需在交付说明与 §9 中明示。

---

## 7. 测试计划

### 7.1 单元测试（先做）

放在 worktree 的 `tests/unit/` 下，独立于 VIC 主程序编译（纯函数抽出后可直接链接）：

| # | 用例 | 期望 |
|---|---|---|
| 1 | 旧 3-token `FORCE_TYPE` 解析 | freq == STEP，varname/prefix 与现状一致 |
| 2 | 4-token `MONTH` 解析 | freq == MONTH |
| 3 | 4-token `STEP` 显式声明 | freq == STEP |
| 4 | `FORCE_TYPE PREC prcp MONTH ...` | `log_err`（白名单） |
| 5 | `FORCE_TYPE LAI lai DAY ...` | `log_err`（本期未实现） |
| 6 | `monthly_force_index` 起始年 1 月起 | 0 |
| 7 | 同上，1 月每一天（1–31） | 恒为 0 |
| 8 | 1/31 → 2/1 | 0 → 1 |
| 9 | 平年 2/28 → 3/1 | 1 → 2 |
| 10 | 闰年 2/29 | 恒为 1 |
| 11 | 闰年 2/29 → 3/1 | 1 → 2 |
| 12 | 12/31 → 次年 1/1（含年文件切换） | 11 → 0 |
| 13 | 非 1 月 1 日起始（如 2003-04-01） | 3 |
| 14 | 非月初起始（如 2003-04-17） | 3 |
| 15 | 结束在月中（2003-07-15） | 最后一步 == 6 |
| 16 | restart 在月中（2003-07-15 起 restart） | 与连续运行同日索引相同 |
| 17 | restart 在年末（2003-12-31 → 2004-01-01） | 与连续运行相同 |
| 18 | `noleap` calendar 全年 | 逐日索引与 proleptic_gregorian 的非闰年一致 |
| 19 | monthly 文件缺一个月（time=11） | `log_err` |
| 20 | time 记录重复（1,1,2,...） | `log_err` |
| 21 | time 记录乱序（1,3,2,...） | `log_err` |
| 22 | 文件 calendar ≠ global calendar | `log_err` |
| 23 | `veg_class` 维长 ≠ NVEGTYPES | `log_err` |
| 24a | active tile 出现 FillValue（1e36） | `log_warn` + 该 tile 保留当月 climatology 值 |
| 24b | active tile 出现 NaN | 同上 |
| 24c | LAI = -1 / fcanopy = 1.5 / albedo = 2.0 | 同上（超物理范围） |
| 24d | 坏值数 > 20 | 前 20 条打印，之后抑制，结束时打印累计总数 |
| 24e | 坏值出现在 `NODATA_VEG` tile | 不警告、不影响（非 active） |
| 25 | LAI/fcanopy/albedo 共用同一文件 | 3 handle 独立，索引互不污染 |
| 26 | 三变量分属不同文件 | 正常 |

（覆盖用户清单 1–20 全部条目；用户第 1 条"daily 旧接口保持原行为"由用例 1、3 与 §7.2
回归共同保证。）

### 7.2 monthly vs daily-expanded 等价性回归（最重要）

构造**极小 synthetic domain**（建议 4×4 cell、3 个 veg_class、2 年），两套 forcing：

- **A**：`veghist_YYYY.nc`，`time=12`；
- **B**：`veghist_daily_YYYY.nc`，`time=365/366`，每天填该月的值。

**关键：A 与 B 必须用相同 dtype（建议 `float32`）写入完全相同的数值**，
且 B 的每日值由 A 的月值直接复制（不经任何再计算）。

**bitwise 一致性论证**：两条路径最终都执行
`veg_hist[i][vidx].LAI[j] = (double) dvar[i]`，`dvar[i]` 由 netCDF 从相同的 float32
位模式提升为 double——IEEE-754 float→double 是精确的，无舍入。`NF = 1` 时
`average(x, 1) == x`。因此 **`veg_hist` 应当逐位相同**，进而下游全部逐位相同。
**目标定为 bitwise 一致；若未达成，说明存在真实的逻辑差异，必须定位而非用容差掩盖。**

逐日比对变量：`OUT_LAI`、`OUT_FCANOPY`、`OUT_ALBEDO`、`OUT_NET_SHORT`、`OUT_LATENT`、
`OUT_SENSIBLE`、`OUT_EVAP`、`OUT_RUNOFF`、`OUT_BASEFLOW`、`OUT_WATER_ERROR`、
`OUT_ENERGY_ERROR`，以及最终 state 文件全变量。

输出：`monthly_vs_daily_equivalence.json`（每变量的 max abs diff、max rel diff、
bitwise 相同的记录数/总记录数）。

### 7.3 其余测试

- **旧接口回归**：用未改动的 daily veghist 配置，在 `modflow_coupled` 与
  `monthly_veghist_forcing` 两个可执行文件上跑同一 case，要求 bitwise 一致。
  这是"不破坏现有行为"的最强证据。
- **MPI 一致性**：同一 monthly case 用 1 rank 与 4 rank 跑，要求 bitwise 一致
  （验证 `forcefreq` 广播正确）。
- **连续 vs 分段 restart**：24 个月连续运行 vs 分成 3 段（含一次月中断点、
  一次年末断点），要求最终 state bitwise 一致。
- **ASan**：小 domain 用 `-fsanitize=address,undefined` 单 rank 编译运行，
  要求零报告。（`-O3 -fopenmp` 需临时降为 `-O1` 并关 OpenMP 以减少误报。）
- **既有 VIC 单元测试**：`tests/unit/` 现有用例全部通过。

### 7.4 执行方式

- 编译与所有 smoke 均在 worktree `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC_monthly_veghist`
  内进行，产物为 `vic_image.exe`，**不触碰 `VIC/vic/drivers/image/vic_image.exe`**。
- Slurm 提交，Python 用 `/home/WUR/liu297/miniconda3/envs/vic_global/bin/python`。
- 测试输出写到独立目录（建议
  `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Simulation/monthly_veghist_test/`），
  **不进 git**。

---

## 8. 已评估并主动放弃的选项

| 选项 | 放弃理由 |
|---|---|
| 同 prefix 多变量共享 netCDF handle | §2.12：当前多 handle 已安全，共享需引入引用计数，属"显著改变文件管理" |
| 复用 plugin 的 forceoffset 累计器 | §2.14：累计式有状态，威胁 restart 一致性；且 plugin 版有下溢缺陷 |
| 单个跨年 240-record monthly 文件 | §2.6：文件名 `<prefix>%4d.nc` 是硬约定，改动会波及气象 forcing 路径 |
| 首尾年允许部分月份 | §5.2：破坏"记录 k ↔ 月 k+1"恒等式，出错面显著增大 |
| 月间线性插值 | 用户明确禁止；且会破坏与 daily-expanded 的等价性 |
| 方案 B（`VEGHIST_FREQ`）/ 方案 C（新 plugin） | §3 |

---

## 9. 向后兼容性说明

1. **旧 global parameter 文件零改动可运行**：3-token `FORCE_TYPE` → `FORCE_FREQ_STEP`
   → 走原有代码路径。
2. **NAT-S（`FROM_VEGPARAM`/`FROM_VEGLIB`）完全不受影响**：本次改动只在
   `options.LAI_SRC == FROM_VEGHIST` 等分支内生效，`vic_force.c:271-292` 的
   climatology 初始化一字不改。
3. **state / restart 格式不变**（§2.10）。
4. **气象 forcing 代码路径不变**（§2.11、§5.4）。
5. **唯一的行为变化**：新增的 FillValue / 物理范围校验会让原本带 fill 值的脏输入
   从"静默产生 1e36"变为"限流警告 + 使用当月 parameter climatology"。
   这是修正而非回归，但需在交付说明中明示。数据干净时数值结果 bitwise 不变。

---

## 10. 已知限制与后续风险

1. **DAY / YEAR 频率在 core 未实现**，只在 plugin 侧可用。若将来 NAT-PCV 需要
   core 侧的 annual veg forcing，需要再次扩展。
2. **`forceoffset` 是 `unsigned short int`**，MONTH 下最大 11，无溢出风险；
   但若将来支持"多年单文件"会溢出，届时需改类型。
3. **plugin 侧 `plugin_get_forcing_file_skip()` 的 unsigned 下溢缺陷仍然存在**
   （§2.14 缺陷 1）。本次改动**不修**（超出范围，且属 plugin 逻辑），
   但已记录，建议单独开 issue。
4. **`vic_force.c:202-215` 的 `options.LAKES` 分支使用了循环外的陈旧 `j`**，
   是既有 bug。本项目 `LAKES = FALSE`，不触发。本次**不修**，仅记录。
5. **I/O 收益依赖 `forcerun` 门控**：如果只改索引而每步仍然读 42 次，
   存储省了但 I/O 没省。实现时必须加"仅在月首 model step 真正读取、
   其余步复用上一步 `veg_hist` 值"的门控——但**必须确认 `veg_hist` 不会被
   `vic_force.c:271-292` 的 climatology 初始化在下一步覆盖**。
   ⚠️ **注意：`:271-292` 每步都会用 climatology 重填 `veg_hist`**，
   所以"跳过读取"会导致月内第 2 天起退回 climatology——**门控必须配合一个
   月值缓存**，或者干脆每步都读（正确但慢）。
   **实现时先做"每步都读、索引正确"的版本保证正确性，再在等价性测试通过后
   加缓存优化并重跑等价性测试。**
6. **1979–2002 回填数据**按已锁定契约（重复 2003–2022 月气候态）生成，
   本接口对此无感知——接口只负责索引，不负责数据来源。
7. **正式 monthly 文件必须等待修正后的 Cv/canopy 产品**；现有 1979 daily pilot
   （Slurm job `42017349_1979`）仅作 daily-reference 候选，**不作为正式 forcing，
   也不被本次改动覆盖或删除**。

---

## 11. 负责人确认事项（已全部关闭，见 §0）

1. ✅ **接口语法**：方案 A。
2. ✅ **首尾年完整性**：每个年文件必须完整 12 条记录。
3. ✅ **FillValue 策略**：`log_warn` + 回退当月 climatology（结构性错误仍 `log_err`）。
4. ✅ **时间戳约定**：每月第一天 00:00。

原始需求清单中其余"必须暂停确认"的条件**均未触发**：
- ✅ 可保持 `FORCE_TYPE` 语法兼容；
- ✅ 不需要改 state/restart 格式；
- ✅ 不需要改动影响气象 forcing 的公共逻辑；
- ✅ 同文件多变量可安全共存；
- ✅ 现有 calendar 工具足以表示 monthly 索引；
- ✅ 已在独立 branch + worktree 中隔离；
- ✅ "monthly 与 daily 不能等价" —— 已验证为**逐位等价**（见 §-1）。

---

## 12. 执行进度

1. ✅ 负责人确认 §11 的 4 项（2026-08-13）；
2. ✅ 实现 §6 的文件改动（"每步都读、索引正确"的版本），commit `6b2dc8f2`；
3. ✅ 生成最小 synthetic monthly/daily NetCDF 脚本（交付物 #11）；
4. ✅ 等价性回归 + JSON 摘要（交付物 #5、#7）；
5. ✅ 旧接口、MPI、restart、ASan 全部回归（交付物 #6）；
6. ✅ 编译/运行说明与兼容性说明（交付物 #8、#9、#10），见测试套件 README；
7. ⏳ **未做**：§10.5 的月内 I/O 缓存优化。当前 monthly 模式每个 model step 仍读一次
   当月记录（相比 daily 已省掉 NF 倍 sub-step 读取，且存储省 ~30 倍）。
   要做缓存必须同时处理 `vic_force.c:271-292` 每步重填 climatology 的交互，
   并**重跑**整套等价性测试；
8. ⏳ **未做**：全球 5min 规模化 smoke。建议在正式 Cv/canopy 产品就绪后，
   先跑一个月全球单核 smoke，再进入长模拟。

**尚不可用于正式运行**：正式 monthly forcing 文件仍需等待修正后的 Cv/canopy 产品。
本次交付证明的是**接口正确**，不是数据就绪。
