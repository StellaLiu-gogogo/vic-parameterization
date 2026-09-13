# 任务：接手全球 VIC-WUR × MODFLOW 耦合运行

全球耦合 POC 十年（1979–1988）已在 Snellius 跑到一半，前两段完成、第三段运行中，
输入已与已验收的 41 年离线生产线和 `gv2p41` 稳态逐项对齐，重启已验证逐位一致，
61 个月已做过一次验收。**你接手的是「把它跑完、验收、给出结论」，不是重搭。**

**先读**：`docs/MODFLOW_耦合全球运行_状态与交接_20260913.md`——路径、每个输入的来历、
已验证的事实、踩过的八个坑，全在里面，本任务书不重复。
其次 `vic_infra/runs/2026-09.md` 里 `20260907-snel-cplpoc-*` 三行与四段叙述。

## 1. 目标

1. **看完十年**：段 3/4/5 正常跑完，每段结束做一次验收，链断了要能接上。
2. **跑完后出完整验收**：120 个月，用现成的 `accept_coupled_poc.py`。
3. **回答「耦合到底改变了什么」**：与 41 年离线生产线同期逐项对比。**这一项有时限，见 §4.1。**
4. **把三个待定问题整理成负责人能拍板的形式**（承压格增长、FOC、含水层厚度缺口）。

**不在范围内**：跑 FOC（负责人说参数还在调）、跑人类影响线、推到 41 年、
改 VIC 或耦合插件源码、改 `07mf_input/`、动 `10mf_ss_rebuild/` 的稳态产物。

## 2. 现在的状态（写于 2026-09-13，接手时先自己核一遍）

```
段1 26462702 完成 41.6h | 段2 26462703 完成 41.8h | 段3 26462704 运行中
段4 26462705、段5 26462707 排队（afterok）
产物 /projects/0/prjs2087/vic/coupled/Simulation_10yr/  68 个月  257 GB
```

实测 **104 分钟/模拟月**。段长 2 年 = 24 个月 ≈ 42 h，墙钟给的 72 h。

## 3. 链断了怎么接

`afterok` 链任何一段失败，后面会以 `DependencyNeverSatisfied` 被取消。重投方式：

```bash
cd /projects/0/prjs2087/vic/coupled
sbatch --ntasks=192 --time=72:00:00 \
  --export=ALL,CPL_START=<失败段起月>,CPL_END=<该段止月>,CPL_RANKS=192,CPL_RESTART=1,CPL_SIM=$PWD/Simulation_10yr \
  mf_coupled_nat_poc_snellius.slurm
```

**重投前必须检查**：最后一个状态文件是否写完整（正常约 2.4 GB；半截的会被下个月当完整状态读进去，
这个坑吃过一次）。驱动会跳过输出已存在的月份，所以**如果某月的 VIC 输出完整但状态是半截的，
两个都要删掉重跑那一个月**。`validate_restart_inputs` 会检查状态、前一日水头、当年 forcing 三样。

## 4. 建议做法

### 4.1 先做有时限的那件事

离线生产线的月文件在 `/scratch-shared/sliu/prod/result_p*/prod_p*_monthly.*.nc`，
mtime 2026-09-06，**scratch 14 天清除，约 09-20 到期**。耦合 vs 离线的对比依赖它。
**接手后第一件事是判断它还在不在**；若临近到期，先促升到
`/projects/0/prjs2087/vic/archive/` 再说，别等跑完十年才发现没得比。

对比口径建议：同期（耦合已完成的年份）逐月比 `OUT_GWRECHARGE`、`OUT_DISCHARGE`、
`OUT_RUNOFF`、`OUT_EVAP` 的全球面积加权均值与空间分布；离线是 GWM=TRUE 无回灌，
耦合多了 MODFLOW baseflow 回灌，**差异应当主要出现在 discharge 上**。
注意离线的月文件是整段一个文件（p1 = 144 个月），耦合是一月一个文件。

### 4.2 每段结束跑一次验收

