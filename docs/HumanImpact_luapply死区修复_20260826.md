# `lu_apply` 死区不对称修复 — `0ff3e996`

> 日期：2026-08-26
> 分支：`fix-luapply-deadband-asymmetry`，SHA **`0ff3e996`**
> 构建：`code/VIC-0ff3e996`，binary sha256 `78dfb834…`，`dirty_at_build = 0`
> 任务书：`vic_coupled/prompts/prompt_luapply_deadband_asymmetry.md`
> 缺陷分析：[`HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md`](HumanImpact_H4重跑阻断_luapply死区不对称_20260826.md)
> 状态：**已构建、已部署、跨年际切换验收通过**（job 26052300，2026-08-26）

## 1. 修的是什么

`MINCOVERAGECHANGE = 1e-5`（`landuse.h:31`）这个死区原本**两边都用**：
缩小的瓦片要跌破 −1e-5 才把水/雪/土壤水/能量交进池子，而池子只发给
涨幅**同样**超过 1e-5 的瓦片。当一片瓦片缩小刚过阈值、所有接收方都够不着时，
`Cv_avail = 0`、接收循环零次执行，收进来的量无处可去，守恒检查
`log_err` 中止全局。

H4 重跑双臂各 22/32 个 rank 在 2003→2004 切换第一步同时中止，就是这个。
22 份转储里 `|Cv_change| > 1e-5` 的恰好 22 个、**全是负值**——没有任何一片
扩大的瓦片够得着阈值。

## 2. 怎么修的

**死区只保留在"交出"一侧，所有 `Cv_change > 0` 的瓦片都参与接收。**

改动覆盖两个文件、共 9 处判据，缺一不可：

| 文件 | 函数 | 改动 |
|---|---|---|
| `lu_apply.c` | `distribute_paddy_balance_terms` | 瓦片入选条件、`Cv_avail`、"放"循环 |
| | `distribute_water_balance_terms` | `Cv_avail`、"放"循环 |
| | `distribute_carbon_balance_terms` | `Cv_avail`、"放"循环 |
| | `distribute_energy_balance_terms` | `Cv_avail`、"放"循环 |
| | `distribute_irrigation_balance_terms` | `Cv_avail`、leftover 的收与清零 |
| `lu_support.c` | `calculate_total_water` | 瓦片集合 |
| | `calculate_total_carbon` | 瓦片集合 |
| | `calculate_total_energy` | 瓦片集合 |
| | `calculate_total_irrigation` | 瓦片集合 |

判据统一成：

```c
Cv_change[iVeg] < -MINCOVERAGECHANGE || Cv_change[iVeg] > 0
```

**`lu_support.c` 那四处是关键，不是附带。** 四个 `calculate_total_*` 定义的是
守恒检查用的 `before_energy` / `after_energy` 的瓦片集合；只改 `distribute_*`
不改它们，检查会拿另一套集合去比，照样报错。

## 3. 为什么这样是守恒的

`Cv` 在每个格点上恒等于 1，所以 `sum(Cv_change) = 0`：**只要有瓦片在缩小，
必有瓦片在扩大**。因此改成"所有正的都算接收方"之后：

- `Cv_avail = Σ max(Cv_change, 0) > 0` 恒成立（只要有任何缩小），
  `add_frac = (Cv_change / Cv_avail) / Cv_new` 的**除零也一并堵死**；
- 收进池子的量按各接收瓦片的实际涨幅加权分完，无残留。

死区留在"交出"侧的意义也保住了：幅度小于 1e-5 的缩小仍然不触发搬运，
避免对数值噪声做无意义的状态迁移。

## 4. 新增诊断

`lu_apply()` 逐格点统计"有缩无涨"（`has_shrink && !has_grow`）的格点数，
每次切换汇总一条限流告警：

```
lu_apply: [N] cells have coverage shrinkage above MINCOVERAGECHANGE but no
growth above it; state was redistributed over all growing tiles
```

这正是原先会中止的那批格点。**建议把这个计数当成 H 线的标准监测项**：
它逐年的量级说明动态 Cv 产品里"微幅调整"有多普遍。

**首次实测（job 26052300，2003→2004 切换）**：24 个 rank 报告，
**死区格点合计 98 个**，单 rank 1–12 个。与阻断分析里"22 个 rank 各在自己第一个
这类格点上中止"完全吻合——现在它们全部正常完成重分配。

## 5. 顺带补上的两个历史欠账

新 SHA 一并带上了此前**写好但从未构建部署**的两个提交：

| SHA | 说明 |
|---|---|
| `8fb04973` | Guard lu_apply pack heat capacity against near-zero division |
| `48f4fa69` | Guard snow_melt pack heat capacity and fix cold-content transfer order |

H2、H3、H4 以及 H4 第一次重跑**全部跑在 `f2f2dbde`**，也就是说
设计稿 §1.2 那句"强烈建议加固补丁随下一个 SHA 落地后再跑 H2+"一直没被执行。
这两个提交**不修本次的中止**（它们动的是 `after_energy` 算完之后的分支），
但欠账就此结清。

## 6. 验收

任务书要求两条，当前状态：

| 判据 | 要求 | 状态 |
|---|---|---|
| **H 线跨年际切换** | `global_h4e.txt`（2003–2004）跑通，0 `[ERROR]` | **✅ 通过**：job `26052300`（h4ectl）exit=0、3 h 59 m、**24 条月记录**（2003–2004 完整两年）、`[ERROR]` 0、三个 water-use 静默告警全 0。上一轮正是死在 2003→2004 那一步 |
| **大幅度切换下数值不变** | 结果不应改变 | 用**免费回归**做：上一轮 `f2f2dbde` 的 2003 产物已改名保留为 `result_h4{e,ectl}_f2f2dbde`，与新一轮的 2003 半段相减即可 |
| 守恒 | 切换步的 EE/WE 不劣于前后月份 | 待跑完 |
| 诊断 | 死区格点数逐年记录 | 已实现（§4），待读数 |

### 6a. 关于"数值不变"的预期，说清楚

**不应该期待逐位相同。** 修复的效果正是让原先被死区挡在门外的接收瓦片
（`0 < Cv_change ≤ 1e-5`）拿到状态量，所以凡是存在这类瓦片的格点，结果**必然**变。
合理的预期是：

- 差异**局限于**有微幅扩大瓦片的格点；
- 量级与被搬运的状态量成比例，即很小；
- 原先会中止的那 22+ 个格点，现在有了正常的去处。

若差异出现在**没有任何微幅瓦片**的格点上，那才是问题。

## 7. 上游

该分支已推到 `wur-wsg/VIC` 的 `fix-luapply-deadband-asymmetry`。
按 ADR-0003，部署走新 SHA，不改已部署的树。
