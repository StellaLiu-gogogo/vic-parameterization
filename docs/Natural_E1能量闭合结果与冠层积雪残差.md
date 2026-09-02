# Natural Gate E1：能量闭合结果与森林-积雪残差

> 日期：2026-08-14
> 站点：Snellius，job 25601524（首轮）/ 25605176（加冠层诊断重跑）
> 源码：`wur-wsg/VIC` `dd2a2ebe`（`monthly_veghist_forcing`，从 `c0350feb` 分出）
> 参数：`vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v1.nc`
> 设计依据：`Natural_VIC严格能量平衡源码审计与smoke设计.md` Gate E1
> 状态：**E1 已执行并通过启动/水量/不收敛门禁；森林+积雪能量残差未解释。**
> 本结果只覆盖 Root-B、5个站点和31天，不代表 E2 代表流域全年、Root-A/B
> 对照或 E3 spin-up 已完成。

## 1. 结论

E1 的首要考点通过了：`FULL_ENERGY TRUE` + `CLOSE_ENERGY TRUE` + **`TFALLBACK FALSE`**
下，两种土壤热方案在 5 个气候区、31 天里**没有任何温度求根不收敛**，日志零 ERROR。

但有一个未解释的现象：**5 个站点里只有 1 个的能量闭合误差不在机器精度量级，
而它恰好是唯一同时具备林冠层和积雪的站点。**

这个现象我没能定位到机制，记录在此供后续接手。

## 2. 配置

- 时段：1979-01-01 至 01-31，冷启动
- `MODEL_STEPS_PER_DAY 1`、`SNOW_STEPS_PER_DAY 1`
- `FROZEN_SOIL FALSE`（按设计文档，`fs_active` 规则未定前不启用）
- 无 routing、无 MODFLOW、无 dams/wateruse/irrigation/EFR —— 纯 standalone 陆面
- 两组对比：
  - `legacy-fast`：`QUICK_FLUX TRUE`（Liang 1999 近似，强制 3 个热节点）
  - `strict-explicit`：`QUICK_FLUX FALSE`、`QUICK_SOLVE FALSE`、10 个热节点

## 3. 站点

全部从 bundle 本身核实过 active、植被组成和年均温，不是照地图猜的。

| 站点 | lat / lon | 高程 | 年均温 | 主导植被 | Cv 加权 overstory |
|---|---|---|---|---|---|
| tropical_humid | −4.042 / −61.458 | 43 m | 26.7 °C | 常绿阔叶 1.00 | 1.00 |
| arid | 22.958 / 10.042 | 735 m | 24.9 °C | barren 1.00 | 0.00 |
| boreal_cold | 64.958 / 100.042 | 471 m | −10.8 °C | savanna 0.95 | 0.00 |
| alpine | 32.958 / 88.042 | 5190 m | −4.2 °C | 草地 0.97 | 0.00 |
| seasonal_snow | 54.958 / −104.958 | 373 m | −0.5 °C | 常绿针叶 0.57 + 木本稀树 0.40 | **0.59** |

最初选的 Amazon 点落在马瑙斯（urban Cv=0.92），已换成纯常绿阔叶格点。

## 4. 结果

| 站点 | 配置 | \|EE\| 均值 | \|EE\| p95 | \|EE\| max | \|WE\| max |
|---|---|---|---|---|---|
| tropical_humid | legacy-fast | 9.0e−07 | 5.0e−06 | 5.2e−06 | 1.4e−13 |
| | strict-explicit | 1.0e−06 | 4.5e−06 | 5.1e−06 | 1.5e−13 |
| arid | legacy-fast | 2.4e−07 | 9.0e−07 | 1.2e−06 | 1.1e−13 |
| | strict-explicit | 2.0e−07 | 7.6e−07 | 1.2e−06 | 9.0e−14 |
| boreal_cold | legacy-fast | 1.4e−05 | 3.6e−05 | 3.8e−05 | 6.7e−14 |
| | strict-explicit | 1.9e−05 | 4.8e−05 | 5.0e−05 | 4.8e−14 |
| alpine | legacy-fast | 1.5e−07 | 7.4e−07 | 8.2e−07 | 1.1e−13 |
| | strict-explicit | 1.2e−07 | 6.4e−07 | 7.9e−07 | 9.3e−14 |
| **seasonal_snow** | legacy-fast | **2.142** | **5.882** | **10.33** | 9.7e−14 |
| | strict-explicit | **2.142** | **5.882** | **10.33** | 1.0e−13 |

