# 任务：VIC-WUR Natural Gate E4a —— 全球短跑 + 输出配置成本对比

你接手的是一条已经走过 E0–E3 的验证链。下面是你需要的全部上下文、已经定死的决定、
以及几个会让你白跑一次的坑。**动手前请通读，尤其是 §6。**

## 1. 目标

两件事，一个作业序列里做完：

**A. 全球稳定性**：先全球 1 个月，通过后再全球 1 年。检查失败格点、energy error、
temperature fallback、NaN/Inf、水量平衡。这是 E1（5 格点）→ E2（7 流域，11.2%）
之后唯一没验证过的量级跳跃。

**B. 输出配置的真实成本**：同一个全球 1 年，跑两套输出配置，量出墙钟、pe-hrs、
输出体积、state 体积。

理由：E2 与 E3 在**同域、同方案、同二进制**下差了 8 倍——

| 配置 | pe-hrs/模拟年 |
|---|---|
| 日尺度、31 变量（E2） | 122.7 |
| 月尺度、13 变量（E3） | 15.0–17.9 |

相比之下选土壤热方案只省 10.7%。生产要跑 41 年，这个选择的量级压倒其他一切优化。
已排除"初始化成本被摊薄"这一解释：E3 跑 5 年的墙钟（1:34）比 E2 跑 1 年（2:34）还短。

## 2. 已经定死、不要改的

| 项 | 值 | 依据 |
|---|---|---|
| 土壤热方案 | **legacy-fast**：`QUICK_FLUX TRUE`、`QUICK_SOLVE FALSE`、`NODES 3` | E2 对比后由负责人选定 |
| 能量 | `FULL_ENERGY TRUE`、`CLOSE_ENERGY TRUE`、**`TFALLBACK FALSE`** | 设计文档；fallback 关闭才能暴露不收敛 |
| 冻土 | `FROZEN_SOIL FALSE` | `fs_active` 规则未定前不启用 |
| 雪带 | `SNOW_BAND TRUE` | 见 §6 |
| 植被 | `LAI_SRC/FCAN_SRC/ALB_SRC = FROM_VEGPARAM` | E4a 走 static 路线；monthly veghist 由另一个任务负责 |
| 插件 | 全部关闭（不写 `ROUTING`/`DAMS`/`WATERUSE`/`IRRIGATION`/`EFR`/`GWM`，默认即 false） | 设计文档要求 land-surface 与 routing 分属不同 gate |
| 日历 | `CALENDAR STANDARD` | 见 §6 |

## 3. 路径

```
二进制   /projects/0/prjs2087/vic/code/VIC-dd2a2ebe/vic/drivers/image/vic_image.exe
参数     /projects/0/prjs2087/vic/bundles/natural_v1/
             vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v1.nc
全球域   /projects/0/prjs2087/vic/data/domain/vic_global_5min_domain_nogl.nc
气象     /projects/0/prjs2087/vic/data/forcing/climate/{tair,prec,psurf,swdown,lwdown,vp,wind}/
参考配置 /projects/0/prjs2087/vic/simulations/e3/global_cycle1.txt   ← 直接照抄改域和时段
输出     /scratch-shared/sliu/  （**14 天清理**，见 §7）
```

源码：`wur-wsg/VIC` commit `dd2a2ebe`。若要改代码，先 checkout 新 SHA 再部署，
不要就地改 `/projects/0/prjs2087/vic/code/` 下的树（ADR-0003）。

## 4. 建议做法

1. **全球 1 个月**（1979-01-01 → 01-31），月尺度输出，13 变量。先确认能跑通。
2. 通过后**全球 1 年**（1979 全年），跑两次：
   - 配置 A：`AGGFREQ NMONTHS 1`，13 变量（沿用 E3 的列表）
   - 配置 B：`AGGFREQ NDAYS 1`，31 变量（沿用 E2 的列表）
   两次都存末态以量 state 体积。
3. 量并记录：墙钟、`Model Cost`（VIC 自报，在日志末尾的 TIMING PROFILE 里）、
   输出字节数、state 字节数、峰值内存。

**冷启动，不要用 E3 的 spin-up 末态。** 我核实过：那四个末态是在 7 个流域的掩膜上
跑出来的，`STATE_SOIL_MOISTURE` 在流域外有 **0 / 1,942,793** 个有限值。拿它初始化
全球运行会让 89% 的格点读到 fill。

资源建议：E2 用 48 核跑 245,758 格点 1 年花了 2:34。全球是 8.9 倍格点，但全球 forcing
的 I/O 在 E2 里已经全额付过了，所以**不要线性外推**。建议先用 1 个月的实测去估 1 年。

## 5. 验收要看什么

- 日志 `[ERROR]` 数、`[WARN]` 数（E1–E3 全程都是 0）
- `OUT_ENERGY_ERROR` / `OUT_WATER_ERROR` 的**面积加权**分布：均值、p50、p95、p99、max，
  以及超过阈值的面积占比
