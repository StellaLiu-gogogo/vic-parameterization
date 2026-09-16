# 交接：自然线双生产（GWM=TRUE 已完成待收案 / GWM=FALSE 在跑）看护与收尾

> 交接日期：2026-09-05。交接人：自然线 spin-up/生产执行 agent。
> 接收人：生产线 agent。负责人（owner）：Sida Liu（Snellius 用户 `sliu`）。
> 站点：Snellius（本地 WUR 机器只有代码镜像与文档）。
> 源码：`wur-wsg/VIC` 分支 `fix-restart-luapply-snow-state`，
> 生产二进制 `code/VIC-e083c9f3`（sha256 `7f1e2a6e…`，指纹文件在旁）。

## 0. 一句话现状

**GWM=TRUE 的 41 年生产（p1–p4）已跑完且通量验收全绿**，但 lu_apply
爆点复发 3 个格点月，产品"收不收"待负责人拍板；**GWM=FALSE 的对称
生产（f1–f4）正在跑**（f1 已完成，f2 在跑）；一个 60 图的验收绘图
作业在排队。你的任务：看护 F 线到底、交付绘图包、归档促升、
把两个决策点递到负责人面前。

## 1. 已完成的工作（引用即可，不必重查）

### 1.1 spin-up（两轨均已验收归档，不要动）

- 双轨 spin-up v2（F=GWM FALSE / G=GWM TRUE，各 1979–1988×3 轮，
  `BASEFLOW NIJSSEN2001`）在 `VIC-e083c9f3` 下重跑并验收通过：
  衰减比 0.30–0.51，通量过 A 线，F baseflow 158.7 ≈ G recharge
  161.0 mm/yr（物理自洽的决定性证据）。
- 归档：`/projects/0/prjs2087/vic/archive/spinup_dualtrack_10yr_v2/`
  （6 末态 + 5 评估 json + MD5SUMS）。结果 doc：
  `vic_parameter/docs/Natural_双轨spinup结果_v2_20260901.md`。
- 历史包袱（只作背景）：v1 时代先后发现两个大坑并已闭环——
  ① 配置 `BASEFLOW ARNO` 误读 bundle 的 Nijssen d1–d4（bundle 无错，
  勿再提"Ws 单位 bug"，已撤回）；② `e083c9f3` 修复重启雪区不一致
  （改 state schema），触发全线作废重跑。

### 1.2 GWM=TRUE 41 年生产（NAT-PCV，跑完待收案）

- 链：p1(1979–90)→p2(91–02)→injlucv→p3(03–10)→p4(11–19)，
  job 26211252–56，全段 0 ERROR，492 月整。
- 产物（**scratch，注意 14 天清除**）：`/scratch-shared/sliu/prod/`
  `result_p{1..4}/`（月 17 变量 + 日 discharge，~131 GB）+
  `p{1..4}_state`（p4 末态 = 2020-01-01，是续跑/耦合的口）。
- 验收：逐年 EE p99 0.76–1.05 W/m²（阈 5）、WE ~1e-5、discharge
  年序列 42–47 m³/s 平稳、段边界无跳变;诊断 json：
  `prod_accept.json`、`blowup_scan.json`（同目录）。
- **红旗（未销案）**：lu_apply 爆点复发 3 例，全部单格点单月、次月
  自愈：2003-12 BC（50.54°N/124.38°W，EE=−1.19e8，与 E5c 立案值
  原样复发）、2005-12 Stikine（−8.75e4）、2011-01 Julian Alps
  （46.46°N/13.21°E，EE=−6.64e14，WE≈0）。`e083c9f3` 的守卫触发
  6,990 次仍未覆盖该路径 → **生产准备计划清单第 11 项已重开**，
  代码侧任务书在本目录（`prompt_luapply_transition_cell_blowup.md`
  的重开续篇，见目录内最新文件）。

### 1.3 GWM=FALSE 41 年生产（F 线，在跑）

- 链：f1(26382966, **已完成** 0 ERROR)→f2(26382967, 在跑)→
  injlucvf(26382968)→f3(26382969)→f4(26382970)。
- 配置 `global_f{1..4}.txt` = p 配置克隆：GWM FALSE（NIJSSEN2001
  baseflow 真正生效）、路径 `/scratch-shared/sliu/prodf/`、
  **删了 OUT_GWRECHARGE**；f1 INIT_STATE=归档 F 轨 c3。
