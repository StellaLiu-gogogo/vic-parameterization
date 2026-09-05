# 交接：H 线 41 年生产（human impact）——接手 agent 从这里开始

写于 2026-09-05 22:40 CEST。写给下一个接手生产的 agent，假定你没有本会话的任何上下文。
读完本文再动手；本文所有路径都核对过存在。

---

## 0. 三十秒版

- **任务**：VIC-WUR 全球 5 弧分、human-impact 全插件、1979–2019 共 41 年生产。
  两臂并行：`GWM=FALSE` 与 `GWM=TRUE`，每臂四段接力。
- **现状**：第 1 段（1979–1990）两臂已完成、干净；第 2 段（1991–2002）两臂在跑，约 90%；
  第 3、4 段排队中，`afterok` 自动接力。**预计 2026-09-06 傍晚全部跑完。**
- **你要做的**：盯到跑完 → 逐段验收 → 出全程验收文档 → 记运行日志 → 提交推送。
  没有需要你改配置的事，除非某段失败。
- **第一件要查的**：`GWM=TRUE` 臂带着已知的 **20% 开口水量平衡**在跑（负责人知情未撤），
  验收结论必须把这一条放在最前面。

---

## 1. 现在在跑什么

### 1a. 作业链（Snellius，账户 `lwsei16647`，分区 `fat_genoa`）

| 段 | 年份 | GWM=FALSE | GWM=TRUE | 状态（09-05 22:35） |
|---|---|---|---|---|
| hp1 | 1979–1990 | `26385995` | `26385999` | **COMPLETED**，12:50:57 / 12:49:03，exit 0，错误 0 |
| hp2 | 1991–2002 | `26385996` | `26386000` | **RUNNING**，2001-09 / 2001-10（~90%） |
| hp3 | 2003–2010 | `26385997` | `26386001` | PD `afterok:hp2` |
| hp4 | 2011–2019 | `26385998` | `26386002` | PD `afterok:hp3` |

每段：1 节点 192 核，`--ntasks=32 --cpus-per-task=6`（32 rank × 6 线程），cap 24 h，
实测 **1.07 h/模拟年**。SBU 计费 288/节点小时；已用 ~7.4k，全程估 ~27k，预算余 ~52 万。

### 1b. 关键路径

```
配置与脚本   /projects/0/prjs2087/vic/simulations/hprod/
               global_hp{1,2,3,4}.txt, global_hp{1,2,3,4}gwm.txt   ← 8 份配置
               run_hprod.slurm          ← 运行脚本，含 preflight（见 §4）
               seed_hprod.slurm         ← 起始状态补种（已跑过，不用再跑）
               slurm-<jobid>.out, log_hp*.txt
产出         /scratch-shared/sliu/hprod/
               result_hp{1..4}[gwm]/<arm>.<startyear>-01.nc   ← 逐月，每段 ~30 GB
               <arm>_state.<year>0101_00000.nc                  ← 段末态，~4 GB
               log_hp*[gwm]/vic.log.*.txt                       ← 32 个 per-rank 日志
起始状态     /scratch-shared/sliu/hspin/trans_state_prod.19990101_00000.nc
二进制       /projects/0/prjs2087/vic/code/VIC-e083c9f3/vic/drivers/image/vic_image.exe
               sha256 7f1e2a6e…  （每个 slurm-*.out 里都打印了，核对）
工具脚本     /projects/0/prjs2087/vic/scripts/
               make_hprod_configs.py, seed_plugin_state.py, seed_dam_history.py,
               dam_converge.py, hspin_converge.py, accept_h5.py（在 simulations/h5/）
Python 环境   ~/miniforge3/envs/vic_global/bin/python   （有 netCDF4、numpy、cartopy 0.25）
```

**scratch 14 天清理**——生产产出在 scratch 上。验收通过后要把末态和验收 JSON
归档到 `/projects/0/prjs2087/vic/archive/`（参照自然线 `archive/spinup_dualtrack_10yr_v2/`
的做法：带 md5，用 slurm 作业做），并更新运行日志的 `output` 列。

### 1c. 配置是怎么来的

模板是 `simulations/h5/global_h5.txt`——**唯一跑过全组合的配置**。
`make_hprod_configs.py` 逐行继承，只改时段、`INIT_STATE`、状态/输出路径、`GWM`。
所以每个 VIC 选项含默认值都写在文件里（负责人的硬性约定）。
两臂之间 diff 只有 `GWM` 一行 + 路径；四段之间只有时段 + 路径。

生效的关键项：全插件 `WATERUSE + IRRIGATION + DAMS + ROUTING + LANDUSE_FORCE`；
分解 `v1.1.0_20260825 wateruse_dams`；bundle `humanimpact_v1/…VersionA_16class…_v3.nc`；
植被 `FROM_VEGHIST`（`hi_veghist_monthly/` 1979–2019）；动态 Cv `hi_coverage/coverage_VersionA_v5_`
**从 1979 起全程开**（与自然线不同，自然线 2003 才切）；`BASEFLOW NIJSSEN2001`；
`COMPRESS 2`；`AGGFREQ NMONTHS 1`；43 个 OUTVAR。

