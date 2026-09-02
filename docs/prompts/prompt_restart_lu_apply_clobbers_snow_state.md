# 任务：重启时 `lu_apply` 覆写已恢复的 `snow.MELTING`，导致 state 往返不可复现

> 提出：2026-08-27
> 来源：A/B state 往返对比 + S1/S2/N1/N2/N3 五组最小重启算例（Anunna）
> 背景文档：`vic_parameter/docs/HumanImpact_state往返无损性_A对B_20260827.md`
> 优先级：**高**——41 年生产必须分段，每个分段接口都在注入这个误差；
> **自然线（human impact 全关）同样受影响**

## 0. 结论先行

**任何重启的第 0 步都会调用 `lu_apply()`，而它无条件用一个日期窗口近似
覆写 `snow.MELTING`——那个值本来已经从 state 正确恢复了。**

`MELTING` 决定雪反照率走"积累季"还是"消融季"衰减曲线，于是反照率错 →
净短波错 → 地表温度、SWE、蒸散、土壤温度逐日放大。

实测：关掉 `LANDUSE_FORCE` 后，受影响的雪区格点从 **31.63% 降到 0.18%**
（降 176 倍），`OUT_SURF_TEMP` 最大差从 **73.16 K 降到 5.45 K**。

## 1. 链条（每一环都可复核）

```
plugin_forcing_utils.c:174    if (current == 0) { ... forcerun[f] = true; }
                              ← 无条件，与日历无关；else 分支才按跨年判断
  → lu_force.c:69,94          if (forcerun[FORCING_CV]) { 读 Cv; lu_apply(); }
    → lu_apply.c:1060-1063    for (iBand ...) if (AreaFract[iBand] > 0)
                                  calculate_derived_water_states(iCell, iBand);
                              ← 在任何 Cv_change 判断之前，无条件执行
      → lu_support.c:265-279  snow[iVeg][iBand].snow    = false;
                              snow[iVeg][iBand].MELTING = false;
                              if (swq > 0 || (snow_canopy > 0 && overstory))
                                  snow.snow = true;
                              if (swq > 0 && coldcontent >= 0 && <日期窗口>)
                                  snow.MELTING = true;
        → snow_utility.c:271  snow_albedo(): if (cold_content < 0 && !MELTING)
                                  积累季曲线  else  消融季曲线
```

`lu_support.c:277` 的注释自陈：
> `// Different from VIC melting flag calculation to remove date dependency`

**这个近似在正常年际切换时是可接受的**（那时状态本就要被重分配打乱），
**但在重启第 0 步它覆盖的是一个刚刚被正确恢复的值。**

**关键点：`snow.MELTING` 在 state 里**（`vic_restore.c` 恢复的 11 个 snow 字段之一，
变量名 `STATE_SNOW_MELT_STATE`）。连续运行在同一时步不调用 `lu_apply`（没跨年），
所以它保留着真实的 `MELTING`；重启臂则被这个近似覆盖。**两条路就此分叉。**

**注意 `Cv_change` 与此无关**：年中重启时 `STATE_LU_CV` 与当年 coverage 的
最大差实测 **1.5e-7**，远低于 `MINCOVERAGECHANGE = 1e-5`，重分配循环一次都不执行。
但 `calculate_derived_water_states` 在那些循环**之前**、且不受其门控。

## 2. 实测证据（五组最小算例，全球 5′，2003-12-01 不跨年重启，逐时步输出）

| 算例 | HI 插件 | 植被源 | 动态 Cv | 逐位相同 | 雪区受影响 | `SURF_TEMP` max |
|---|---|---|---|---|---|---|
| S1 | 开 | VEGHIST | 开 | 否 | 31.63% | 73.16 K |
| N1 | **关** | VEGHIST | 开 | 否 | 31.62% | 73.16 K |
| N2 | 关 | **VEGPARAM** | 开 | 否 | 31.94% | 16.17 K |
| **N3** | 关 | VEGHIST | **关** | 否 | **0.18%** | **5.45 K** |

- S1 vs N1：human impact 三插件**无关**（扰动的 99.6% 相同）
- N1 vs N3：**`LANDUSE_FORCE` 消掉 99.4% 的受影响格点** ← 本任务
- 基线一致性对照（同配置两次独立作业的重叠 35 条 × 19 变量）**逐位相同**，
  故模型本身可复现，差异确由重启引入

## 3. 要求

