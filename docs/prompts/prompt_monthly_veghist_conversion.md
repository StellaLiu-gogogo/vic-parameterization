# 任务：把 monthly vegetation-history 产品转成 VIC 可读的逐年 forcing

VIC-WUR 的 image driver 现在支持按**月**读取 LAI / fcanopy / albedo，不必再把月值
复制成逐日记录（省 25 倍存储）。接口已实现并验证，但**现有的月产品还不能直接喂给 VIC**。
你的任务是做这个转换。

**动手前请读 §3**，那里有一条会让整批文件作废的硬约束。

## 1. 目标

把 2003–2022 的月尺度植被产品，转成 VIC image driver 能读的形式，并按已锁定的规则
回填 1979–2002。最终交付 **1979–2019 每年一个文件**。

（上限是 2019 不是 2022：气象 forcing 只到 2019，植被产品的最后三年用不上。）

## 2. 源产品

```
/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/vegetation/final_vic14/
    lai_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
    fcanopy_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
    albedo_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc
```

结构：`time = 240`（2003-01 至 2022-12）、`veg_class = 14`、`lat = 1680`、`lon = 4320`。
合计约 23 GB。

**这些是已验收的产品，只读，不要修改或覆盖。**

## 3. 硬约束：时间轴必须重写

源产品的 `time:units` 是 **`"months since 2003-01-01"`**。

VIC 的 `str_to_timeunits`（`vic/drivers/shared_all/src/input_tools.c:295-311`）
**只接受 SECONDS / MINUTES / HOURS / DAYS**，遇到 `months` 会
`log_err("Unknown time units specified: ...")` 直接终止。

所以即使你把文件按年切好，**不改时间单位 VIC 依然一个都读不了**。
转换时必须重写成 `days since <origin>`（或 hours/minutes/seconds）。

## 4. VIC 对 monthly forcing 的完整契约

driver 在启动时逐条校验，不满足就 `log_err` 终止（不会静默降级）：

| 项 | 要求 |
|---|---|
| 文件命名 | **`<prefix><YYYY>.nc`**，一年一个。`%s%4d.nc` 这个格式写死在 driver 里 |
| `time` 维长 | **恰好 12** |
| `time` 内容 | 该年 1–12 月，**按顺序，无重复、无缺失**（driver 用 `num2date` 逐条解码后核对） |
| `time` 时间戳 | **每月第一天 00:00**（已定的约定） |
| `time:units` | `days since <origin>` 等 VIC 认识的单位（见 §3） |
| `time:calendar` | 必须与 global parameter 的 `CALENDAR` 一致。气象 forcing 是 `standard`，所以这里也要 `standard` |
| `veg_class` 维长 | 必须等于参数文件的 `NVEGTYPES` = **14** |
| 变量维序 | `(time, veg_class, lat, lon)` |
| lat / lon | 与 domain 一致（driver 会校验） |
| 年份覆盖 | 模拟期跨越的**每一年**都要有文件；driver 在初始化期就会探测，缺一年立即失败 |

三个变量可以放同一个文件（配置里三次指向同一 prefix），也可以分开。同文件时 VIC 会
为每个变量各开一个只读 handle，是安全的，offset 互不污染。

global parameter 里的写法：

```
LAI_SRC     FROM_VEGHIST
FCAN_SRC    FROM_VEGHIST
ALB_SRC     FROM_VEGHIST

FORCE_TYPE  LAI       lai       MONTH  /path/to/veghist_
FORCE_TYPE  FCANOPY   fcanopy   MONTH  /path/to/veghist_
FORCE_TYPE  ALBEDO    albedo    MONTH  /path/to/veghist_
```

`MONTH` 是可选的第三个位置参数；省略即旧的 `STEP` 行为，现有配置文件不受影响。

## 5. 1979–2002 回填规则（已锁定，不要改）

依据 `vic_parameter/docs/Natural_dynamic_vegetation_Cv_Nveg与1979_2002回填契约.md` §4，
负责人决定"保持原状，不做线性外推"：

