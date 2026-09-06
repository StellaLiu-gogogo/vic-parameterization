# 任务：用 41 年 NAT-PCV 生产结果制备 MODFLOW steady-state 的三个水文输入

VIC-WUR 与 MODFLOW 6 的全球 steady-state 工作流已在 2026-08 重构完成
（`vic_parameter/scripts/modflow_steadystate/`，commit `a2c6413a`，审计与决策见
`docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md`）。它现在吃的还是 2025 年
旧跑的**占位输入**。41 年自然线生产（GWM=TRUE 臂）已于 2026-09-05 在 Snellius 跑完并验收，
你的任务是从这套结果制备正式的三个输入，传回 Anunna，并证明接口能跑通。

**不在本任务范围内**：全球 steady-state 正式运行、耦合初始水头替换、插件里的 qbank 更换。
做到 §7 的交付为止，然后停。

## 1. 目标

交付 `mf6_steady_state.py` 顶部三个 REQUIRED 输入的正式版本，覆盖 1979–2019：

| 输入常量 | 变量名（脚本写死） | 单位与语义 | 来源 |
|---|---|---|---|
| `RECHARGE_INPUT` | `OUT_GWRECHARGE` | mm/year：**先按日历年求和，再对年平均** | 月文件 |
| `DISCHARGE_INPUT` | `OUT_DISCHARGE` | m³/s：全期时间平均 | 月文件 |
| `BANKFULL_DISCHARGE_INPUT` | `bankfull_discharge` | m³/s：日年最大值序列 + 经验 Weibull，RP = 1.5 | 日文件，由 `bankfull_preprocessing.py` 生成 |

前两个可以放同一个文件（占位产品就是这样），第三个由现成脚本生成并自带 `.qa.json`。

## 2. 已经定死、不要改的

- Bankfull 方法：日 AMS + Weibull RP 1.5，`--min-years 10`，日历年（2026-08-22 决策 1）。
- recharge 语义沿用占位产品：`units = mm`、`cell_methods = time: sum` 的月值，年累积后取时间平均，
  结果解释为 mm/year（审计文档 §2.2，旧产品全球均值约 227 mm/yr，用作量级核对）。
- 网格与 domain：1680 × 4320，lat 升序，active domain 用
  `01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc`（2,188,551 格）。脚本会自己按 domain
  重建 ibound，但你的产品在 domain 内不得有 NaN；有就必须解释来源并记录数量。
- steady-state 脚本本身、其默认配置（`--surfaces v2 --top-source dem --icelltype 0 --dvclose 0.1`）
  和 `07mf_input/` 静态输入一律不动。
- 用 GWM=TRUE 臂（`result_p{1..4}`）。GWM=FALSE 的 F 线还在跑，不等它。
  这是负责人待确认的科学选择，在交付文档里明确写出来。

## 3. 路径

**Snellius**（用户名 `sliu`，`ssh snellius` 在三个登录节点间轮询，`/tmp` 不跨节点）

```
/scratch-shared/sliu/prod/result_p1/prod_p1_daily.1979-01-01.nc    22.4 GB  OUT_DISCHARGE 逐日 1979-01-01..1990-12-31
/scratch-shared/sliu/prod/result_p1/prod_p1_monthly.1979-01.nc     18.3 GB  17 变量 逐月
/scratch-shared/sliu/prod/result_p2/prod_p2_{daily,monthly}.1991-*  1991–2002
/scratch-shared/sliu/prod/result_p3/prod_p3_{daily,monthly}.2003-*  2003–2010
/scratch-shared/sliu/prod/result_p4/prod_p4_{daily,monthly}.2011-*  2011–2019
```

四段合计 131 GB，模型 commit `wur-wsg/VIC e083c9f3`，验收记录在
`vic_infra/runs/2026-09.md`（`20260905-snel-prod41yr-done`）。