**候选 1（倾向）**：`calculate_derived_water_states()` 里对
`snow.MELTING` / `snow.snow` 的覆写，应当**只在真正发生了 Cv 重分配时**执行。
最直接的做法是把这两行从"无条件初始化"移到 `Cv_change` 越过死区的分支内，
或给该函数加一个 `bool redistributed` 参数。

**候选 2**：在重启第 0 步**不调用 `lu_apply`**。
`plugin_forcing_utils.c:174` 之所以在 `current == 0` 无条件置 `forcerun`，
是为了打开 forcing 文件；**打开文件与"必须跑一次 lu_apply"是两件事**，
应当拆开——冷启动确实需要跑一次（从 bundle 静态 Cv 切到当年动态 Cv），
但 `INIT_STATE` 重启不需要，因为 `STATE_LU_CV` 已经是重分配之后的值。

**候选 2 更干净，但要注意**：冷启动第 0 步仍必须调用（见上），
所以条件是 `options.INIT_STATE`，不是 `current == 0`。

无论哪条，请一并处理 §4 的两个附带缺陷。

## 4. 同时发现的另外两个缺陷（独立成立，建议一并修）

### 4a. `snow.tmp_int_storage` 是跨步携带量，但不在 state 里

`snow_intercept.c` 入口**不重置**它：

```c
*TempIntStorage += ExcessSnowMelt;          // :489  累加到上一步的值
MassRelease(IntSnow, TempIntStorage, ...);  // :492  消费它
...
*TempIntStorage = 0.0;                      // :506  仅在能量平衡为负的 else 分支
```

`vic_restore.c` 不恢复它，`initialize_snow.c:64` 把它置 0。
**这是 N3 残留的 0.18% 的主嫌**（冠层截雪路径，`OUT_SNOW_CANOPY` 在 N3 中仍有差异）。

耐人寻味的是，`lu_support.c:257-263` 的注释块**明确把 `tmp_int_storage` 列在
"ignored"**里——说明它此前就被注意到，只是没有跟进。

**修法**：加进 state 文件（新增一个 `STATE_SNOW_TMP_INT_STORAGE`）。

### 4b. `FROM_VEGHIST` 下重启播种写入的是 0

见 `prompt_restart_vegvar_seeding_from_veghist.md`（已上调为高优先级）。
一句话：`veg_lib[i][j].LAI[k]` 全树唯一赋值点 `vic_init.c:231` 只在
`FROM_VEGLIB`/`FROM_VEGPARAM` 分支内，而 `veg_lib[i]` 由 `calloc` 分配
（`vic_alloc.c:159`）——**`FROM_VEGHIST` 下恒为 0**。于是
`vic_populate_model_state.c:73-92` 那段"防止 LAI==0"的播种，
在 H 线实际配置下把 LAI 设成的正是 0。

**这三个缺陷相互独立**，但都只在 `INIT_STATE` 路径上显现。

## 5. 验收

| 判据 | 要求 |
|---|---|
| **主判据：重启逐位可复现** | 用 `vic_runs/abdiag/anunna_n1b.txt` / `anunna_n1a.txt` 原样重跑，`compare_natdiag.py n1` 报 **`BITWISE_IDENTICAL: True`** |
| 跨年重启 | 同法跑 `s2b`/`s2a`，亦应逐位相同 |
| **冷启动 bitwise 回归** | 任一冷启动算例输出**逐位不变**——本修复只应触及 `INIT_STATE` 路径 |
| 年际切换不回归 | `h4r/anunna_h4e.txt`（2003–2004 跨年）仍 0 `[ERROR]`，`OUT_ENERGY_ERROR`/`OUT_WATER_ERROR` 不劣于修改前 |
| 守恒 | 重启首月 `OUT_WATER_ERROR` / `OUT_ENERGY_ERROR` 不劣于修改前 |

**算例、基线输出、对比脚本都已就绪**，在
`/lustre/nobackup/WUR/ESG/liu297/vic_runs/abdiag/`（配置 + 四组基线/重启输出）
与 `vic_runs/compare_natdiag.py`（`python compare_natdiag.py n1|n2|n3`）。
**修完直接重跑重启臂即可验收，不必重跑基线。**

## 6. 交付

- 新 SHA + 构建（Snellius `scripts/build_vic.sh`；Anunna `vic_infra_build_anunna.sh`，两边记 sha256）
- `vic_infra/runs/2026-08.md` 增 build 行
- 修复说明写进 `vic_parameter/docs/`（中文，带日期后缀）
- **保持 ADR-0003**：不就地改已部署 SHA，走新分支 + 新构建
