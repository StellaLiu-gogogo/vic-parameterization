# Human-impact Version A monthly land-use Option 2 设计

## 1. 定位

Option 2 是用户批准的 sensitivity candidate，不替代主推荐 Option 1。它用于检验将季节性休耕面积在 crop tiles 与 class 16 barren 之间转换时，VIC land-use state redistribution 是否造成不可接受的水量或能量扰动。

- 生长季：面积由 class 16 转入 classes 12/14/15。
- 休耕季：未种植的 annual cropland envelope 转入 class 16。
- 真实 natural、urban 和年度 reconciled cropland envelope 不因月度转换改变。
- class 16 在本实验中同时包含真实 barren、numerical-barren fallback 和 seasonal-fallow sensitivity area；输出必须把三者分开诊断。

## 2. 月度面积定义

对每个格点和 MIRCA snapshot/year：

```text
rf(m)       = sum of MIRCA rainfed monthly growing area
ir(m)       = sum of MIRCA irrigated monthly growing area
paddy(m)    = sum of irrigated Rice_1/2/3 monthly growing area
nonpaddy(m) = max(ir(m) - paddy(m), 0)
peak        = max_m(rf(m) + ir(m))
E           = annual reconciled crop envelope from Cv12 + Cv14 + Cv15
```

当 `peak > 0`：

```text
Cv12(m) = E * rf(m) / peak
Cv14(m) = E * nonpaddy(m) / peak
Cv15(m) = E * paddy(m) / peak
fallow(m) = E - Cv12(m) - Cv14(m) - Cv15(m)
Cv16(m) = annual Cv16 + fallow(m)
```

其他 classes 保持 annual Cv。峰值月 active crop 总面积等于 annual crop envelope；其他月份差额进入 class 16。逐格逐月 16 类闭合为 1。

当 annual crop envelope 大于 0 但 MIRCA `peak=0` 时，没有月度证据支持 seasonal transfer，保留 annual classes 12/14/15 composition，`fallow=0`。不得把 MIRCA missing/no-support 自动解释为全年休耕。

## 3. 数据语义门禁

现有 reader 从 MIRCA NetCDF 的 `harvested_area` 变量读取 12 个月记录，但项目派生文件把其解释为 monthly growing area。全球生产前必须独立确认官方 MIRCA-OS v2 元数据中该变量的语义：

- 是当月同时生长/占用面积，而不是月 harvested area；
- 多个 crop/subcrop 相加后代表同时面积；
- paddy 是 irrigated 的子集；
- 缺失月份补零是“无生长面积”，不是缺测；
- 同月总面积超过 cell area 或 annual envelope 的情况已量化并按上述 envelope 约束处理。

未通过这些检查前，只允许函数级和小区域 pilot，不启动全球 forcing 生产。

### 3.1 当前审计结果（2026-08-14）

初始审计发现本地只有 rice 子集；随后已从官方 HydroShare 恢复并校验完整 archive。当前状态为 **input inventory passed / variable semantics confirmed**：

- 本地 v2 monthly 解包目录只有 15 个 NetCDF，即 2000/2005/2010/2015/2020 五年各三个 irrigated Rice seasons；没有完整 rainfed、irrigated non-paddy 和其他 crop 文件。
- 抽查 `MIRCA-OS_Rice1_2020_ir.nc`，维度为 `month=12, latitude=2160, longitude=4320`，月份坐标为 1--12。
- 数据变量名为 `harvested_area`，其 `long_name` 也为 `harvested area`，但官方 v2 README 将这套月度文件明确称为 corrected **monthly growing grids**。配套方法论文区分 harvested area 与 growing area，并说明 harvested-area statistics 结合 crop calendar 后形成从 planting 到 harvest 的 monthly growing-area grids。因此 Option 2 可将月度值解释为生长季占地，但必须在 provenance 中同时保留源变量名和官方方法定义。
- 官方 `Monthly Growing Area Grids.rar` 已下载到 `raw/human_impact/mirca_os_v2/`；字节数 `1,537,240,142`，SHA-256 与既有记录一致。
- archive 解包为 285 个 NetCDF：2000/2005/2010/2015/2020 每年 57 个，其中 29 irrigated、28 rainfed；每年包含三个 irrigated 和三个 rainfed rice seasons。
- 完整 inventory manifest 已通过。旧版全作物 `management` diagnostics 和先前 v2 rice 子集仍不得混入新链。

下一门禁是对完整 v2 执行逐月数值聚合，验证 paddy subset、格点面积上界和 annual reconciled crop envelope 约束，再生成 bounded pilot。

机器记录：`manifests/human_impact/mirca_v2_monthly_option2_input_audit_20260814.json` 和 `manifests/human_impact/mirca_v2_monthly_inventory_20260814.json`。

### 3.2 2020 snapshot 数值 QA（2026-08-14）

完整 v2 的 2020 snapshot 已聚合并与 canonical domain、v5 annual Cv16 对齐：

