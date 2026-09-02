# 配置错误：`BASEFLOW ARNO` 应为 `NIJSSEN2001` —— 影响 H1–H4 全部已跑 gate

> 日期：2026-08-26
> 来源：**自然线 smoke test agent 发现**，已在自然线 `spinup/global_cycle{1,2,3}.txt`
> 与 `prod/global_p{1,2,3,4}.txt` 修正（12:56）
> H 线影响面：**H1、H2、H3、H4 首轮、H4 重跑①、H4 重跑②全部跑在错误设置上**
> 状态：**9 份 H 配置已全部改正**；已跑结果的可用性见 §4

## 1. 错在哪

土壤 bundle 把 **Nijssen2001 的 `d1`–`d4` 存在 ARNO 的变量名 `Ds`/`Dsmax`/`Ws`/`c` 之下**。
`BASEFLOW` 这个选项决定 VIC 怎么**解释**这四个数，而不是去读不同的变量。

`vic_init.c:849-860`：

```c
if (options.BASEFLOW == NIJSSEN2001) {
    j = options.Nlayer - 1;
    soil_con[i].Dsmax = soil_con[i].Dsmax *
                        pow(1. / (soil_con[i].max_moist[j] - soil_con[i].Ws),
                            -soil_con[i].c) +
                        soil_con[i].Ds * soil_con[i].max_moist[j];
    soil_con[i].Ds    = soil_con[i].Ds * soil_con[i].Ws / soil_con[i].Dsmax;
    soil_con[i].Ws    = soil_con[i].Ws / soil_con[i].max_moist[j];
}
```

写 `ARNO` 就跳过这段转换，四个数被**直接当成 ARNO 参数用**。

### 1a. 适用范围：只在 GWM=FALSE 下成立

`runoff_GWM()`（`runoff.c:446-820`）**从不给 `cell->baseflow` 赋值，也不使用
`Ds`/`Dsmax`/`Ws`**，baseflow 整体移交 MODFLOW，`OUT_BASEFLOW` 恒为 0
（自然线 GWM smoke job 25984512 实测全域确认）。
因此 **GWM=TRUE 时这个选项是惰性的**，写 ARNO 也无害——自然线 prod 配置里
那句注释"inert under GWM TRUE"说的就是这个。

H 线全部已跑 gate 都是 `GWM FALSE`，所以全部中招。

## 2. 两条独立证据

### 2a. 参数取值本身就不可能是 ARNO

| 字段 | 实测（16 类 HI bundle） | ARNO 语义 | 判定 |
|---|---|---|---|
| `Ds` | 0.0099 – 0.5，中位 0.118 | 分数 [0,1] | 不矛盾 |
| `Dsmax` | 0 – 0.8，中位 0.2 | 最大 baseflow，mm/day | 作为 ARNO 小得离谱 |
| **`Ws`** | **10 – 99.6，中位 48.1，100% 的格点 >1** | **最大土壤含水量的分数，必须 ∈ [0,1]** | **不可能** |
| `c` | 1 – 3，中位 1.44 | 指数 | 两套通用 |

`Ws = 48` 作为 ARNO 的分数没有意义；作为 Nijssen2001 的 `d3`（**以 mm 计的含水量**）
完全正常——转换式 `Ws = Ws / max_moist[j]` 正是把 mm 归一成分数。

**16 类 HI bundle 与 14 类 natural bundle 这四个字段完全相同**（同为 `soil-v10`）。

### 2b. 实测：baseflow 塌成 0

H4 首轮（job 26017073，全球 2003，`BASEFLOW ARNO`）：

| 量 | 值 |
|---|---|
| `OUT_BASEFLOW` 年合计 | **3.296e5** mm-cell |
| `OUT_RUNOFF` 年合计 | **4.194e8** mm-cell |
| **baseflow / (baseflow + runoff)** | **0.0785%** |
| 7 月 baseflow 最大值 | 0.353 mm |

正常全球 VIC 里 baseflow 占总产流三到六成。**0.08% 等于没有基流**：
深层土壤不排水、河道全靠地表产流补给。

## 3. 已改正的配置（9 份）

| 位置 | 文件 |
|---|---|
| `simulations/h4/` | `global_h4.txt`、`global_h4ctl.txt`（**根配置**，其余由它派生） |
| `simulations/h4r/` | `global_h4e.txt`、`global_h4ectl.txt`、`global_h4d.txt` |
| `simulations/hspin/` | `global_hspin_c1.txt`、`c2`、`c3`、`trans` |