- 全部 **96 核半 fat 节点**（实证 I/O-bound：同墙钟、半 SBU——
  spin-up 与 f1 都验证过）。

### 1.4 在排队的验收绘图（60 图全量包）

- job **26411938**（`/scratch-shared/sliu/prod/prod_plots.py` +
  `prod_plots.slurm`，5 h cap）：25 场 × 41 年均值全球图 +
  25 场 × 12 联 climatology + 8 重点区域图 + 年际/季节序列 +
  `accept_summary.md` 统计表；缓存 `prod_means_cache.npz`。
  输出 `/scratch-shared/sliu/prod/accept_plots_prod/`。
  （第一版 26411935 因 climatology 归一化 bug 被撤，已修——
  如需改图，改脚本后**必须重新 sbatch**，见 §3 陷阱 1。）

### 1.5 文档（均已更新到位）

- 运行日志：`vic_infra/runs/2026-08.md`（提交行+叙述节）、
  `2026-09.md`（完成行+叙述节；F 线提交行 `20260904-snel-prodf-f1f4`，
  GWM=TRUE 完成行 `20260905-snel-prod41yr-done`）。
- 生产准备计划 `Natural_生产准备计划_20260822.md` 清单：
  第 5/10/12 项 ✅，第 11 项**重开**，第 8 项见 §4.5。
- spin-up 结果 doc v2 + v1 的作废 banner。

## 2. 你要接的活（按优先级）

1. **看护 F 线到底**（预计 9/8 前后收官）：
   - f2 完成后 `injlucvf` 会自动注入 `STATE_LU_CV` 并**在作业内
     逐位自检**（脚本 `scripts/add_lucv_state.py` +
     `verify_lucv_state.py`，已参数化 SRC/DST）；自检不过 f3 会被
     afterok 挡住——此时先查 `slurm-26382968.out`。
   - 每段完成后：`grep -cE "^\[ERROR" simulations/prod/log_f*.txt`、
     state 文件在、月数对（f1/f2=144，f3=96，f4=108）。
   - f3/f4 出来后跑爆点扫描（复用
     `/scratch-shared/sliu/prod/blowup_scan.py`，改 BASE 与段表）：
     **预期那 3 个格点月在 F 线复现**（同一 lu_apply 路径），
     单列即可，不阻塞。
   - F 线整线验收：复用 `prod_plots.py`（改 BASE=prodf、OUT 目录、
     缓存路径、段表；F 线**没有 OUT_GWRECHARGE**，从 V2D 里删掉，
     baseflow 应 ~10² mm/yr 量级——这是 F 线的核心物理量）。
2. **交付绘图包**：26411938 完成后把 `accept_summary.md` + 代表图
   给负责人过目（全量 60 图留 Snellius）。
3. **归档促升**（模板：`simulations/spinup/promote_v2.slurm`，
   staging 分区 + md5 校验）：
   - GWM=TRUE：`p{1..4}_state` + `prod_accept.json` +
     `blowup_scan.json` + `accept_plots_prod/`（图小,可全收）→
     `archive/prod_natpcv_41yr_gwm_v1/`（名字可议）。
     **月/日结果 ~131 GB 是否促升由负责人定**（归档策略原文是
     "只留末态+收敛 json"，但这是正式产品，问一句再动）。
   - GWM=FALSE 同理，等 f4 验收后。
4. **递两个决策点给负责人**（不要替他决定）：
   - GWM=TRUE 产品按"通量可用、EE/WE 在 3 个污点月不可信"接收，
     还是等 lu_apply 再修一轮后重跑 p3/p4（~1 万 SBU/1.5 天）？
   - 生产月/日输出（131 GB×2 线）促升归档还是留 scratch 定期 touch？
5. **杂项**：
   - scratch `e4a/e5/e6` 已于 2026-09-02 touch 过一轮，**~9/16 再次
     到期**——到时按负责人 9/2 的口径再 touch 或促升取证目录。
   - 两条防复发建议还欠负责人一句话：bundle 全局属性
     `baseflow_formulation = "NIJSSEN2001 d1-d4 stored as Ds/Dsmax/Ws/c"`；
     `runoff_GWM` 的死变量 `Dsmax`（runoff.c:~601）上报代码侧。

## 3. 陷阱清单（本月踩过的，别再踩）