- 解释器：`/gpfs/home2/sliu/miniforge3/envs/vic_global/bin/python`（xarray 2026.7、dask、netCDF4 1.7.4）。
  **永远用绝对路径**，Snellius 上没有 conda init，也不要去加。
- 项目空间：`/projects/0/prjs2087/vic/`，其中 `code/` 放按 SHA 检出的仓库，`archive/` 放促升的产物。
- 分区：`rome` 128 核 229 GB，`genoa` 192 核 344 GB，`fat_rome` 983 GB。按整节点计费。

**Anunna**（用户名 `liu297`）

```
/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/           本仓库（HEAD 34a3c3d0）
  scripts/modflow_steadystate/{bankfull_preprocessing,mf6_steady_state}.py
  slurm/mf_bankfull_preprocessing.slurm   slurm/mf_steady_state_global.slurm
/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/99input_processing/
  inputmaps_vicwurmf/mean30year_1979_2010_vicwur5min.nc     占位 recharge + discharge（对照用）
  bankfull_discharge_daily_1979_2018.nc                      占位 bankfull（对照用）
/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10mf_ss_rebuild/   steady-state 现有输出
```

解释器 `/home/WUR/liu297/miniconda3/envs/vic_global/bin/python`。**不要用裸 `python3`**，
Anunna 的 `.bashrc` 把它指向了 `nco_env`。

## 4. 建议做法

数据留在 Snellius 上算，只把三个小产品（合计 < 100 MB）传回 Anunna。

1. **先看时限。** `stat` 四段结果的 mtime；scratch 14 天清除，p1 是 09-02 写的，**09-16 前后到期**。
   如果任何一段离到期不足 4 天，先把它促升到 `archive/prod_natpcv_41yr_gwm_v1/results/`
   再开工（已促升的目录里只有末态和诊断，不含这 131 GB）。
2. **等 mask 作业。** Snellius 上 `maskgwm`（26429174）和 `resyncgwm`（26429175）正在对
   `result_p{2,3,4}` 月文件**原地**改写爆点格点月。`sacct` 确认两者都结束后再读月文件。
   日文件不受影响，bankfull 可以先跑。
3. **按 ADR-0003 部署代码。** 用 deploy key `~/.ssh/deploy_vic_parameterization` 把
   `StellaLiu-gogogo/vic-parameterization` 克隆到 `/projects/0/prjs2087/vic/code/vic-parameterization-<sha8>`，
   检出与 Anunna 一致的 commit。**不要 rsync 或 scp 脚本过去**。当前 Snellius 的 `code/` 里只有 VIC 和 mf6。
4. **bankfull。** `sbatch` 跑 `bankfull_preprocessing.py`，`--discharge-glob` 指向四个日文件，
   `--var OUT_DISCHARGE`，`--year-start 1979 --year-end 2019`。先读一遍脚本确认它对多文件拼接
   和 chunk 的处理；跨段边界（1990/1991、2002/2003、2010/2011）**必须核对无重复日、无缺日**。
   Anunna 上跑 1979–2018 用了 16 核 100 GB、约 1 小时；Snellius 上整节点 `rome` 一小时约 128 SBU，
   提交前把估算写进 run log。
5. **recharge 与 discharge 均值。** 写一个小脚本（放进 `scripts/modflow_steadystate/`，
   带 header、可复用、不写死路径），从四个月文件算：`OUT_GWRECHARGE` 按年 `sum` 再 `mean`，
   `OUT_DISCHARGE` 直接 `mean`。输出一个文件，变量名与单位属性照搬占位产品，
   加 `cell_methods`、`source_files`、`source_commit`、`period`、`gwm_arm` 全局属性。
   跨年时 **1979 到 2019 都是完整年**，不需要截断；但要打印每年月数 = 12 的检查。
6. **命名与落位。** 产品先写到 Snellius 项目空间
   `/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/`，建议命名：
   `mean41yr_1979_2019_natpcv_gwm_v1.nc`、`bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc`（+ `.qa.json`）。
   生成 md5 manifest 后 `rsync -a --partial` 到 Anunna
   `vic_parameter/outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/`，到达后**重新校验 md5**。
