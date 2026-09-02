# 任务：修复 BASEFLOW 选项错配（ARNO 误读 Nijssen d1–d4）并重跑 F 轨 spin-up

> **✅ 已完成并被 v2 重跑吸收（2026-09-01）**：配置修复 + smoke（26061070,
> baseflow 0.207→161.1 mm/yr）+ F 轨重跑均按本任务书执行完毕;其后
> restart 雪区修复（`VIC-e083c9f3`）触发全自然线重跑,本修复以
> `BASEFLOW NIJSSEN2001` 配置形式并入 v2（两轨统一）,最终验收见
> `Natural_双轨spinup结果_v2_20260901.md`。本文档仅存档。

## 0. 一句话

双轨 spin-up 通量验收发现 **GWM=FALSE（F）轨 baseflow 全球仅 0.207 mm/yr**
（正常 ~10² mm/yr），负责人判定 **F 轨验收失败**。根因已定案（负责人指认 +
代码/文档/数值三方闭合）：**bundle v3 的 `Ds/Dsmax/Ws/c` 按设计存的是
Nijssen et al. (2001) 的 d1–d4（Nauta MPR 产出），但本项目所有配置写的是
`BASEFLOW ARNO`，把 d1–d4 直读为 ARNO 参数**。修复是配置侧一行:
`BASEFLOW NIJSSEN2001`。需要:改配置 → smoke 验证 baseflow 恢复 →
重跑 F 轨 3×10 年 → 重做收敛/跨轨/通量验收 → 归档与文档更新。
**bundle 不要动,G 轨与 41 年 GWM=TRUE 生产不要动。**

## 1. 已定案的证据链(不必重查,直接引用)

1. **参数语义**:`FAO_WISE与SoilGrids2_Cosby代表区比较阶段报告.md` 明载
   "`Ds/Dsmax/Ws/c` 均为历史 NIJSSEN2001 兼容字段,在 GWM=TRUE 时不参与
   运行时 baseflow 计算"。bundle 实测:Ws(=d3)10–99.6 mm(与第三层
   100 mm 储水量构造自洽,units ",mm"),Dsmax(=d2)units "mm-2 day-1",
   均为 Nijssen 形式痕迹,非损坏。
2. **代码机制**:`VIC/vic/drivers/shared_image/src/vic_init.c:846-860`
   (SHA `f2f2dbde`)在 `BASEFLOW NIJSSEN2001` 时把 d1–d4 转换为 ARNO:
   `Dsmax_arno = d2·(max_moist₃−d3)^d4 + d1·max_moist₃`,`Ws_arno = d3/max_moist₃`。
   代入 bundle 均值 → Dsmax≈74 mm/day、Ws≈0.48,完全健康。
3. **误读的定量后果**:`BASEFLOW ARNO` 下线性项 `Dsmax·Ds/Ws` 被 d3=48
   (误当分数)÷100,非线性项(要求 rel_moist>48)永不触发;理论反算
   0.21 mm/yr 与实测 0.207 mm/yr 精确吻合。
4. **正确用法的先例**:老生产线配置
   `/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp126_humanimpacted/03Config/vic_config.txt`
   第 19 行即 `BASEFLOW NIJSSEN2001`。
5. **误配的范围**:`/projects/0/prjs2087/vic/simulations/` 下 E1→E5、
   spin-up、H 线各 gate 的配置全部写 `BASEFLOW ARNO`(有的注明 "# default")。
6. **G 轨无关**:`runoff_GWM()`(`vic_run/src/runoff.c:446`)不使用这四个
   参数(其局部 `Dsmax` 赋值后从未读取,死代码),故 `cycle3g_state` 与
   GWM=TRUE 生产不受 BASEFLOW 取值影响。
7. 症状与验收图:F 轨 R 300.4 ≈ G 轨 R 159.1 + recharge 161.0 mm/yr
   (深层排水改道);图与统计在 Snellius
   `/scratch-shared/sliu/spinup/accept_plots/`(`accept_summary.md`)。

## 2. 要做什么

### 2.1 配置修复

- `simulations/spinup/global_cycle{1..3}.txt`:`BASEFLOW ARNO` →
  `BASEFLOW NIJSSEN2001`(新配置文件或就地改,按 simulations 目录现行
  惯例;写全所有选项的惯例照旧)。
- `simulations/prod/global_p{1..4}.txt` 同改——虽然 GWM=TRUE 下不参与
  计算(死参数),但留着错误值是下一个人的陷阱;改动需注明"对 GWM=TRUE
  结果无影响"。