---

## 2. 跑完之后你要做的事

### 2a. 每段落地时（自动接力，但你要核）

```bash
# 状态
sacct -j <jobid> --format=JobID,JobName,State,Elapsed,ExitCode -X
# 收尾行与错误扫描
tail -6 /projects/0/prjs2087/vic/simulations/hprod/slurm-<jobid>.out
# 末态存在且大小合理（~4 GB；GWM 臂 ~3.6 GB）
ls -la /scratch-shared/sliu/hprod/<arm>_state.*.nc
```

**注意日志目录里有陈旧文件**：`log_hp1/`、`log_hp1gwm/` 里还留着 09-04 两次误起的
per-rank 日志（含 `STATE_IRR_LEFTOVER` 错误）。`slurm-*.out` 末尾的错误扫描会把它们捞出来。
**按时间戳区分**：`find log_<arm> -name "*.txt" -newermt "<本次起跑时间>" -exec grep -l "\[ERROR\]" {} +`。
hp2 起的目录是干净的。

**Slurm `COMPLETED` ≠ 文件写完**——VIC 在最后一步之后才写末态，
传输/归档前用 stat 两次比大小确认不再增长。

### 2b. 全程验收（四段都完成后）

以 `simulations/h5/accept_h5.py` 为模板（它就是这套输出的验收器），改成逐段、逐臂读：
- 逐年通量表（P、E、R、B、Q、demand/withdrawn/consumed/returned、分部门取水、坝的
  storage/inflow/release）；**`OUT_DISCHARGE` 是 `m3 s-1`，唯一不是 mm 的通量，不要按 mm 求和**
- 段间接口：hp1 末月 → hp2 首月不应有跳变（重启无损性已在 `e083c9f3` 验证，但要看）
- 能量/水量误差年均值与尾部；已知爆点 50.5417°N/−124.3750°W（BC 海岸山）2003-12
  会在 hp3 里出现一次，病灶在蒸散路径（`OUT_EVAP` 8.8e7 mm 那种量级），**剔除后统计**
- 水库：用 `dam_converge.py <result.nc> <dam_params> <首年>` 出逐年表；**判据 2/4 在真实
  气象下测不出收敛，看趋势不看相邻年**（见 `HumanImpact_Hline_spinup执行与收敛_20260902.md` §9c）
- 两臂对比：**GWM=TRUE 臂 H5 实测 20% 开口水量平衡**（`ROUTING_FORCE FALSE`、无 MODFLOW 回流），
  验收结论第一句就写这个；负责人 09-04 被提醒后未撤，是知情决定
- 满足率等口径见总览 §5.8（`OUT_DEMAND` 是逐时步累加通量，单月不可引用）
- float32 输出用 float32 容差（总览 §5.10），别把舍入当违例

**别在登录节点算**——提交 slurm 作业（24 核、几小时足够）。画图用 **cartopy**，
海岸线 + 国界，Natural Earth 已离线缓存；模板 `simulations/h5/plot_h5.py`（47 张图的那版）。

### 2c. 文档与日志（负责人的固定约定）

- 验收文档 → `vic_global/vic_parameter/docs/HumanImpact_生产41年验收_<日期>.md`（中文，带日期）
- 运行日志 → `vic_infra/runs/2026-09.md`：`20260904-snel-hprod` 行已存在，状态现为 `running`，
  跑完把 `status` 改 `ok`、`sbu` 填实测、`output` 填归档后的路径。**失败也要记。**
  表格行中文、叙述节英文 `### date — title`。README 在 `runs/README.md`。
- 总览 `HumanImpact_H线总览_20260826.md`：§7 加「生产完成」，§8 索引加新文档
- 两个仓库都要提交推送：`vic_global/vic_parameter`（docs）、`vic_infra`（runs），
  远端都是 GitHub `StellaLiu-gogogo/`。**`vic_global/` 顶层那个空 `.git` 不是仓库，别被骗。**
- ADR-0003：**不就地改 VIC 源码**，修复走新 SHA，交给代码侧 agent（任务书放 `docs/prompts/`）

---

## 3. 如果某段失败

先看 **per-rank 日志**，主日志 `log_<arm>.txt` 的错误扫描常常是 0：

```bash
grep -h -B2 -A6 "\[ERROR\]" /scratch-shared/sliu/hprod/log_<arm>/*.txt | head -40
sacct -j <jobid> --format=JobID,NTasks,AllocCPUS,ReqMem,MaxRSS,ExitCode
```

- `exit 137` + 部分 rank `Exited with exit code 1` = 某个 rank `log_err`，**不是** OOM；
  纯 OOM 会全部 Killed。内存实测 ~450 GB / 1440 GB，有余量。
- 依赖链：一段失败，后面的会被 Slurm 自动 `CANCELLED`（无 `by <uid>`），
  修好后**从失败那段起重提**，后面的手动重新 `--dependency=afterok` 串上。