7. **接口验证（Anunna）。** 改 `mf6_steady_state.py` 顶部三个路径指向新产品，用
   `--subset 45,52,-5,10 --tag prod41_smoke --output-root <scratch 目录>` 跑一次 subset smoke，
   证明三输入读取、单位、网格全部对上。**不要跑全球**，也不要碰 `10mf_ss_rebuild/` 里的 gv2 产品。

## 5. 验收要看什么

写成一份 QA JSON 加一份 markdown，至少包含：

- 三个变量在 domain 内的 NaN / 负值 / 零值格点数，与 domain 外的 NaN 数（应等于非 active 格数）。
- recharge：全球面积加权均值（对照旧的约 227 mm/yr）、p5/p50/p95、与占位产品的差值图。
- discharge：与占位产品在主要大河出口的对比表（至少 Amazon、Congo、Mississippi、Yangtze、Ganges）。
- bankfull：`Qbank / Qmean` 的 p5/p50/p95（审计 §2.4 旧产品中位数 26.6，headwater 偏大是已知问题，
  要报分级诊断而不是盲目接受）、`Qbank < Qmean` 的格点比例（旧 0.10%）、零流量格点数（旧 37,819）。
- 三张 Cartopy 全球图：recharge、mean discharge（log）、bankfull（log）。
- subset smoke 的 budget report JSON 与 `gv2` 同区域结果的粗对比。

## 6. 会让你白跑一次的坑

- `OUT_GWRECHARGE` 和 `OUT_RECHARGE` 在月文件里**同时存在**。脚本用的是前者。
  动手前到 `vic_coupled/VIC/vic/` 源码里确认两者定义的差别，在交付文档里写一句。
- 月 recharge 是 `time: sum`，直接 `mean` 会得到 mm/month，差 12 倍。
- 日文件每个 22 GB、4383 天，不要整读进内存；用 dask 按 lat/lon 分块，`time` 维不分块。
- `ssh snellius` 两次命令通常落在不同登录节点，中间文件走 `$HOME` 或项目空间。
- Snellius 上 `sbatch` 才是真跑，`bash xxx.slurm` 只能作语法检查。
- 产品的 lat 必须升序、与 domain 逐位一致；VIC 输出本身是升序，但如果你用了 `sortby` 或 cdo 要回头核对。
- `vic_parameter/manifests/` 已有六万个小文件，QA 产物合成一个 JSON，不要一格点一文件。

## 7. 交付

1. Snellius 项目空间与 Anunna `outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/` 各一份产品，md5 一致。
2. `scripts/modflow_steadystate/` 里新增的均值脚本，加对应 `slurm/`（Snellius 版可放 `vic_infra` 之外，
   但路径值要从 `vic_infra/sites/snellius.yaml` 读或在 header 里注明来源）。
3. `mf6_steady_state.py` 与 `mf_bankfull_preprocessing.slurm` 的路径更新，作为一个 commit，
   commit message 写明替换的是哪三个占位文件。
4. `docs/MODFLOW_SteadyState_输入更新_prod41yr_<日期>.md`：数据来源、方法、QA 结果、
   `OUT_GWRECHARGE` 与 `OUT_RECHARGE` 的区别说明、GWM 臂选择待确认、subset smoke 结论。
5. `vic_infra/runs/2026-09.md` 每个 Snellius 作业一行，**提交时就写**，带 commit SHA、job ID、SBU。

## 8. 不要做的事

- 不删任何文件，包括 scratch 上的结果和 Anunna 上的占位产品。
- 不改 `mf6_steady_state.py` 除路径以外的任何逻辑，不改 `07mf_input/`。
- 不跑全球 steady state，不替换 `10mf_ss_rebuild/` 的 gv2 产品。
- 不从脏工作树提交 Snellius 作业；如果不得不提交，run log 里明确记 dirty。
