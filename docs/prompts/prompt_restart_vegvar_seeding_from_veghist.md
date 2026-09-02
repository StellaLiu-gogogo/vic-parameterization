# 任务：重启时 `veg_var` 的播种要跟随 `LAI_SRC`，不能一律用 `veg_lib` 气候态

> 提出：2026-08-27
> 来源：Gate H4 的 A/B state 往返对比（Anunna `42178259` vs `42178258`）过程中查出
> 背景文档：`vic_parameter/docs/HumanImpact_state往返无损性_A对B_20260827.md`
> 优先级：**高**（2026-08-27 晚上调，见 §0a）——原判「低」基于一个错误前提，已更正

## 0a. 重要更正（2026-08-27 晚）：**播种在 `FROM_VEGHIST` 下写入的是 0，不是气候态**

本文最初的前提是「播种取 `veg_lib` 气候态，与 veghist 实测值相差 mean 0.05–0.10、max 6.22」。
**这个前提是错的。** 代码取证：

| 事实 | 位置 |
|---|---|
| `veg_lib[i] = calloc(...)` —— 整个结构体清零 | `vic_alloc.c:159` |
| `LAI`/`albedo`/`fcanopy`/`displacement`/`roughness`/`Wdmax` 都是 `double x[MONTHS_PER_YEAR]` **定长数组**（随 calloc 清零） | `vic_def.h` `veg_lib_struct` |
| `veg_lib[i][j].LAI[k]` **全树唯一赋值点**，且在 `if (LAI_SRC == FROM_VEGLIB \|\| LAI_SRC == FROM_VEGPARAM)` 之内 | `vic_init.c:231` |

**⇒ 当 `LAI_SRC == FROM_VEGHIST` 时，`veg_lib[*][*].LAI[*]` 从未被写过，恒为 `0.0`。**
`albedo` / `fcanopy` / `Wdmax` 等同理（`vic_init.c:240` 等分支条件相同）。

于是 `vic_populate_model_state.c:73-92` 的播种在本线配置下等价于：

```c
veg_var.LAI = 0.0;  veg_var.fcanopy = 0.0;  veg_var.albedo = 0.0;
veg_var.displacement = 0.0;  veg_var.roughness = 0.0;  veg_var.Wdmax = 0.0;
```

**这段代码是为了防止 `LAI == 0` 而写的（见 §2 的注释原文），而在 H 线实际使用的
`FROM_VEGHIST` 配置下，它把 LAI 恰恰设成了 0——它是一个彻底的空操作。**

原文 §1 那张「气候态 vs veghist 的 LAI 差距」表**比错了对象**：它比的是
bundle 里的 `LAI` 变量，而播种读的是一个在该配置下从未被 bundle 填充过的数组。
该表已作废，本节取代之。

**优先级据此从「低」上调为「高」。**

## 0b. 但它**不是**重启不可复现的全部原因

实测（Anunna，2003-12-01 不跨年重启，逐时步输出）：

| 算例 | 植被源 | 逐位相同？ | 无雪格点 `SURF_TEMP` 变化率 |
|---|---|---|---|
| N1 | `FROM_VEGHIST`（播种写 0） | **否** | 0.10% |
| N2 | `FROM_VEGPARAM`（播种写真实气候态） | **否** | **26.20%** |

**两者都不逐位相同**，且换成 `FROM_VEGPARAM` 后差异反而从雪区扩散到全域
（雪区富集从 316× 降到 1×）——因为播种取的是**上一个月**（`prev_month`）
而模型用的是**当月**，在有季节循环的地方处处不符。

**所以：修好本任务不足以让重启逐位一致**，另有未查明的原因（详见
`vic_parameter/docs/HumanImpact_state往返无损性_A对B_20260827.md`）。
但本任务本身是一个**确凿、严重、可独立修复**的缺陷。

## 0. 先说清楚这个任务**不是**什么

**它不是 A/B state 往返不一致的唯一原因**（见 §0b；但它确实是一个真缺陷，且比本文最初描述的严重得多，见 §0a）。 我最初把两者连成因果，
已在背景文档 §3c 与总览 §5.9 中**撤回**，否证过程一并留档。否证依据两条：

1. `lu_apply` 使用 LAI 的方式**只有布尔判断** `LAI <= 0`（见 §2），
   而气候态与 veghist 在该判断上的分歧只有 **0.11%**（362,243 个「类×格点」
   组合中 384 个），实际出现差异的 Cv 变化格点是 **12.2%**，差约一百倍。
