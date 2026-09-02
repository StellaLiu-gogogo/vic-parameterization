# 修复说明：重启第 0 步 `lu_apply` 覆写已恢复的 snow 状态（+ 两个附带缺陷 + 两个追加根因）

> 日期：2026-08-28（08-29 追加 §5 两个根因并达成主判据）
> 分支 / SHA：`fix-restart-luapply-snow-state` / 最终 `e083c9f3`
> （链：`bbc60550` 主修复+4a/4b → `00901b95` 雪深入 state → `e083c9f3` 能量迭代初值入 state；基于 `0ff3e996`）
> 任务书：`prompts/prompt_restart_lu_apply_clobbers_snow_state.md`（主）、
> `prompts/prompt_restart_vegvar_seeding_from_veghist.md`（§3 缺陷，取其"最小候选 2"）
> 背景：`HumanImpact_state往返无损性_A对B_20260827.md`；S1/N1/N2/N3 五组最小重启算例
> 构建：Anunna `vic_code/VIC-e083c9f3`，binary sha256 `35df3f71…`（fingerprint 同目录；
> 中间构建 `VIC-bbc60550`/`VIC-00901b95` 及探针 `VIC-963d5d26` 亦有 fingerprint）；
> **Snellius 侧 `scripts/build_vic.sh e083c9f3` 待做**

## 1. 修了什么

### 1.1 主缺陷：重启第 0 步无条件跑 `lu_apply`，覆写刚恢复的 `snow.MELTING`

链条（任务书 §1 已核实）：`plugin_forcing_utils.c` 在 `current == 0` 无条件置
`forcerun` → `lu_force.c` 调 `lu_apply()` → 任何 Cv 判断之前
`calculate_derived_water_states()` 把 `snow.MELTING` / `snow.snow` 用一个
日期窗口近似**重算覆写**——而 `MELTING` 在 state 里
（`STATE_SNOW_MELT_STATE`），刚刚被 `vic_restore` 正确恢复。`MELTING`
决定雪反照率走积累季还是消融季衰减曲线，覆写后重启臂与连续臂就此分叉
（实测 31.63% 雪区格点受影响，`OUT_SURF_TEMP` 最大差 73.16 K）。

**修法（任务书候选 2，带一处必要修正）**：`lu_force.c` 中，当
`current == 0 && options.INIT_STATE` 且**起点不是年首步**
（`month==1 && day==1 && dayseconds==0` 之外）时，读完 Cv forcing 但
**跳过 `lu_apply()`**。理由：

- 连续运行只在跨年第一步（`dmy[current].year != dmy[current-1].year`）
  调 `lu_apply`；年中重启的对应时步在连续臂里**根本不调它**，重启臂也不该调。
  `STATE_LU_CV` 恢复的就是当年重分配后的 Cv，无需重算。
- **任务书候选 2 原文的条件（只看 `options.INIT_STATE`）会破坏跨年重启**：
  重启点恰在 1 月 1 日 00:00 时（s2 算例），连续臂在该步执行 2003→2004 的
  Cv 切换，重启臂必须做同一件事才能逐位一致。所以年首步的重启**照常 apply**
  ——此时它交换到的旧状态（含上一步的真实 LAI、MELTING）与连续臂完全相同。
- 冷启动（`INIT_STATE` 为假）不受影响：第 0 步照常从 bundle 静态 Cv 切到
  当年动态 Cv，冷启动 bitwise 回归判据由此保证。

### 1.2 附带缺陷 4a：`snow.tmp_int_storage` 跨步携带但不在 state

`snow_intercept.c` 入口不重置它（`*TempIntStorage += ExcessSnowMelt` 后被
`MassRelease` 消费，只有能量平衡为负的分支才清零），是真实的跨步携带量；
但 `vic_restore` 不恢复、`initialize_snow` 置 0——N3（关 `LANDUSE_FORCE`）
残留 0.18% 差异的主嫌，走冠层截雪路径（`OUT_SNOW_CANOPY`）。

**修法**：新增 state 变量 `STATE_SNOW_TMP_INT_STORAGE`
（形状 `(veg, band, lat, lon)`，double，单位 m），存取
`snow[veg][band].tmp_int_storage`。

### 1.3 附带缺陷 4b：`FROM_VEGHIST` 下重启播种把 LAI 写成 0