1. **Slurm 提交即固化脚本副本**——给已排队作业改 `.slurm`/被其调用
   的脚本路径无效；要么 scancel 重提，要么把关键步骤写进同一作业
   （injlucvf 就是这么设计的）。本月两个 agent 各踩一次。
2. **不要在 login node 跑分析**——一律 sbatch（负责人明令）。
   轻量到秒级的 sanity check 除外，拿不准就提作业。
3. **mask 陷阱**：`np.asarray(masked_array)` 会把海洋 fill
   （9.97e36）漏进统计；一律 `set_auto_mask(True)` +
   `masked_where(abs>1e30)`（`blowup_scan.py` 是范例）。
4. **96 核半节点是这套 I/O-bound 工况的甜点**——VIC 全球 5min 在
   96c 与 192c 墙钟持平；genoa 分区无预算（产品表只有
   cbuild/fat_genoa/fat_rome/staging），别试。
5. 配置惯例：写全所有 VIC 选项；改配置行要带日期注释；
   **不动 bundle、不动归档、不在原地改 VIC 源码**（新修复走新 SHA）。
6. 日志惯例：`vic_infra/runs/2026-09.md` 中文表格行 + 英文
  `### date — title` 叙述节，SBU/job id/墙钟都记。

## 4. 关键路径速查

| 什么 | 哪里 |
|---|---|
| 生产配置/脚本/日志 | `/projects/0/prjs2087/vic/simulations/prod/`（`global_p*.txt`、`global_f*.txt`、`run_prod.slurm`、`inject_lucv_f.slurm`、`log_p*.txt`、`log_f*.txt`） |
| GWM=TRUE 产物+诊断 | `/scratch-shared/sliu/prod/` |
| GWM=FALSE 产物 | `/scratch-shared/sliu/prodf/` |
| spin-up 归档 | `/projects/0/prjs2087/vic/archive/spinup_dualtrack_10yr_v2/` |
| 注入/校验/扫描脚本 | `/projects/0/prjs2087/vic/scripts/`（`add_lucv_state.py`、`verify_lucv_state.py`）、`/scratch-shared/sliu/prod/`（`blowup_scan.py`、`prod_plots.py`） |
| 文档 | `vic_global/vic_parameter/docs/`（结果 doc、生产准备计划、本目录 prompts） |
| 运行日志 | `vic_infra/runs/2026-09.md` |
| 二进制 | `/projects/0/prjs2087/vic/code/VIC-e083c9f3/`（+ 指纹） |

## 5. 边界

- spin-up 两轨、归档、bundle：**只读**。
- lu_apply 爆点的代码修复：**不在本任务**（代码侧任务书另有，
  修好后是否重跑 p3/p4/f3/f4 由负责人定）。
- H 线（hspin/hprod/h5 等作业）：另一 agent 负责，队列里看到别碰。

---

## 6. 接收人进展（2026-09-05 晚，生产线 agent）

**做了什么**

- f1 收案：0 ERROR、144 月/4,383 日整、`f1_state.19910101_00000.nc` 3.76 GB；
  25:32:50 @96c = **3,679 SBU**（p1 8,014 @192c）。f2 09-05 22:07 起跑。
  全线 SBU 估 ~12.5k（§1.3 的 5–6k 漏算了 fat 系数 1.5）。
- **F 线收尾全部挂 Slurm 依赖，无人值守可跑完**（脚本在
  `simulations/prod/`，项目区，不怕 scratch 清除）：
  - `acceptf` 26412546（afterok:f4）：日志 0 ERROR、5 个末态在、月数
    144/144/96/108、逐年 EE p99<5、**baseflow>0**（GWM=FALSE 硬门槛）、
    爆点扫描逐条对照 GWM=TRUE 的 6 例 → `prodf/prod_accept_f.json`、
    `blowup_scan_f.json`；EE/WE **均值不设门槛**（见下）。
  - `prodplotsf` 26412547（afterok:f4）：60 图 → `prodf/accept_plots_prodf/`。
  - `promotef` 26412548（afterok 上两者）→ `archive/prod_natpcv_41yr_nogwm_v1/`
    （末态×5 + diag + config + 图，**不含结果 ~130 GB**）。门槛不过即不促升。
- **GWM=TRUE 促升** `promotegwm` 26412601（afterok:26411938 绘图）→
  `archive/prod_natpcv_41yr_gwm_v1/`，同样不含 131 GB 结果；README 写明污点。