- **防复发**:向负责人建议一条落库惯例——bundle 侧在 nc 全局属性写明
  `baseflow_formulation = "NIJSSEN2001 d1-d4 stored as Ds/Dsmax/Ws/c"`,
  配置模板中 BASEFLOW 行注释指向该属性(bundle 属性的添加走参数侧,
  本任务只提建议,不改 bundle)。

### 2.2 smoke(重跑前的 gate)

- spin-up cycle1 配置 + NIJSSEN2001,全球 1979 年 1–12 月(~200 SBU,
  参照 gwm-smoke 规模)。
- 通过线:0 ERROR;`OUT_BASEFLOW` 全球面积加权年化在 ~10¹–10² mm/yr
  且空间分布合理(湿区高、干区低);OUT_RUNOFF 相应下降;水量预算残差
  <0.05% of P。可与 marin052 老生产线的 baseflow 气候态做量级对照
  (同为 Nijssen 参数族,不追求逐格一致)。

### 2.3 F 轨重跑(smoke 过后)

- 完全复用现有 Slurm 依赖链(`run_spinup.slurm` + `conv.slurm` +
  `scripts/spinup_converge.py`,参考日志行 `20260823-snel-spinup-c2c3`
  的一次提交做法):1979–1988 循环 3 轮,冷启动,`STATE_COMPRESS 2`,
  ~9.5k SBU。
- 收敛判据照旧:逐层土壤水/节点温衰减比(参考 ~0.5)、SWE 用 p99、
  分流域防正负相消。**注意:baseflow 修复后 F 轨平衡态会比旧 F 轨干**
  (排水通了),旧 F 轨的收敛参考值仅供量级对照。
- 通量验收:复用 `/scratch-shared/sliu/spinup/spinup_accept_plots.py`
  (改 F 路径与输出目录;`means_cache.npz` 是旧均值,务必换缓存路径)。
  验收线:baseflow 量级恢复 + EE A 线(mean<0.5, p99<5 W/m²)+
  预算残差 <0.05% of P。
- 跨轨对比重算(`spinup_compare_tracks.py` 新 c3↔c3g),更新"GWM 开/关
  平衡态差异"的量化(旧数字已降级为参考;预期新差异小于旧的 61/24 mm,
  因为旧 F 偏湿的一部分就是本 bug 造成的)。

### 2.4 归档与文档(验收过后)

- 新末态 + 收敛 json 促升 archive 新目录(如 `spinup_ftrack_v2/`,md5);
  旧 `spinup_dualtrack_10yr_v1/` 不动(F 侧留作取证对照)。
- 更新:`Natural_双轨spinup结果_20260826.md`(文首 banner 补重跑结果)、
  `Natural_生产准备计划_20260822.md` 清单第 5 项、`vic_infra/runs/2026-08.md`
  (表格行中文 + 英文叙述节)。

## 3. 边界与禁区

- **不动 bundle**(参数没错;全局属性建议只上报不执行)。
- **不动 G 轨产物**:`cycle*g_state`、归档 c3g;生产 p1–p4 只改 BASEFLOW
  一行并注明无影响。41 年 GWM=TRUE 生产不被本任务阻塞。
- **不改 VIC 源码**(`runoff_GWM` 的死变量 `Dsmax` 可顺带上报代码侧,
  不在本任务修)。
- 全部在 Snellius;决策点(报负责人):E1–E5/H 线历史 run 是否需要任何
  补跑(默认不补——闭合验收不受影响,仅分量拆分失真,已在日志声明)。

## 4. 参考材料

- 根因记录:`vic_global/vic_parameter/docs/Natural_双轨spinup结果_20260826.md`
  文首 banner;`vic_infra/runs/2026-08.md` 2026-08-26 两个叙述节
  (发现 + CORRECTION)
- 参数语义:`vic_global/vic_parameter/docs/FAO_WISE与SoilGrids2_Cosby代表区比较阶段报告.md`
  (NIJSSEN2001 兼容字段、第三层 100 mm 构造);Nijssen 原始数据溯源
  `Dropper_Nijssen原始soil文件来源追踪.md`
- 源码(只读):本地镜像 `vic_coupled/VIC/` @ `f2f2dbde`:
  `drivers/shared_image/src/vic_init.c:846-860`(转换)、
  `vic_run/src/runoff.c:290-330`(ARNO)、`:446`(runoff_GWM)
- 正确先例:marin052 config(§1.4 路径)
- spin-up 复现链:`/projects/0/prjs2087/vic/simulations/spinup/`
- 验收图脚本与旧结果:`/scratch-shared/sliu/spinup/accept_plots/`
