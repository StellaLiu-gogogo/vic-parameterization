# 任务：修复 routing 水量平衡检查的绝对容差 bug（生产阻断级）

## 0. 一句话

`rout_basin_run.c` 的 discharge 水量平衡检查用**绝对容差 1e-10 m³/s** 判
~1e5 m³/s 量级的通量，浮点舍入必然越线 → 大河涨水后全球 routed 运行**必然
被 `log_err` 终止**。改为**相对容差**（用 VIC 自带 `assert_close_double`），
不改任何计算结果，只改判错的度量。

## 1. 实测证据（Gate E5c，2026-08-23）

全球 NAT-PCV 组合 smoke（Snellius job 25968367，192 rank，binary `1b0597b9`）
在 **timestep 64（2003-03-06）**、rank 0 终止：

```
[ERROR] ../../plugins/routing/src/rout_basin_run.c:186: errno: Operation not
permitted: Discharge water balance error [-0.0000].
in: 161551.8795 out: 160568.8392 prev_storage: 16307.0764 cur_storage 17290.1167
```

自查这些数字：`prev + in − (out + cur) = 16307.0764 + 161551.8795 −
160568.8392 − 17290.1167 ≈ 0`。打印的误差是 `-0.0000`（`%.4f` 格式，即
|err| < 5e-5），**相对误差 < 3e-10 —— 账是平的**。触发它的是：

- `rout_basin_run.c:31`：`#define ROUT_BALANCE_ERROR_THRESH 1e-10`（绝对值）
- `rout_basin_run.c:184-196`：`fabs(prev_stream + inflow + runoff −
  (discharge + stream + leakage_actual)) > ROUT_BALANCE_ERROR_THRESH → log_err`

通量 ~1.6e5 m³/s（亚马逊干流量级）时，double 的表示精度本身就是 ~1e-11，
每步还要累加 `rout_steps_per_dt`（本配置 24）个子步与 UH 卷积
（`UH_LENGTH=49`）的贡献，舍入累积到 1e-9~1e-5 是浮点运算的必然。

**为什么此前的 E6 routing smoke（job 25967447）没触发**：它只跑了冷启动的
1979 年 1 月，discharge 峰值才 1.4e4 m³/s，绝对舍入还没长过 1e-10。任何跑过
spin-up 期、出现大河的全球 routed 运行都必然踩中——与此前 `CanopLayerBnd`
NULL-deref 同类：只有全尺度+长时段才暴露。日志：
`/projects/0/prjs2087/vic/simulations/e5/log_e5c.txt`。

## 2. 修复方案

VIC 自带 numpy 风格的比较函数（`vic/vic_run/src/comparisons.c:48`，已核实）：

```c
bool assert_close_double(double x, double y, double rtol, double abs_tol);
// 通过条件: |x − y| <= abs_tol + rtol * |y|
```

`lu_apply.c` 已在用它（`assert_close_double(Cv_sum, 1., 0., AREA_SUM_ERROR_THRESH)`），
是仓库内的惯用法。把 `rout_basin_run.c:184-196` 的检查改为：

```c
if (!assert_close_double(prev_stream + rout_var[iCell].inflow +
                         rout_var[iCell].runoff,
                         rout_var[iCell].discharge + rout_var[iCell].stream +
                         leakage_actual,
                         ROUT_BALANCE_ERROR_THRESH, ROUT_BALANCE_ABS_THRESH)) {
    log_err(...同原文...);
}
```

- `ROUT_BALANCE_ERROR_THRESH` 保持 `1e-10`，但语义从绝对变为**相对**——
  相对 1e-10 在 16 位有效数字中仍占 10 位，真正的守恒 bug（漏加一项、
  符号错）误差是百分比量级，照样立刻被抓；
- 新增 `#define ROUT_BALANCE_ABS_THRESH 1e-6`（m³/s）兜底小通量格点，
  1e-6 m³/s 远小于任何有水文意义的流量；
- **同一 define 与同一检查在 `rout_random_run.c`（`:31` 与对应检查处）
  重复存在，必须一并修改**，两个文件保持一致；
- 同文件中 leakage 的 `leakage_unmet > ROUT_BALANCE_ERROR_THRESH` 告警
  （`rout_basin_run.c:180` 附近）是 log_warn 不是 log_err，且 leakage 量级
  可能不同——**是否同改由你判断**，改与不改都请在 commit message 里说明理由。
- 顺手改进（可选但建议）：`log_err` 的 `%.4f` 对小误差打印成 `-0.0000`
  毫无信息量，把误差项格式改为 `%.6e`。

## 3. 约束

- **基线**：`wur-wsg/VIC` 分支 `fix-surf-eb-errorprint-canoplayerbnd`
  当前 HEAD = `1b0597b9`（Anunna 仓库
  `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`，该分支已 push）。
  在其上加 commit，push 后按 ADR-0003 用新 SHA 在 Snellius 部署：
  `bash /projects/0/prjs2087/vic/scripts/build_vic.sh <新sha>`（clean tree，
  fingerprint 自动生成）。**不要就地改 `/projects/0/prjs2087/vic/code/` 下的树。**
- 只动这一个检查（两个文件）+ 可选的打印格式。**不改物理、不改卷积、
  不动其他插件。**
- commit message 风格参照 `1b0597b9`（讲清 what/why/为何不改结果），结尾
  `Co-Authored-By` 按仓库惯例。

## 4. 验收标准

1. **数值不变性（关键）**：该检查是纯诊断，修复不得改变任何计算结果。
   证明方式：用新二进制重跑 E6-FILE 一个月 smoke（配置
   `/projects/0/prjs2087/vic/simulations/e6/global_smoke.txt`，输出目录换新
   路径），输出与 job 25967447 的
   `/scratch-shared/sliu/e6/result_smoke/e6_smoke.1979-01.nc` **bitwise 一致**
   （所有变量 maxdiff = 0）。~190 SBU，38 分钟。
2. **修复生效**：说明（或演示）原 E5c 触发点在新逻辑下通过：
   残差 <5e-5、通量 1.6e5 → 相对 ~3e-10 ≪ 判据 `1e-6 + 1e-10×1.6e5 ≈ 1e-5+`。
   （完整 E5c 五年重跑由模拟侧负责，不在本任务内。）
3. 两个文件的修改一致；`grep -rn ROUT_BALANCE` 输出附在交付里。
4. 构建 fingerprint（sha256、clean tree）与新 SHA 报告出来。

## 5. 交付

1. 新 commit（push 到 `wur-wsg/VIC` 的 `fix-surf-eb-errorprint-canoplayerbnd`
   分支）
2. Snellius 上按新 SHA 构建的树 + fingerprint
3. 验收证据（§4 的 1/2/3/4）
4. `vic_infra/runs/2026-08.md` 加 build 行（有 SHA 才算记录）

## 6. 不要做的事

- 不要简单把绝对阈值放大（如改成 1e-3）——那会同时钝化小通量格点的检查，
  相对+绝对双容差才是对的度量。
- 不要删掉这个检查。它抓真 bug 的价值在 routing 里是实打实的，错的只是度量。
- 不要动 `1b0597b9` 已有的 CanopLayerBnd 修复。
- 不要重跑/占用正在运行的作业（E5b job 25966863 可能仍在写 state）。