```bash
python accept_coupled_poc.py --sim-root <树> --mode nat --coupling poc --suffix 5min_nogl \
  --domain .../vic_global_5min_domain_nogl.nc --dem .../dem_ini_oc.nc \
  --aqdepth .../aqdepth_ini_oc.nc --initial-head .../initial_head_gv2p41_5min_nogl.nc \
  --log-dir .../Simulation/log/global \
  --mf-listing .../modflow_workspace/mf_nat_poc/mf_nat_poc.lst \
  --outdir .../accept --tag cplpoc
```

**要盯的判据**（61 个月时的值，作为对照）：`[ERROR]` = 0；每月一次 `Normal termination`；
listing `PERCENT DISCREPANCY` = 0.00；水头每月至少 100 万格变化 > 0.01 m（若某月为 0，
说明反馈断了）；平均水头相对稳态的变化应当**趋平而不是持续发散**（61 个月时是
+0.19 m，最近 12 个月只动 0.02 m）。

### 4.3 承压格增长

十年跑完后重做一次归因（脚本已内置）：新增承压格的**海拔中位**与**回退格占比**。
61 个月时是 15 m / 1.0%（全域 338 m / 39.5%），即低地充水而非高山退化格。
如果十年末这两个数变了性质（比如回退格占比大幅上升），那是另一回事，要报。

## 5. 验收要看什么

一份中文文档 `docs/MODFLOW_耦合全球运行_十年验收_<日期>.md`，至少包含：

- 五段作业的墙钟、SBU、exit code；120 个月完整性
- `accept_coupled_poc.py` 的全部判据
- 耦合 vs 离线的对比表与图（§4.1）
- 承压格增长的十年归因
- 水位相对 `gv2p41` 稳态的漂移：是否收敛、收敛到哪
- 三个待定问题的整理，每个给出「现状 / 证据 / 需要负责人决定什么 / 代价」

## 6. 会让你白跑一次的坑

**全部八个写在状态文档 §7**，不重复。最容易再犯的三个：

- 改模板时，**注释里不能出现 `prepare_vic` 会改写的字段名**（它按子串匹配整行含注释）。
  启动脚本有前置检查，但只在提交时生效。
- **墙钟按 104 min/月 算**，且运行中的作业**普通用户不能加时限**，只能取消重投。
- **换任何静态输入前先想「稳态用的是哪一个」**。漏掉 `z0_floodplain`/`min_dem` 的
  v2 版已经导致一次跑了 14 h / 8 个月的作废。

另外两条环境事实：Snellius 的 GDAL 没有 HDF5 驱动（所以 clonemap 是 GeoTIFF）；
`/tmp` 在计算节点是节点本地的，产物写 GPFS。

## 7. 交付

1. `docs/MODFLOW_耦合全球运行_十年验收_<日期>.md`（中文）。
2. 更新 `docs/MODFLOW_耦合全球运行_状态与交接_20260913.md` 的 §1 与 §6，
   或写一份新的状态文档并在旧的里留指针。
3. `vic_infra/runs/2026-09.md`（或当月文件）每个 Snellius 作业一行，**提交时就写**，
   带 commit SHA、job ID、实际 SBU。
4. 新写的脚本放 `scripts/modflow_steadystate/`，带 header、可复用、不写死路径。
5. 提交并推送 `vic_parameter` 与 `vic_infra` 两个仓库。
   **工作树上有其他 agent 在并行提交：只 `git add` 自己的路径，不要 `git add -A`；
   提交后立刻 `git log` 确认没被别人的 commit 卷走**（发生过一次）。

## 8. 不要做的事

- 不改 VIC 或耦合插件源码。耦合驱动在 `wur-wsg/VIC` 仓库里，按 ADR-0003 只能按 SHA 部署，
  要改走代码侧 agent 与任务书。
- 不动 `vic_coupled/` 的任何原有输入文件（新文件用后缀，别覆盖）。
- 不删 `Simulation_rstA/` `Simulation_rstB/`——那是重启验证的证据。
- 不跑 FOC、不跑人类影响线、不跑 41 年，除非负责人另行指示。
- 不删任何 scratch 上的离线生产线结果。
