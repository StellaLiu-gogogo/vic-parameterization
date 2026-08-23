# Dam 参数分级重建（DAMS 插件）

> 日期：2026-08-19
> 产品：`human_impact_dam_parameter_5min_candidate_v1`
> 状态：四个 tier 组件级 QA 全部通过；生产提升与运行配置切换待定
> 配置：[`configs/human_impact/dam_parameter_tiers_v1.yaml`](../configs/human_impact/dam_parameter_tiers_v1.yaml)
> 对比表：[`docs/HumanImpact_Dam参数分级对比表.md`](HumanImpact_Dam参数分级对比表.md)

本文件记录 VIC-WUR `DAMS TRUE` 所需 dam 参数文件的重建过程：原有 workflow 的
审计结论、VIC 插件的真实接口约束、四档精细程度的定义与取舍，以及验收结果。

---

## 1. 原有 workflow 审计

原工作目录（只读输入）：
`/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/08HumanImpact/01Dam`

| 脚本 | 阶段 | 产出与作用 |
|---|---|---|
| `01CreateDamDatabase.py` | 数据库 | GDW v1.0 **reservoirs**（非 barriers）吸附到 5′ 网格。先取最近格；若 `CATCH_SKM` 超过格面积，则在 3×3 窗口内寻找累积流量最匹配的格，对称比 >1.5 时退回最近格。产出 `MODEL_LONG_DD/LAT_DD`、`MODEL_AREA_FRAC`、`MODEL_CATCH_FRAC`，共 35 284 条记录。 |
| `02FilteringDams.py` | 数据库 | 阈值筛选：`INSTREAM=='Instream'` + `QUALITY≤q` + `DOR_PC≥10` + `CAP_MCM≥cap`。 |
| `03SaveCombination.py` | 数据库 | 按 `MODEL_AREA_FRAC` 拆 local(<1)/global(≥1)，各自按 5′ 格聚合。 |
| `04Save_id.py` | 数据库 | `idMap.nc`。实际以 `--cell-id-var downstream_id` 运行，因此 `id_map` 与 routing 文件的 `downstream_id` **逐格完全相同**（2 294 489 个有效格）。 |
| `05SaveService.py` | 诊断 | 2D service count / fraction 图，VIC 不读取。 |
| `06/07/10visualization*.py` | 诊断 | 空间检查图。 |
| `08GenerateDamParams.py` | **参数** | 第一版写出器。两处错误：`service` 存的是被服务格自身 id；3D 维序为 `(lat, lon, dam_class)`。 |
| `09.py` | **参数** | 修正版：`service` 存**大坝所在格**的 id，维序 `(dam_class, lat, lon)`。现有 `saves/q4cap20/` 由它产出。 |
| `09check.py` | 验收 | 仅检查 service slice 是否为空。 |

### 版本命名含义

- `q3` / `q4`：GDW `QUALITY` 前缀 ≤3 / ≤4（1 最好）。
- `cap500` / `cap200` / `cap20`：`CAP_MCM ≥` 500 / 200 / 20 hm3。
- `dimfixed`：事后用 `ncpdq -a dam_class,lat,lon` 修正 `08` 的维序。`09.py` 已原生写对，
  该后缀已无意义。

历史产物对照：`dam_params_5min_q3_cap500*.nc` = 1203 个 dam；`saves/q4cap20/` = 7983 个 dam。

---

## 2. VIC 插件的真实约束

源码：`vic_global/01oc_natural/02vic_src/plugins/dams`

| 变量 | 维度 | 读取位置 | 约束 |
|---|---|---|---|
| `dam_class` | — | `dam_start.c` | 即 `NDAMTYPES`，**一个 dam 一个 index**。保留 10 000 个 dam 就必须有长度 10 000 的 `dam_class`。 |
| `id_map` | `(lat,lon)` int | `dam_alloc_free.c` | 经 `get_scatter_nc_field_int` 只下发到 domain **active** 格；在 active 格上必须唯一。 |
| `id` | `(dam_class)` int | `dam_alloc_free.c` | 与 `id_map` 匹配；匹配不上则该 dam 被静默丢弃。 |
| `type` | `(dam_class)` int | `dam_init.c` | 0=local，1=global；其他值触发 `log_err`。 |
| `year` | `(dam_class)` int | `dam_init.c` | 存入 **`unsigned short int`**（`dams.h`）；`dmy.year >= dam_con->year` 时激活。 |
| `capacity` | `(dam_class)` double | `dam_init.c` | hm3。 |
| `inflow_fraction` | `(dam_class)` double | `dam_init.c` | 截取的 discharge（global）或 runoff（local）份额。 |
| `Nservice` | `(dam_class)` int | `dam_alloc_free.c` | service 数组按此长度 `malloc`。 |
| `service` | `(dam_class,lat,lon)` int | `dam_init.c` | 每个被服务格存的是**大坝所在格**的 id。 |
| `service_fraction` | `(dam_class,lat,lon)` double | `dam_init.c` | 各被服务格的需水权重。 |