- **新发现（改了 §1.2 的结论）**：原 `blowup_scan.py` 只扫 p3/p4。
  `blowup_scan_all.py`（job 26412549）扫 p1–p4 后共 **6 例**：p2 再添
  1996-12 Cook Inlet 相邻两格点、1999-01 Idaho，EE −3.5e6～−2.55e7、
  WE −7e4～−6.7e5 mm，单格点单月、前后月正常、积雪期。p2 是 static Cv、
  landuse 关闭——**爆点路径不需要 Cv 切换**。已写入：archive README、
  `blowup_scan_f.py` 对照表、清单第 11 项、任务书
  `prompt_luapply_transition_cell_blowup.md` §6（含小域复现方案）。
- **绘图包已交付、促升已完成**（09-06 凌晨）：26411938 完成 1:21:33；promotegwm 26412601
  `PROMOTE_GWM_OK`，`archive/prod_natpcv_41yr_gwm_v1/` 16 GB（末态×5、diag、config、61 图、
  README、MD5SUMS）。`accept_summary.md` 末行已改成 6 例。
- **更正「通量场干净」**（`blowup_cell_fluxes.py`，job 26414459，json 在 archive diag）：
  6 例中 5 例把水量误差记成**一步之内的假蒸发**（OUT_EVAP 月和 = 该步值，BC 8.85e7 mm、
  Idaho 2.07e7、Cook Inlet 5.1e6/2.2e6、Stikine 9.2e4；WE = −EVAP/31 → 单日步；日 EE ≈
  假蒸发潜热的 1.3–1.7×）。Julian Alps 纯能量、EVAP 正常。其余变量六格点前中后正常。
  全球陆面月均 EVAP 被抬 +35.4 mm（2003-12）/+9.4（1999-01）/+2.3（1996-12）——
  **series_annual 里 2003 年 574.5 mm/yr 的尖峰是假的**；41 年均 EVAP 图 5 格点污染。
  用 OUT_EVAP 必须 mask 这 5 个格点月。runoff/recharge/SWE/Q 确实干净。
- 图面两个疑点 = bundle 特征，非运行缺陷（写进 archive README）：自然 bundle 无水体类，
  湖泊 = class 14 裸地（五大湖 3,188 纯裸地格点，recharge 520 mm/yr——`OUT_GWRECHARGE`
  喂 MODFLOW 时湖区要另处理）；L2 深度是离散类 {0.5…4.0 m}、边界直线，土壤水 mm 图呈台阶。
- **60 图审阅结论**（并行 agent 审 3/11 批完成即触账号 session 上限，已重试；其余人工过：通量图、
  季节循环、SWE 气候态）：无海洋泄漏/缺地/场间矛盾，雪相位正确，6 污点格点只在既定位置。两个
  看似缺陷者经 bundle/数据核查均非缺陷：L2 土壤水直线台阶 = bundle L2 深度离散类边界（N–S 96%、
  E–W 95% 的过渡恰在整数度线上）；北方雪区 EE 正偏差剔除 6 格点后面积加权 +0.0346 W/m²（=
  spin-up 验收值），>1 W/m² 仅 0.61% 陆地、最大 3.5，在 A 线内。已写入 archive README。
- **60 图全部过完**（agent 审 3/11 批后账号子代理上限两次卡死，其余 57 图主会话人工读，标记项
  用 bundle/缓存均值核实）。发现并修了一个绘图缺陷：恒零场（GWM=TRUE 的 baseflow、
  FROZEN_SOIL=FALSE 的 soil ice）的 12 联气候态因色标退化，M1–M11 画在色标底、只有 M12 画在 0。
  `prod_plots.py`/`prod_plots_f.py` 已加恒定场 ±0.1 色标（`patch_constant_norm.py`），GWM=TRUE
  包已用缓存重绘（job 26423203，排队 13.5 h、跑 3 min），60 图+脚本+日志已同步进 archive，MD5SUMS 重生成（93 条全 OK）。
- 文档：`vic_infra/runs/2026-09.md` 两行（f1 行更新 + `20260905-snel-prod-accept-chain`）
  + 晚间叙述节。均**未 commit**。