- `2,188,551` active cells；12个月 `paddy > irrigated` 均为0。
- Option 2 monthly Cv 最大闭合误差 `2.3841858e-7`，closure failure与negative fallow均为0。
- annual crop envelope面积为 `1,671.057 Mha`；每月 `active crop + fallow` 保持该面积。
- active crop最小约 `869.01 Mha`，最大约 `1,382.48 Mha`；对应fallow最大约 `802.05 Mha`，最小约 `288.58 Mha`。
- 原始 MIRCA monthly total 有 `1,437--8,286` 个active格/月超过cell area，最大比值 `4.133`，超额面积约 `2.19--21.84 Mha/月`。这些是上游面积冲突诊断；Option 2 不直接写入该绝对面积，而是在 annual reconciled crop envelope 内按月缩放。
- `61,314` 个 annual crop cells 没有2020 MIRCA monthly support，按契约保持annual crop composition，不转入seasonal fallow。
- `16,113` 个格有MIRCA monthly support但annual reconciled crop为0，不允许其在Option 2中新增cropland。

机器报告：`manifests/human_impact/mirca_v2_monthly_option2_snapshot_2020_QA.json`。

## 8. 2020 bounded O1/O2 forcing pilot（2026-08-14）

已生成三组配对月频 forcing；O1 每月重复annual Cv，O2使用相同annual Cv与MIRCA monthly输入，只增加crop↔class16转换：

| Region | Bounds | Grid shape | Active cells | max `abs(O2-O1)` |
|---|---|---:|---:|---:|
| Indus | 64--82E, 22--38N | 192 × 216 | 39,557 | 0.99933 |
| North China Plain | 110--122E, 30--42N | 144 × 144 | 18,493 | 0.99950 |
| Mekong | 94--108E, 8--34N | 312 × 168 | 43,274 | 0.93940 |

三组 forcing 均满足：

- `coverage(time=12, veg_class=16, lat, lon)`；month=1--12。
- 2020 time step 为 `366/12=30.5 days`，插件据此推断 `12 steps/year`，实际更新仍由 calendar month change 触发。
- O1/O2 class、坐标、mask和时间轴相同。
- active cells上最大Cv闭合误差 `2.3841858e-7`。
- crop classes 12/14/15 的O2-O1减量与class16增量最大不平衡 `1.1920929e-7`。
- paddy大于irrigated的records为0。

`max abs(O2-O1)` 接近1说明这些窗口包含几乎完整的季节性crop-to-fallow转换，适合作为高扰动 sensitivity test，也意味着不能在VIC状态迁移测试前把O2视为温和扰动。

Manifests：

- `manifests/human_impact/monthly_landuse_option2_pilot/indus_2020.json`
- `manifests/human_impact/monthly_landuse_option2_pilot/north_china_plain_2020.json`
- `manifests/human_impact/monthly_landuse_option2_pilot/mekong_2020.json`

当前不能启动正式VIC O1/O2运行：完整16-class parameter bundle尚未通过Gate P，当前引用的legacy irrigation mapping仍为`[12,14]`而不是Version A `[14,15]`。forcing本身已可用于后续区域domain/config assembly。

## 4. 时间映射

MIRCA snapshots 与 MODIS annual land-cover year 不同。Option 2 需要对每个 calendar month 分别进行 snapshot 时间映射，再施加 annual crop envelope：

- snapshot 之间：候选为同月份线性插值；
- snapshot 之后：保持最后一个已验收 snapshot；
- 不允许跨月份插值，避免平滑 planting/harvest season；
- snapshot support 出现/消失时必须沿用已批准的 support/fallback provenance 规则。

正式映射年份和 v2 2020 snapshot 的角色需在 monthly raw-data audit 后写入 manifest。

## 5. NetCDF 与 VIC 接口

- land-use forcing 变量仍为 `coverage(time, veg_class, lat, lon)`。
- `veg_class=1..16`，`time` 为逐月记录。
- VIC 配置使用 `PLUGIN_FORCE_TYPE CV coverage MONTH <prefix>`。
- 静态 parameter bundle 按所有月份和年份的 class union 预分配。
- `Nveg` 仍是静态二维 allocation，不随月更新。
- class 16 必须在 parameter bundle 中保持最后一类。

## 6. 必做 A/B 实验

| Experiment | Cv | Monthly management/canopy | Purpose |
|---|---|---|---|
| O1 | annual crop envelope/management | monthly MIRCA activity through management/canopy, no crop-to-barren transfer | recommended baseline |
| O2 | monthly crop-to-class16 transfer | same monthly MIRCA and canopy inputs | isolate land-use state-transition effect |

两套试验必须使用相同 meteorology、soil、routing、water-use、irrigation parameters、annual crop envelope 和 monthly vegetation properties。唯一预期差异是 monthly `Cv` 转换。

## 7. Option 2 验收/否决指标

- 每月每格 `Cv` finite、nonnegative、sum=1。
- annual crop envelope 与 peak-month crop area严格相等。
- `fallow >= 0`，且 `active crop + fallow = annual crop envelope`。
- monthly union 外正值数为 0。
- global/country/basin monthly crop 与 fallow 面积账闭合。
- 每次 crop↔barren 转换记录 state redistribution 前后 soil water、ice、snow、canopy water 和能量相关诊断。
- one-cell、重点农业区和小流域比较 O2-O1 的 runoff、ET、soil moisture、snow、irrigation demand、latent/sensible heat 和 energy residual。
- 若 O2 出现系统性水量/能量不守恒、月界尖峰或依赖转换方向的漂移，则 Option 2 判为 sensitivity-only，Option 1 成为正式主产品。

核心纯函数位于 `src/vic_parameter/human_impact/monthly_landuse.py`。