`veg_lib[i][j].LAI[k]` 全树唯一赋值点在
`if (LAI_SRC == FROM_VEGLIB || FROM_VEGPARAM)` 之内，而 `veg_lib` 由
`calloc` 清零——**`FROM_VEGHIST`（H 线实际配置）下恒为 0**。于是
`vic_populate_model_state` 那段"防 LAI==0"的气候态播种在 H 线上写入的恰是
0，`lu_apply` 的 `LAI <= 0` 分支会把恢复出的冠层水 `Wdew` 错误地冲进土壤。

**修法（该任务书"最小候选 2"，其自评的最优解）**：新增 `STATE_VEG_LAI`
（同形状），store 时写 `veg_var[veg][band].LAI`，restore 时原样恢复；
恢复成功则播种块**跳过 LAI**（fcanopy/albedo 等其余字段维持原播种，首步会被
`update_step_vars` 覆盖）。`LAI_SRC` 是什么都不用管。与 1.1 的配合：年中重启
`lu_apply` 已不跑，LAI 无消费者；跨年重启 `lu_apply` 照常跑，此时它看到的
LAI 正是连续臂上一步（12 月）的真实值——两臂一致。

## 2. 向后兼容（老 state 文件）

两个新变量在 restore 侧都是**可选**的（`nc_inq_varid` 探测 + MPI 广播）：

| state 里缺 | 行为 |
|---|---|
| `STATE_SNOW_TMP_INT_STORAGE` | `log_warn` 一次，携带量从 0 起（= 修复前行为） |
| `STATE_VEG_LAI` | `log_warn` 一次，LAI 回退到气候态播种（= 修复前行为） |

41 年生产的分段接口因此**不会**因换二进制而中断；但见 §4 的验收注意。

## 3. 改动清单（全部在允许范围：image 驱动 + 插件 + shared）

| 文件 | 改动 |
|---|---|
| `vic/plugins/landuse/src/lu_force.c` | 年中 `INIT_STATE` 重启第 0 步跳过 `lu_apply()`（年首步除外） |
| `vic/drivers/shared_all/include/vic_driver_shared_all.h` | 枚举新增 `STATE_VEG_LAI`、`STATE_SNOW_TMP_INT_STORAGE` |
| `vic/drivers/shared_image/src/state_metadata.c` | 两个新变量的元数据 |
| `vic/drivers/shared_image/src/vic_store.c` | 两个新变量的写出 + `set_nc_state_var_info` 4d 声明 |
| `vic/drivers/shared_image/src/vic_restore.c` | 可选恢复（`state_var_in_file()` 探测）；全局旗标 `state_veg_lai_restored` |
| `vic/drivers/image/src/vic_populate_model_state.c` | LAI 已恢复时跳过其播种；注释改写为现状 |
| `vic/plugins/landuse/src/lu_support.c` | 仅注释：`tmp_int_storage` 已入 state、仍不参与重分配 |

`snow_intercept.c` 的累加/清零语义未动（4a 的修法是入 state，不是改语义）；
`generate_default_state`（冷启动路径）未动。

## 4. 验收实测（2026-08-28，Anunna，作业 42184215/42184216 与 42185254–42185257）

两轮：第一轮新二进制 + **老**基线 state（验证回退路径）；第二轮先用新二进制
重产基线（n1b/s2b），再从新 state 重跑重启臂（n1a/s2a）。四臂全部 0 `[ERROR]`。
旧产物均改名保留（`*_0ff3e996` / `*_bbc60550_oldstate`）。

| 判据 | 实测 |
|---|---|
| **冷启动 bitwise 回归** | **通过**：新二进制重产的 n1b、s2b 输出与老二进制版**逐位相同**（逐时步逐变量核对）；`compare_abdiag` 的 BASELINE 一致性（老 s1b vs 新 s2b 重叠 35 条）亦 True |
| n1 年中重启（主判据） | 雪区受影响格点 **31.63% → 0.18%**，`OUT_SURF_TEMP` max **73.16 K → 5.45 K**（与任务书 N3 对照完全一致）。**但 `BITWISE_IDENTICAL: True` 未达成**——残留 0.18% 另有来源，见下 |
| s2 跨年重启 | `OUT_SURF_TEMP` max **73.16 K → 0.79 K**，各变量差异降 1–2 个量级；未全逐位 |
| 修复各就其位 | 两轮的 n1a **逐位相同**（年中重启跳过 `lu_apply` 后，恢复的 LAI/tmp_int_storage 无消费者——符合设计）；两轮的 s2a **显著不同**（跨年重启第 0 步 `lu_apply` 读到恢复的真实 LAI 而非 0——s2 的改善主要来自 §1.3） |