- NaN/Inf 格点数与坐标
- 失败格点（若有）

**已知的既有现象，不是你引入的**：森林+积雪格点有 0.1–1.5 W/m² 量级的能量残差，
随 Cv 加权 overstory 分数单调缩放，E2 上 10.9% 面积年均 >0.1 W/m²。
详见 `vic_parameter/docs/Natural_E1能量闭合结果与冠层积雪残差.md`。
**不要试图在 E4a 里解决它，也不要因为它判 E4a 失败。**

## 6. 会让你白跑一次的坑

每一条都是实际踩过的。

1. **`SNOW_BAND` 是布尔量，不是数量。** 写 `SNOW_BAND 5` 会得到
   `5 is neither TRUE nor FALSE`。写 `TRUE`，VIC 从参数文件的 `snow_band` 维度取数。
2. **`CALENDAR` 必须是 `STANDARD`。** WFDE5 forcing 写的是 `standard`，
   写 `PROLEPTIC_GREGORIAN` 会被 VIC 拒绝（它比较后报错而不是自作主张重解释）。
3. **`COMPRESS` 要写数字，且显式写 `STATE_COMPRESS`。**
   `COMPRESS` 被两个解析器分别读：`parse_output_info.c:170-186` 设输出流级别
   （`TRUE`→5），`get_global_param.c:551-557` 用 `atoi()` 把它当 `STATE_COMPRESS`
   的回退值——而 `atoi("TRUE")` = 0。所以 **`COMPRESS TRUE` 会压缩输出但让 state
   完全不压缩**。未压缩的全球 state 是几百 GB 量级。用 `COMPRESS 9` + `STATE_COMPRESS 9`。
4. **VIC 不创建 `RESULT_DIR`**，而且报的是误导性的 `Permission denied` 指向输出文件，
   不是"目录不存在"。提交前先 `mkdir -p`。
5. **`sbatch` 会把脚本拷到节点本地 spool 目录**，所以脚本里的 `BASH_SOURCE`/`dirname $0`
   找不到同目录的其他文件。用绝对路径或从 `scontrol show job $SLURM_JOB_ID` 取提交路径。
6. **登录节点轮询。** `ssh snellius` 每次可能落在 int4/int5/int6 中的任意一个，
   `/tmp` 是节点本地的。跨命令的中间文件要放 GPFS（`$HOME`、project、scratch）。
   查进程也要连几次才能扫到所有节点。
7. **`pgrep -f <脚本名>` 会匹配到你自己的 shell**，因为命令行里就含那个字符串。
   用 `ps -u $USER -o args | grep <解释器绝对路径>`。
8. **不要在登录节点上跑多 rank MPI。** `mpirun --oversubscribe -np 4` 实测比预期慢约
   两个数量级，而且占着共享节点。要多 rank 就进 Slurm。

## 7. 存储与预算

- **scratch 14 天清理。** 值得留的输出和 state 要在期限内提升到
  `/projects/0/prjs2087/vic/archive/`。E3 的四个末态已经这么做了。
- project 配额 3 TB，当前已用约 670 GB。
- 计费：**1.5 SBU/核时**，`fat_genoa` 共享节点，**最小计费 24 核**（申请 4 核也按 24 算）。
  整节点 192 核 = 288 SBU/小时。
- 预算 660,000 SBU，到 2027-01-04 过期，迄今花掉数千。**E4a 花不了多少，不必省。**
- 提交用 `--partition=fat_genoa --account=lwsei16647`。

## 8. 记录

`vic_infra` 仓库（Anunna 上 `/lustre/nobackup/WUR/ESG/liu297/vic_infra`，
Snellius 上部署在 `/projects/0/prjs2087/vic/ops`）要求：

- **每次运行在 `runs/2026-08.md` 表格里写一行，提交时写，不要事后补**
- **没有 commit SHA 的记录不算记录**
- 失败的运行也要记，别悄悄丢掉

## 9. 不要做的事

- **不要锁定 energy-error 的验收阈值**。设计文档把它列为"必须等证据后由负责人确认"
  的七项之一，现在证据仍不足。给出分布，让负责人定。
- **不要改土壤热方案**，已经选定。
- **不要提交 41 年的正式运行。** E4a 通过后还要负责人决定输出配置和 spin-up 策略。
- **不要碰生产参数、forcing 或已有输出。** 生成新东西写到新路径。
- 不要顺手改 routing / MODFLOW / plugin 逻辑。

## 10. 交付

1. 全球 1 个月与 1 年的运行日志与验收统计（含面积加权分布）
2. 两套输出配置的对比表：墙钟、pe-hrs/模拟年、输出字节、state 字节、峰值内存
3. 基于实测的全球 41 年成本估算（含 SBU 与存储）
4. `runs/2026-08.md` 的行
5. 一份简短文档，写进 `vic_parameter/docs/`，与 E1/E2/E3 那几份同风格：
   **明确区分"已确定""已排除""无法判定"**
