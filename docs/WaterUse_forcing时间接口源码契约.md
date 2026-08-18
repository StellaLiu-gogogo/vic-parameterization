# Water-use forcing 的时间接口源码契约

> 日期：2026-08-17
> 权威源码：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> 目的：锁定新 forcing 产品必须满足的时间轴规则，并判定 legacy 产品中
> 时间轴缺陷的实际后果。

---

## 1. 文件如何被选中

`plugin_forcing_utils.c:66-83`：启动时对每个 plugin forcing type 打开
**起始年**的文件，文件名由 `f_path_pfx + startyear + ".nc"` 拼成。
运行中按年切换文件，同样只靠文件名。

> **VIC 从不检查第 YYYY 年的文件里装的是不是第 YYYY 年的数据。**

## 2. 只有起始年文件被校验

`plugin_get_forcing_file_info()`（`plugin_get_forcing_file.c:34-202`）
**每个 forcing type 只被调用一次**（`plugin_forcing_utils.c:77`），
且只作用于起始年文件。其中：

| 检查 | 源码 | 失败后果 |
|---|---|---|
| 读 `time` 维长度 | `:56-64` | 缺 `time` 维即报错 |
| 读 `time:units` 与 `time:calendar` | `:73-76` | **`calendar` 属性缺失会取属性失败** |
| 首记录日期必须等于气象 forcing 的起始日期 | `:99-116` | `log_err` 中止 |
| `FORCE_YEAR` 必须恰好 1 个时间步 | `:181-190` | `log_err` 中止 |
| `FORCE_MONTH` 必须恰好 12 个时间步 | `:169-179` | `log_err` 中止 |
| `calendar` 必须与 VIC 时钟一致 | `:193-197` | `log_err` 中止 |

## 3. `forceskip` 的取值

`plugin_get_forcing_file_skip()`（`:207-262`）：

| 频率 | `forceskip` |
|---|---|
| `FORCE_STEP` / `FORCE_DAY` | `(start_num − force_num) × steps_per_year / days_per_year` |
| `FORCE_MONTH` | `start_month − force_month` |
| **`FORCE_YEAR`** | **恒为 0** |

`wu_force.c:96-97`：实际读取位置 = `forceskip + forceoffset`。
年度 forcing 因此**永远读第 0 条记录**。

---

## 4. 对新产品的硬性要求

1. 年度 forcing：**每个文件恰好 1 个时间步**，时间值取该年 1 月 1 日 00:00。
2. 月度 forcing：**每个文件恰好 12 个时间步**，且第 1 条为 1 月。
3. **每个文件都必须写 `calendar` 属性**，且与 VIC 时钟一致（本项目为 `standard`）。
4. `time:units` 必须是合法 CF（`days since YYYY-MM-DD HH:MM:SS`）。
   **禁止** `years since …`、缺 `since`、以及首字母大写的 `Days since …`。
5. 起始年（1979）文件的首记录日期必须等于气象 forcing 的起始日期。
6. 所有 sector、所有变量、所有年份必须使用**同一套** units 与 calendar。
7. 因为 VIC 不校验年份，**文件名年份与内部年份一致性必须由本项目的 QA 保证**，
   并作为发布前的阻断性检查。

---

## 5. legacy 缺陷的实际后果判定

| 缺陷 | 数量 | 位置 | 判定 |
|---|---|---|---|
| 文件名年份 ≠ 内部年份 | 123 | 全部在 `waterUseForcing`，其中 114 个是 `historic/industrial/output/gwfrac`（内部一律 1900） | **未进入任何 VIC 运行**；且即使进入，`FORCE_YEAR` 的 `forceskip=0` 也不会错位——但会让「1901 年的文件」实际携带 1900 年的时间戳，属于 provenance 缺陷 |
| 缺 `calendar` 属性 | 2,064 | 全部在 `livestock/output/monthly/ssp126` 与 `ssp370` | **未进入任何 VIC 运行**（这些是按年合并前的月度中间件）。若直接喂给 VIC 会在起始年读属性时失败 |
| 时间轴无法按 CF 解码 | 4,686 | ISIMIP 原始输入（`years since 1901-1-1`）与 population downscaling factors（units 无 `since`） | 均为**原始输入/中间件**，不是 VIC forcing。但它们使任何标准工具链无法直接解码，必须在生产线入口显式处理 |
| units/calendar 组合不统一 | ≥8 种 | 全库 | 新生产线必须统一 |

> 结论：这些缺陷**没有污染 Marin 已完成的运行**，但它们说明 legacy 产物在时间语义上
> 没有统一契约。新生产线把上述 7 条要求写成发布前的阻断性检查。

---

## 6. 待补充

- `forceoffset` 在年内的推进逻辑（`plugin_forcing_utils.c:190-235`）尚未逐行审计，
  月度 forcing 在闰年/年末的行为需要单独确认。
- `DISCHARGE`（baseflow）forcing 走同一套接口；Marin 的
  `baseflow_1979.nc` 纬度坐标损坏导致 job 66398429 中止，属 routing forcing 支线。