**重要更正——残留 0.18% 不是缺陷 4a**：新基线 state 里
`STATE_SNOW_TMP_INT_STORAGE` 全球仅 **17 个条目非零**（max ≈ 1e-3 m），恢复它
（连同 LAI）对 n1a 输出**逐位无影响**。任务书 §4a 把它列为 N3 残留 0.18% 的
"主嫌"，实测证伪。残留差异第 1 天即现、雪区富集 7–12×、集中在
`OUT_SNOW_CANOPY`/`OUT_WDEW` 冠层截雪路径——重启臂与连续臂之间还有别的
携带量或派生量不一致（候选：`snow.albedo`/`snow.canopy_albedo` 等**不在
state、依赖雪龄**的字段，`lu_support.c` 的 ignored 注释块正是这一类；即
veghist 任务书 §0b 说的"另有未查明的原因"），需另案排查。

## 5. 追加（2026-08-29）：残留 0.18% 的两步根因排查与最终达成

§4 的残留用"单步探针"钉死：让连续臂（n1c，冷启动 11-01 起）与重启臂
（n1d，从 12-01 state 起）在 2003-12-02 00:00 各写一份 state 逐位比对，
并用插桩二进制（throwaway 分支 `debug-restart-probe`，`963d5d26`）把两个
样例格点在 12-01 步入口的**全部字段**以 %.17g dump 出来对照。结论：

1. **`00901b95`（雪深入 state）**：探针证明 `depth = ρ·swq/density` 的反推
   在本配置下本来就是精确重放（295.8 万瓦片仅 1 个不满足恒等式），该修复
   对结果无影响——保留（防御性正确），但不是根因。
2. **真根因（`e083c9f3`）**：`surface_fluxes.c` 的能量平衡迭代初值——
   有雪包时用 `energy->snow_flux`（早已入 state，且注释自称
   "temporary solution!!"），**无雪包时用
   `-(grnd_flux + deltaH + fusion)`，三个携带量都不在 state**，重启臂从 0
   起步。`CLOSE_ENERGY` 迭代只收敛到容差，不同初值 → 容差级不同的解 →
   雪缘敏感格点数天放大到几开尔文。修复：新增
   `STATE_ENERGY_GRND_FLUX` / `STATE_ENERGY_DELTAH` / `STATE_ENERGY_FUSION`
   （同样可选恢复，老 state 告警回退）。

**最终验收（2026-08-29，作业 42193320/42193322–26，全部 0 `[ERROR]`）**：

| 判据 | 结果 |
|---|---|
| 单步 state 往返（n1c vs n1d 的 12-02 state 全变量） | **逐位一致** |
| **主判据 n1 年中重启** | **`BITWISE_IDENTICAL: True`——16 个变量全部无差异** |
| s2 跨年重启 | 全部物理量逐位一致；唯一残差 `OUT_WATER_ERROR` 第 1 天 max 9.3e-10（首步水量核算参考值的 float32 舍入，纯诊断量，非模型状态） |
| 冷启动 bitwise 回归 | 通过（`e083c9f3` 重产的 n1b/s2b 与 `0ff3e996` 版逐位一致） |

**生产含义**：41 年分段的接缝在核心 VIC + landuse 路径上现已**无损**；
分段 state 必须由 `e083c9f3` 及以后的二进制产出才携带全部新变量
（老 state 仍可读，回退行为=修复前）。

## 6. 与 A/B 往返差异的关系

按 `prompt_restart_vegvar_seeding_from_veghist.md` §0 的要求明确写出：
**§1.3（LAI 播种）与 A/B state 往返的 73 mm 级土壤水差异无关**，其影响上界
（全球冠层水/土壤水 ≈ 0.0035%）远不足以解释之，不要把本修复引为那个问题的
结论。A/B 差异的主因是 §1.1（`MELTING` 覆写，N1→N3 消掉 99.4% 受影响格点），
残留部分的主嫌是 §1.2；两者本修复都已处理，最终定论以重跑后的
`compare_natdiag.py` 为准。