单位：能量 W/m²，水量 mm。

水量闭合在所有站点都是 1e−13 mm，机器精度。

## 5. 那个残差：已确定的部分

1. **只在森林 + 积雪的组合出现。**`boreal_cold` 积雪相当（SWE max 20.6 mm）
   但 overstory = 0，误差小五个数量级；`tropical_humid` overstory = 1 但无雪，
   误差同样在 1e−6。只有两者兼具的 `seasonal_snow` 出现 10 W/m² 量级。
2. **与土壤热方案无关。**两种方案给出 `2.142 / 5.882 / 10.33`，四位有效数字完全相同。
   3 节点近似和 10 节点显式差分不可能对同一个土壤过程给出一样的残差，
   所以残差不在土壤柱里。
3. **能量误差的项里没有冠层储能项。**`put_data.c:560-573`：

   ```
   净辐射(SWNET+LWNET) − 潜热(LATENT+LATENT_SUB) − 显热(SENSIBLE+ADV_SENS)
     − (GRND_FLUX + DELTAH + FUSION)
     − (ADVECTION − DELTACC + SNOW_FLUX + RFRZ_ENERGY)
   ```

   没有任何一项对应冠层的热储或冷储。
4. **Treeline 调整已排除。**`COMPUTE_TREELINE` 默认 false、`AboveTreelineVeg = -1`，
   `TreeAdjustFactor` 恒为 1，且日志中没有相应警告。
5. **最大误差出现在第 1 天（−10.33 W/m²）**，之后降到 0.02–7.6，均值约 2。
   第 1 天大概率是冷启动瞬态。

## 6. 那个残差：**已排除**的解释

加了 `OUT_SNOW_CANOPY`、`OUT_SUB_CANOP`、`OUT_DELINTERCEPT`、`OUT_FUSION` 重跑后：

- \|EE\| 与冠层雪量的相关系数只有 **0.193**；
- 冠层雪量为 0 的两天（第 6、17 天），\|EE\| 仍有 **1.208** 和 **1.790**。

所以**"冠层截雪的储能未计入"这个简单解释不成立**。残差与森林+积雪的组合有关，
但逐日变化不由冠层雪水当量驱动。

（本文档最初的假设就是冠层截雪，被自己的诊断否掉了。写在这里是为了让后续接手的人
不必重复这一步。）

## 7. 无法判定的部分

**这是诊断量少算了一项，还是物理真的没守恒？**两种解释都与上述观测一致：

- 若是诊断缺口：模型内部可能守恒，只是 `put_data.c` 的项列表不完整，
  那么 10 W/m² 不影响模拟结果，只影响这个诊断量的可用性；
- 若是物理缺口：森林-积雪格点的能量确实没闭合，会影响雪季模拟。

n = 5 太小，且只有 1 个站点落在该组合上，不足以区分。

## 8. 建议的下一步

1. **加森林+积雪站点，覆盖不同 overstory 比例**（例如 0.2 / 0.5 / 0.8 / 1.0），
   看残差是否随 overstory 分数单调缩放。能缩放 → 结构性；不能 → 个别站点异常。
2. 若确认结构性，再判断是补 `put_data.c` 的诊断项，还是查
   `snow_intercept.c` / `func_canopy_energy_bal.c` 的能量收支。
3. **在此之前不要锁定 energy-error 的验收阈值**——设计文档把它列为
   "必须等 E1/E2 证据后由负责人确认"的七项之一，而现在的证据不足以支撑一个阈值。

## 9. 顺带确认的事实（与残差无关但会影响后续）

- **`COMPRESS` 被两个解析器分别读取。**`parse_output_info.c:170-186` 设输出流压缩级别
  （`TRUE` → 5）；`get_global_param.c:551-557` 用 `atoi()` 把它当作 `STATE_COMPRESS`
  的回退值。因此 **`COMPRESS TRUE` 会压缩输出但让 state file 完全不压缩**
  （`atoi("TRUE")` = 0）。应写数字，并显式写 `STATE_COMPRESS`。
- 未压缩的全球 state file 是几百 GB 量级：单个
  `(veg=14, band=5, layer=3)` 双精度变量就是 12.2 GB，共 64 个 state 变量。
- 两种方案的耗时在 E1 无法区分（11:08 vs 11:06）：5 个格点的运行时间被
  **全球**数组分配和**全球** forcing 读取吃掉，物理计算占比可忽略。
  方案取舍必须等 E2。