**负责人已定（09-06 下午）：mask 爆点格点月。** 已执行：GWM=TRUE maskgwm 26429174 → resyncgwm 26429175；
F 线 maskf 26429176（afterok acceptf）→ plotsf 26429177 → promotef 26429178（原 plotsf/promotef 已撤）。
规则与回滚记录见 `mask_taint.py` / `taint_mask_prod_<line>.json`（记录先落盘再改数据，可回滚；重跑幂等）。
**GWM=TRUE 已完成**（maskgwm 26429623 @fat_rome，resyncgwm 26432556）：6 格点月/16 值/0 校验失败；
全球 41 年均蒸发 544.337→**543.187** mm/yr，水量残差 −1.302→**−0.153**，EE 均值 −5.9e5→**+0.035** W/m²，
EE_absmax 1e6–5.5e13→3.5–4.6；EE_p99 不变。归档已同步、MD5 100 条全对。
**F 线**：maskf 26429176 会在 acceptf 后自动做同样的事，之后 plotsf 26429177 / promotef 26429178。
决策点 1 由此收案为「mask 后接收」；决策点 2（131 GB 促升）仍待定。
**注意**：本归档目录下 `mf_ss_inputs/` 是另一 agent 的 MF6 稳态输入（09-06 23:26 放入），
只用 OUT_GWRECHARGE/OUT_DISCHARGE、不受 mask 影响，且不在本目录 MD5SUMS 覆盖内——别误删、别误当自己的产物。

**负责人已定（09-07）：月/日结果促升长期存储 —— 决策点 2 收案。** GWM=TRUE 130 GB（mask 后）
促升作业 26442686（staging，源端 md5 → 复制 → 目标端 md5 → 逐行比对）→
`archive/prod_natpcv_41yr_gwm_v1/results/result_p{1..4}/`；F 线 26442688 挂 afterok:promotef 自动跟进 →
`archive/prod_natpcv_41yr_nogwm_v1/results/`。scratch 副本留到自然到期，不再是唯一副本。

**代码侧任务书已重写（09-07）**：`prompt_luapply_transition_cell_blowup.md` 整本换成「单格点单步假蒸发」，
旧的 Cv 切换假设移入附录 A，可直接交给代码侧 agent。文件名沿用旧名（运行日志有溯源引用）。

**给下一位的看护清单**

1. **f2 第一次尝试因 Genoa 全线故障（09-06 20:09–20:13，`fat_genoa` 48 + `genoa` 735 节点全 down*，~22 h 处）被 Slurm requeue**，半截输出已移到
   `prodf/f2_attempt1_fcn73down/`，作业 ID 不变、链保持；重跑 ~25.5 h → injlucvf 26382968 → f3（~17 h）→ f4（~19 h），
   f4 预计 **09-09**。若 requeue 后再次异常，先 `sinfo -p fat_genoa` 看分区是否还在 down。
   **Genoa 故障期间：VIC 段只能等；纯 Python 的分析/mask 作业改投 `fat_rome`**（有预算、有空闲节点，
   同一 conda 环境已验证）——maskgwm 已这样改投（26429623/26429624）。若 Genoa 长时间不恢复、
   负责人考虑把 F 线整体搬到 fat_rome，需先确认 `VIC-e083c9f3` 二进制在 Rome（znver2，无 AVX-512）上可跑，
   且重提会换 job id、afterok 链要整条重搭。每段完成照 §2.1 查一遍（acceptf 之后也会再查）。
2. f4 后看 `slurm-26412546.out`（acceptf）与 `slurm-26412547.out`（prodplotsf）
   在 `simulations/prod/`；两者 exit 0 才会有 promotef。若 acceptf 挡住了，
   先看 `prodf/prod_accept_f.log` 的 `FAIL:` 行——门槛是硬的，别绕。
3. promotegwm 跑完后核 `slurm-26412601.out` 有 `PROMOTE_GWM_OK` 且
   `du -sh archive/prod_natpcv_41yr_gwm_v1`（预期 ~16 GB + 图）。
4. 决策点仍是两个（§2.4），但第一个的措辞要改成"**6 个污点格点月（3 个与 Cv 切换
   无关；5 个把假蒸发写进了 OUT_EVAP，2003 全球年蒸发因此高 5%）**"。第二个补一句：`/gpfs/work4` 剩 979 TB、项目目录现 784 GB，
   空间不是障碍。
5. 09-16 前后：`e4a/e5/e6` 再 touch 或促升；`prod/` 的 p1 结果与末态
   09-02 写的，也在 **09-16** 到期——末态已由 promotegwm 收进 archive，
   但 131 GB 结果若负责人未定，届时要 touch。