2. 全球冠层水总量只占土壤水的 **0.0035%**，本问题最坏情况的扰动天花板
   就是这个量级；而实测 A/B 的单格点土壤水最大差 **73 mm**，远超它能解释的范围。

**所以：修好本任务不会让 A/B 变成逐位一致，不要拿 A/B 当它的验收判据。**
A/B 的根因另案排查（背景文档 §3c 末尾列了三条取证路线）。

本任务要修的是一件**独立成立的不严谨**：重启时的播种与配置声明的 LAI 来源不一致。

## 1. 现象

`vic/drivers/image/src/vic_populate_model_state.c:52-92`。重启路径
（`options.INIT_STATE`）在 `vic_restore()` 之后，用**气候态植被库**
给 `veg_var` 播种：

```c
int prev_month = (int)dmy_current->month - 2;      // :68  0-based 上一个月
if (prev_month < 0) prev_month += 12;              // :69-70

...
all_vars[i].veg_var[iVeg][iBand].LAI          = veg_lib[i][veg_class].LAI[prev_month];           // :79
all_vars[i].veg_var[iVeg][iBand].fcanopy      = veg_lib[i][veg_class].fcanopy[prev_month];       // :81
all_vars[i].veg_var[iVeg][iBand].albedo       = veg_lib[i][veg_class].albedo[prev_month];        // :83
all_vars[i].veg_var[iVeg][iBand].displacement = veg_lib[i][veg_class].displacement[prev_month];  // :85
all_vars[i].veg_var[iVeg][iBand].roughness    = veg_lib[i][veg_class].roughness[prev_month];     // :87
all_vars[i].veg_var[iVeg][iBand].Wdmax        = veg_lib[i][veg_class].Wdmax[prev_month];         // :89
```

**但 H 线全部跑在 `LAI_SRC = FCAN_SRC = ALB_SRC = FROM_VEGHIST` 上**——
LAI / fcanopy / albedo 来自月度管理植被 forcing（16 类产品），
**不是 `veg_lib` 气候态**。播种因此喂进了与配置声明不符的值。

实测两者的差距（2003-12，抽样逐类比对）：

| 类 | 气候态 mean | veghist mean | max\|Δ\| | 逐位相同 |
|---|---|---|---|---|
| 草地 (9) | 0.808 | 0.784 | **6.22** | 32.5% |
| 雨养作物 (11) | 0.959 | 0.939 | 5.49 | 12.4% |
| 灌溉旱作 (13) | 0.883 | 0.855 | 5.49 | 9.6% |

`prev_month` 的算法本身是对的（1 月 → index 11 = 12 月），问题只在**取值来源**。

## 2. 为什么播种存在，以及它在保护什么

`:55-58` 的注释自陈了前提：

> `veg_var` 的 LAI、fcanopy 等字段**不存进 state 文件**，恢复时默认为 0。
> `plugin_update_step_vars()` 在第一个时步先于 `update_step_vars()` 运行
> （`vic_image_run.c:59` vs `:69`），因此 `lu_apply` 会看到 `LAI == 0`，
> 在 Cv 变化时错误地把冠层水 `Wdew` 冲进土壤，破坏水量平衡。

被保护的就是 `lu_apply.c` 的这个分支（**两处，函数各一份**）：

```c
if (veg_var[...].LAI <= 0. || veg_class == options.NVEGTYPES) {   // :197 和 :399
    cell[...].layer[0].moist += veg_var[...].Wdew;                // 无叶 → 冠层水倒进土壤
    veg_var[...].Wdew = 0.;
}
```

以及紧邻的冠层雪分支（`:190` / `:392`，条件多一个 `!overstory`）。

**冷启动为什么不受影响**：`initialize_veg.c:46,48` 把 `LAI` 和 `Wdew`
**同时**置 0，所以第 0 步倒进土壤的是 0，是空操作。
重启则从 `STATE_CANOPY_WATER` 恢复出真实的 `Wdew`——**有水可丢，才需要播种**。

**第 0 步一定会走到这里**：`plugin_forcing_utils.c:174` 的 `if (current == 0)`
无条件把 `forcerun` 置真，`lu_force.c:69` 据此调用 `lu_apply()`（`:94`）。
即**任何重启的第 0 步都会跑一次 `lu_apply`**，与日历日期无关。

## 3. 影响上界（请据此判断投入）

| 量 | 值 |
|---|---|
| 全球冠层水 `STATE_CANOPY_WATER` 合计 | 201,414 |
| 全球土壤水 `STATE_SOIL_MOISTURE` 合计 | 5.6978e9 |
| **比值** | **0.0035%** |
| 气候态/veghist 在 `LAI <= 0` 上的分歧 | **0.11%**（384 / 362,243） |