`lat`/`lon` 需与 domain 文件在 0.01° 内一致（`check_domain_info.c`）。

---

## 3. 重建时修复的问题

1. **`year = -1` 会静默停用大坝。** `dam_con_struct.year` 是 `unsigned short`，`-1` 变成
   65535，激活条件永不成立——大坝被载入、占用一个 `dam_class`，但从不运行。
   **旧 `q4cap20` 文件 7983 个大坝中有 2265 个（28.4%）属于此情况**，而该文件正是
   `02oc_humanimpact/00Test/03config/vic_config.txt:108` 当前指向的文件。
   现在建库年份先在 `YEAR_DAM`/`ALT_YEAR`/`PRE_YEAR` 中依次解析，仍未知则写
   `default_build_year = 0`（自模拟起始即激活），永不写负值。
2. **service 格未限制在 domain mask 内。** routing 有 2 294 489 个有效格，mask 只有
   2 188 551 个；VIC 只下发 active 格，落在其余 105 938 格上的标记会丢失，导致
   `Nservice` 对不上并触发 "servicing cells were not found"。抽查旧文件 150 个 slice
   未发现实际受影响的例子，属于隐患而非既发缺陷；新流程只统计 mask 内的格。
3. **落在 mask 外的大坝**在建表阶段即剔除，不再占用无效的 `dam_class`。
4. **`service_fraction` 可能 >1**：下游格平均流量小于坝址时（losing reach、内流区）
   会出现，现统一截到 1。
5. **环状流向**可能使写出器空转，walk 现在带 visited set。
6. **文件体积**：只写每个大坝 service 路径的 bounding box，其余 chunk 不落盘、读回即
   `_FillValue`。T3 从 668 MB 降到 6.0 MB，构建时间从数小时降到 28 秒。
7. `capacity` 与 `service_fraction` 改写 `f8`，与 VIC 的 `get_nc_field_double` /
   `get_scatter_nc_field_double` 对齐。

---

## 4. 四档精细程度

四档共用 `INSTREAM=='Instream'` 与 `DOR_PC ≥ 10`，仅在 GDW 质量与库容阈值上分级。
`DOR_PC` 是"该水库是否真的调节它所在河流"的判据，放宽它只会加入无法影响 routing 的
水库，因此各档固定不变。

| tier | QUALITY ≤ | CAP_MCM ≥ | dam_class | 占 GDW 河道内库容 | 对应历史版本 |
|---|---|---|---|---|---|
| `T1_core` | 3 | 500 | 1 203 | 78.6% | 复现 `q3cap500` |
| `T2_standard` | 3 | 100 | 3 420 | 85.1% | — |
| `T3_extended` | 4 | 20 | 7 982 | 90.5% | 复现 `q4cap20`（少 1 个落在 mask 外的坝） |
| `T4_dense` | 4 | 5 | 14 291 | 91.5% | — |

复现性验证：`T1_core` 的 `sum(Nservice) = 32 173`，与历史 `q3cap500` 文件完全一致。

### 取舍

- `T1 → T3`：每增加一个 dam 换来约 1.5% 库容与约 1.4 个服务格，性价比高。
- `T3 → T4`：多 6 309 个 dam 只换来 **+1.0% 库容**；新增的主要是小型 local 塘坝，且
  未知建库年份比例由 23% 升至 36%，会给 transient 情景引入虚假的时间演变。

### 未作为筛选项的 `MODEL_CATCH_FRAC`

该指标与水库规模正相关——大集水区在 5′ 累积流量网格的 3×3 搜索窗内本就难以匹配——
所以对它设上限会**优先砍掉最大的水库**：在 `T1_core` 上设 `match_max=5` 会使库容覆盖
从 78.6% 掉到 52.8%。因此默认关闭，`select_records(..., match_max=...)` 仅保留作敏感性
分析。真正的解法在吸附环节：加宽搜索窗，或用 `HYRIV_ID` 直接吸附到 HydroRIVERS 河段。

---