- **LAI / fcanopy / albedo：1979–2002 每年重复 2003–2022 的 12 月气候态**
- 保留季节变化
- **不做线性趋势外推**
- **不倒序复制 2003 年的逐月异常**
- **不把月气候态平均成年值**
- 不制造年际异常

即：1979–2002 的每一年，12 个月的值都相同，等于 2003–2022 同月的多年平均。

## 6. 不允许的处理

- **不做月间线性插值**（driver 也不做，月内保持同一值）
- **不用最近月份静默填补缺测**
- **不在文件缺失时回退到 parameter climatology**
- 不用变量名或 class 编号猜测缺失数据

关于 active tile 上的无效值：driver 的行为是**限流警告 + 回退当月 parameter
climatology**，并在运行结束时报告累计数量。这是给个别坏值兜底用的，
**不是让你交付带缺测的文件的理由**。交付前请自查 active tile 上无非有限值。

## 7. 体积与去处

月尺度约 **1.16 GB/年**（三个变量），1979–2019 共 41 年约 **48 GB**。
（对比：同样信息的日尺度形式是 29 GB/年、1.2 TB，这正是这个接口存在的理由。）

产物先落在 vic_parameter 工程内（`outputs/` 下新的版本化路径，**不要覆盖已有产品**），
再传到 Snellius：

```
/projects/0/prjs2087/vic/data/forcing/veghist_monthly/
```

传输按 `vic_infra/docs/runbooks/stage-data-to-snellius.md`：rsync + **逐文件 md5 清单
两端核对**，源端不要删。实测链路约 143 MB/s，md5 约 600 MB/s，48 GB 十几分钟的事，
没有理由跳过校验。

## 8. 验证

VIC 仓库 `monthly_veghist_forcing` 分支（commit `dd2a2ebe` 或更新）带了一套测试：

```
tests/monthly_veghist/
    run_all.py                  # 九个阶段一次跑完，输出 JSON
    make_synthetic_case.py      # 生成最小合成 case
    test_error_paths.py         # 12 个畸形输入用例
    test_restart_continuity.py  # 连续 vs 分段 restart
    test_spinup_cycle.py        # 时钟回跳（spin-up 循环）
    sites/{anunna,snellius}.sh  # 站点事实都在这里，脚本里没有写死路径
```

合成 case 上 monthly 与 daily-expanded 已验证**逐位一致**。

你交付的真实文件建议至少做到：

1. 逐年逐变量核对 §4 的契约（维度、月份顺序、时间单位、calendar、veg_class）
2. 抽一年做 **daily-expanded vs monthly 的真实数据等价性对照**——把该年的月值展开成
   逐日文件，两套配置各跑一次，逐日比较 `OUT_LAI` / `OUT_FCANOPY` / `OUT_ALBEDO` /
   `OUT_SWNET`。期望逐位一致；若不一致，是真的有索引问题，不要用容差掩盖。
3. 确认运行日志里"无效植被 forcing"的累计计数为 **0**

## 9. 记录

在 `vic_parameter/docs/` 下写一份文档，与既有的 `Natural_*` 系列同风格，
**明确区分"已确定""已排除""无法判定"**，并写清：

- 用的哪个源产品、哪个 commit、哪条回填规则
- 时间轴怎么重写的（origin、单位、calendar）
- 校验做了什么、结果如何
- 已知限制

## 10. 背景（不必做，但影响你的判断）

- 这批 forcing 服务于 NAT-P / NAT-PCV（动态植被）。NAT-S 走 `FROM_VEGPARAM`，
  不用这批文件。
- 动态 Cv 走的是另一条路径（land-use plugin，`PLUGIN_FORCE_TYPE CV coverage YEAR`），
  与本任务无关，但注意 **`lu_force.c` 只能更新 parameter 文件里已分配的 tile**：
  某类在初始 parameter 里没有 `vidx`、而 forcing 里 `Cv>0`，VIC 会直接终止。
  这要求 parameter 的 tile 分配用所有年份的**并集**。
- 目前 land-surface gate（E1–E3）已通过，用的是 static 植被。这批文件就绪后才能做
  daily vs monthly 的真实对照。