改法是在选项上方加一段注释块说明证据与后果，选项本身写
`BASEFLOW NIJSSEN2001`。生成器
（`make_h4rerun_configs.py`、`make_hspin_configs.py`）从根配置派生，
因此重新生成即自动继承。

**正在跑的 job 26052299 / 26052300 用的是改前的配置**，已留档为
`global_h4{e,ectl,d}.txt.baseflow_arno`，保住溯源。
`26052302`（h4d）尚未启动，**已取消**，避免它自动接上错误设置再烧 660 SBU。

## 4. 已跑结果哪些还能用，哪些不能

判断标准：**结论是否依赖 baseflow 的绝对量**。H 阶梯的核心判据大多是
"处理臂 vs 对照臂"的差分或纯代码路径事实，这些不受影响。

### 4a. 仍然成立（差分结论与代码路径事实）

| 结论 | 出处 | 为什么不受影响 |
|---|---|---|
| remote withdrawal 确实运行、部门挂载正确 | H1 | 两臂同设置，差分 |
| `WI_TREM` 镜像 `WI_REM` 的求和陷阱 | H1 | 变量语义 |
| 三个作物类瓦片全部承载 | H2 | 参数/结构事实 |
| **灌溉严格局限于 class 14/15；非灌溉格点与对照逐位相同** | H3 | 隔离性，差分 |
| `OUT_REQUIREMENT` 可为负的语义 | H3 §2b | 代码语义 |
| 三级链条打通（对照臂 IRR 三项全零） | H3 | 差分 |
| **全球坝整年未激活及其根因** | H4 | 纯代码路径（`op_month` 永为 −1） |
| 坝量零泄漏、库容边界 0 违例 | H4 | 结构性判据 |
| **坝的水量恒等式需含 water-use 取水项** | H4 §5 | 恒等式本身 |
| **57 个同格双坝格点的越界写**及 v2 的修复验证 | H4 §4、v2 §5b | 差分（v1 vs v2 只差参数） |
| `lu_apply` 死区不对称及其修复 | 重跑① | 纯代码路径 |
| 能量误差 A/B 线结论 | H1–H4 | 能量闭合与 baseflow 基本无关 |

### 4b. **不可再引用**（依赖绝对量）

| 数字 | 出处 | 问题 |
|---|---|---|
| 河道流量的一切绝对值与净变化 | H1、H3、H4 | 河道几乎只由地表产流补给 |
| 取水量 / 需求 / 消耗的绝对值 | H1、H3、H4 | 地表可用水被严重低估 |
| **灌溉满足率 18.2%** | H3 §4 | **很可能大幅低估**——基流没了，地表水就没了 |
| 坝入流 / 出库 / 库存轨迹 | H4 | 坝入流 = `inflow_frac` × discharge |
| `ΔQ` 的绝对量级（142.2 / 5.22 m³/s） | H4 §6 | 归属**结论**（内外相差 27 倍）大概率稳健，但数值要重取 |
| 深层土壤水的绝对水平 | 全部 | 不排水 → 底层偏湿 |

### 4c. 对 spin-up 的影响：**幸好还没提交**

spin-up 的全部意义就是让土壤水收敛到平衡态。基流关掉时底层永远排不出去，
收敛到的是一个**错误的平衡态**。四份 hspin 配置已改正，**提交前就修好了，
没有浪费**。

## 5. 后续

1. **H4 gate 必须在 `NIJSSEN2001` 下重跑**（重跑③）。正在跑的
   `26052299`/`26052300` 让它跑完——它们仍能回答一个独立问题：
   **`lu_apply` 死区修复是否真的跨过了 2003→2004 切换**（这是所有后续运行的前提），
   顺带给出一份"错误 baseflow"的对照。剩余约 30 min ≈ 145 SBU。
2. H1–H3 是否重跑由负责人定。按 §4a，**它们的 gate 结论（隔离性、闭合性、
   链条打通）不依赖 baseflow**，重跑主要是为了拿到可引用的绝对量。
3. 各验收文档已加状态横幅指向本文；**引用任何绝对量前先看 §4b**。

## 6. 一条流程教训

这个错误从 H1 一路带到 H4 重跑②，横跨 6 次全球运行、约 6,000 SBU，
**没有任何一条判据抓到它**——因为 H 阶梯的判据全是差分和守恒检查，
两臂用同一个错设置时它们照样全过。

`OUT_BASEFLOW` 一直在输出变量表里，但**从来没有人看过它的量级**。
建议加进 H 线的标准检查：**baseflow / (baseflow + runoff) 应在 0.2–0.7 之间**，
偏出即报。这类"物理量级合理性"检查是差分判据的盲区。