- 重提的并行规模必须是 `--ntasks=32 --cpus-per-task=6`（整节点 1440 GB）；
  只写 `--ntasks=32` 会只拿到 240 GB。
- 段内重启：VIC 只在段末写 state，中途死了只能重跑整段（每段 ≤ 13 h，可接受）。

---

## 4. 花了真实机时换来的教训（别再犯）

**4a. 跨插件重启（一天三次同类失败）**
spin-up 关着、生产开着的插件，其 `*_restore()` 读状态变量是**无条件**的，缺一个就死在初始化。
清单**从配置读**，不从记忆——`seed_plugin_state.py` 就是这么做的（读目标配置里 TRUE 的插件
→ 对照每插件的状态变量表 → 缺什么补什么）；`run_hprod.slurm` 的 preflight 同样按配置核对。
补值：有真值用真值（`STATE_LU_CV` = bundle 静态 Cv），否则用冷启动初值（灌溉四个 = 0）。
结构从跑过该插件的真实 state 抄（H5 末态 `/scratch-shared/sliu/h5/h5_state.20080101_00000.nc`）。
**而且要问：冷启动第一年替这个插件做了什么，补种把它跳过了没有**——坝的入流历史就是这条：
`INIT_STATE` 路径把首步当新月，立刻算 `total_inflow / register_steps`，补种状态里是 0/0。
详见总览 §5.13、spin-up 文档 §9b/§9e。

**4b. `grep -q` + `set -o pipefail` = SIGPIPE 141**——变量存在反而报缺。用 `grep -c`。白丢一次提交。

**4c. 链上的诊断作业失败不阻断链**——凡是「唯一产出某个结论」的作业，单独确认退出码。

**4d. 单位**：`OUT_DISCHARGE` 是 `m3 s-1`；`OUT_GDAM_*` 是 `hm3`；`history_inflow` 是每步 hm3 的月均。

**4e. Anunna 已退役**（09-01 删除 `vic_code/`、`vic_runs/`），H1r–H4r 与 A/B 诊断的载荷在
`/scratch-shared/sliu/{h1r,h2r,h3r,h4r,abdiag,abdiag_e083}/`，非 nc 产物在
`/scratch-shared/sliu/anunna_rerun/`。文档里出现的 `vic_runs/...` 路径按总览 §9.1 换算。

---

## 5. 负责人未决 / 已定

**已定**（别再问）：
- 十年过渡段够，不加（09-04，依据趋势检验，§2c 字面未过——文档已如实写）
- 两臂都跑（08-25 定）；GWM=TRUE 的 20% 开口知情未撤（09-04）
- spin-up 不开 water use（08-31）；`history_demand` 首年为 0 接受
- 判据全是差分/守恒，抓不到「两臂同错」——每次跑完 `check_baseflow_fraction.py`（已随 gate 自动）

**未决**（验收时摆出来）：
- GWM=TRUE 臂的 20% 开口是否影响其结果可用性——这是验收要回答的
- T1/T2/T4 三个坝分级是否也出 v2
- BC 爆点代码侧未修（两处热容 guard 碰不到蒸散路径）——是否立案

---

## 6. 文档索引（读的顺序）

1. `docs/HumanImpact_H线总览_20260826.md` —— **入口**。§5 是陷阱清单（5.8/5.10/5.11/5.13 最要紧），§7 决策，§8 索引
2. `docs/HumanImpact_H5_全配置五年验收_20260831.md` —— 同一配置五年的验收，你的验收模板
3. `docs/HumanImpact_Hline_spinup执行与收敛_20260902.md` —— 起始状态从哪来、水库判据怎么读
4. `vic_infra/runs/2026-09.md` —— `20260904-snel-hprod` 行 + 09-03/04 叙述段
5. `docs/prompts/` —— 给代码侧的任务书都在这

内存（agent 记忆）里对应条目：`cross-plugin-restart-state`、`smoke-config-conventions`、
`scope-h-line-only`、`e5-env-layout`、`wateruse-decomposition-constraint`。

---

## 7. 立刻可跑的核对命令

```bash
# 全链状态
ssh snellius 'sacct -j 26385995,26385996,26385997,26385998,26385999,26386000,26386001,26386002 \
  --format=JobID,JobName%8,State,Elapsed,End,ExitCode -X'
# 各臂进度（rank 0 日志最后一个时间步）
ssh snellius 'for a in hp2 hp2gwm hp3 hp3gwm hp4 hp4gwm; do f=$(ls -t /scratch-shared/sliu/hprod/log_$a/vic.log.*.000000.txt 2>/dev/null|head -1); [ -n "$f" ] && printf "%-8s %s\n" $a "$(grep -o "Running timestep [0-9]*: ([0-9-]*" "$f"|tail -1)"; done'
# 产出
ssh snellius 'ls -la /scratch-shared/sliu/hprod/result_*/ /scratch-shared/sliu/hprod/*_state.*.nc'
```

接手人：先跑这三条，再读 §2。