**注意：§0a 已证明，在 `FROM_VEGHIST` 下播种本来就"完全失效、退回 `LAI == 0`"
——那不是假设的最坏情况，那就是现状。** 上表给出的 0.0035% 是冠层水一项的上界；
但 LAI = 0 同时波及 `albedo`/`roughness`/`displacement`/`Wdmax` 的播种值，
其影响未单独定界。

## 4. 要求

**候选 1（倾向）**：播种跟随配置声明的来源。
`LAI_SRC == FROM_VEGHIST` 时，LAI 取 veghist forcing 中**重启月份的上一个月**
的值；`FCAN_SRC` / `ALB_SRC` 同理各自判断（三者可独立配置，**不要用一个开关
统管三个**）。未声明 `FROM_VEGHIST` 的字段维持现有的 `veg_lib` 气候态播种。

需要解决的实现问题：重启点在**年初**时，上一个月属于**上一年**的 forcing 文件，
而该文件此时尚未打开（`plugin_forcing_utils.c:174` 打开的是 `dmy[current].year`
那一年）。两个可行方向，请择一并说明理由：

- 临时打开上一年的 forcing 文件读一个月，读完即关；
- 或退而取**本年第一个月**的值（1 月重启时即 1 月本身）——
  近似，但比气候态更贴近真实，且不引入跨文件读取。

**候选 2（更彻底，倾向于长期）**：把 `veg_var` 的
`LAI` / `fcanopy` / `albedo` / `displacement` / `roughness` / `Wdmax`
**直接写进 state 文件**，重启时原样恢复，删掉整段播种。
这样 `LAI_SRC` 是什么都不用管，且**顺带消除一个 state 不完整之处**。
代价是 state 文件增加 `(NVEGTYPES, SNOW_BAND, lat, lon)` 形状的变量。
**体积估算不要按未压缩算**：该形状未压缩是 16×5×1680×4320×8 ≈ 4.6 GB，
但 state 走 `NETCDF4` 压缩，**整个 h4e state 文件含 10 个以上同形状变量
也只有 3.3 GB**（`STATE_CANOPY_WATER`、全套 `STATE_SNOW_*` 都是这个形状）。
真实增量需实测，预期远小于未压缩值。

**而且最小集合只有一个变量**：实测 `lu_apply` + `lu_support` 一共只读
`veg_var` 的三个字段——`Wdew`（已在 `STATE_CANOPY_WATER` 中）、
`LAI`、`AnnualNPP`（`CARBON FALSE` 时恒为 0）。**故只需新增 `STATE_VEG_LAI`。**

**候选 2 的最小版本很可能是最优解**：只增加 `STATE_VEG_LAI` 一个变量，
就能同时消除「播种来源不符」与「state 不完整」两件事。**请优先评估这条。**

无论哪条：

1. `lu_apply` 里**两处** `LAI <= 0` 分支（`:190/197` 与 `:392/399`）的行为必须一致。
2. 保持 ADR-0003：不就地改已部署的 SHA，走新分支 + 新构建。
3. 冷启动路径（`generate_default_state`）**不要动**——它靠 `Wdew == 0` 免疫，
   现状是正确的。

## 5. 验收

| 判据 | 要求 |
|---|---|
| **不得用 A/B 逐位一致作为判据** | 见 §0，本任务解释不了那个差异 |
| **冷启动 bitwise 回归** | 任一冷启动算例（如 `h4r/anunna_h4e.txt` 的 2003 段）输出**逐位不变**——本任务只碰重启路径 |
| **播种值正确性**（直接判据） | 在重启第 0 步 dump 若干格点的 `veg_var.LAI`，与 veghist forcing 对应月份的值比对，**应当相等**（候选 2 则与 state 中的值相等） |
| 守恒 | 重启首月 `OUT_WATER_ERROR` 不劣于修改前 |
| 无回归 | `LAI_SRC` 非 `FROM_VEGHIST` 的配置行为不变 |

**最省事的直接判据是第三条**：不需要跑完整算例，一个短重启加一次 dump 即可。

## 6. 交付

- 新 SHA + 构建（Snellius 沿 `scripts/build_vic.sh`；Anunna 沿
  `vic_infra_build_anunna.sh`，两边都记 binary sha256）
- `vic_infra/runs/2026-08.md` 增 build 行
- 修复说明写进 `vic_parameter/docs/`（中文，带日期后缀），
  **并在其中明确写清：本修复与 A/B state 往返差异无关**，
  以免后续被误引为那个问题的结论