## 5. 流程与产物路径

```bash
export PYTHONPATH=src
PY=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python

$PY tools/build_dam_mean_discharge.py                            # 一次性缓存流量气候态
$PY tools/build_dam_tier_tables.py                               # 四档 per-cell dam 表
$PY tools/build_dam_parameter_candidate.py --tier T3_extended    # 参数 NetCDF
$PY tools/audit_dam_parameter_candidate.py \
      --input-nc outputs/human_impact/dam_parameter_candidate_v1/T3_extended/dam_params_5min_T3_extended.nc \
      --sample 0
$PY tools/compare_dam_parameter_tiers.py --maps
```

或整体提交：`sbatch slurm/build_dam_parameter_candidate.slurm`

| 类别 | 路径 | 是否入库 |
|---|---|---|
| 库代码 | `src/vic_parameter/dams/{selection,service,writer,inputs}.py` | 是 |
| CLI | `tools/build_dam_mean_discharge.py`、`build_dam_tier_tables.py`、`build_dam_parameter_candidate.py`、`audit_dam_parameter_candidate.py`、`compare_dam_parameter_tiers.py` | 是 |
| 配置 | `configs/human_impact/dam_parameter_tiers_v1.yaml` | 是 |
| 单元测试 | `tests/test_dams.py` | 是 |
| Slurm | `slurm/build_dam_parameter_candidate.slurm` | 是 |
| Manifest / 验收证据 | `manifests/human_impact/dams/*.json` | 是 |
| 流量气候态缓存 | `data/dams/mean_discharge_5min_1979-2010.nc` | 否（可重建） |
| 中间 dam 表 | `candidates/dams/dam_parameter_candidate_v1/<tier>/*.csv` | 否 |
| **参数 NetCDF** | `outputs/human_impact/dam_parameter_candidate_v1/<tier>/dam_params_5min_<tier>.nc` | 否 |
| 覆盖度图 | `diagnostics/human_impact/dams/<tier>_service_coverage.png` | 否 |

---

## 6. 验收结果

`tools/audit_dam_parameter_candidate.py` 对每个文件执行 16 项检查，逐项对应插件的一条
运行期假设：变量齐全、维序 `(dam_class,lat,lon)`、网格与 domain 一致、坐标在 0.01° 内、
`id_map` 在 active 格唯一、每个 `id` 可解析、`type∈{0,1}`、`year∈[0,65535]`、
`capacity>0`、`inflow_fraction∈(0,1]`、`Nservice≥1` 且等于 `service>0` 的格数、
`service` 存的是坝格 id、无越界服务格、`service_fraction∈(0,1]`。

**四档 16/16 全部通过**（`T1_core` 全量 1203 slice，其余抽样 400 slice）。
证据见 `manifests/human_impact/dams/<tier>_acceptance.json`。
单元测试 `tests/test_dams.py` 46 项通过。

---

## 7. 结论与遗留事项

- **可直接用于大规模跑：`T3_extended`。** 与现用 `q4cap20` 口径一致，但修掉了 28.4%
  大坝永不激活的问题，文件 6.0 MB、构建 28 秒。`T1_core` 同样可直接使用，适合敏感性
  对照或算力受限的快跑。
- **`T4_dense` 结构合法且全部检查通过，但暂不建议作为主产品**：增量库容仅 1%，且
  5 151 个大坝无建库年份、只能按"全程激活"处理。若要使用，需先补齐建库年份。
- **旧 `q4cap20` 应停用。** `vic_config.txt:108` 的切换是独立的显式动作，本次未改动
  任何运行配置。

### 未处理但需排期

1. `01CreateDamDatabase.py` 的 3×3 吸附对大河大坝质量不佳（见 §4）。该脚本仍在原
   目录，尚未迁入本工程。
2. VIC 源码 `dam_register.c::dam_register_demand` 用**坝址格**面积去加权**服务格**的
   需水（`local_domain.locations[iCell].area`），5′ 下会引入纬度面积比偏差。属模型代码
   问题，本次未改。
3. `dam_init.c::dam_set_service` 复杂度为 `O(NDAMTYPES × ncells_active)` 加
   `O(sum(Nservice) × ncells_active)`。当前 `sum(Nservice) ~ 1e5`、`ncells_active =
   2.19e6` 并按 MPI rank 切分，到 `T4` 为止没有问题，但不能外推到 1e5 量级的 `dam_class`。
4. 与 `WATERUSE` / `IRRIGATION` 的集成 smoke test 尚未执行。
