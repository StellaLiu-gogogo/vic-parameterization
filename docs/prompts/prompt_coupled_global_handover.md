# 任务：毛管上升参数做好之后，测试 FOC，通过则开始大规模生产

全球 VIC-WUR × MODFLOW 耦合的 **POC**（半耦合，只有 MODFLOW baseflow 回灌 VIC）
已在 Snellius 跑起来，输入与已验收的 41 年离线生产线、以及给初始水头的 `gv2p41`
稳态逐项对齐，重启已验证逐位一致。**你的任务在 POC 之后：**

1. 等负责人把**毛管上升相关参数**定好（他 2026-09-07 说「FOC 的参数我还需要进行一些调整」）；
2. **测试 FOC**（全耦合：多一条毛管上升回写 VIC 土壤状态的通路）；
3. 通过则**开始大规模生产**。

**先读** `docs/MODFLOW_耦合全球运行_状态与交接_20260913.md`：路径、每个输入的来历、
已验证的事实、踩过的八个坑都在里面，本任务书不重复。

## 1. FOC 与 POC 的差别，只有一条通路

```
POC：VIC → recharge/discharge → MODFLOW → RIV+DRN baseflow → VIC 的 discharge forcing
FOC：以上全部，外加
     MODFLOW 的 EVT 包（毛管上升） → get_cpr_array() → update_statefile()
                                    → 直接改写 VIC 状态文件的 STATE_SOIL_MOISTURE
```

代码位置：`VIC/vic/plugins/modflow/`
- `mf_run.py:251` — EVT 包只在 `if self.config.foc:` 下注册
- `config_module.py:592` — `get_cpr_param()`，**上面挂着 `# TODO: not yet generated`**
- `mf_run.py` `get_cpr_array()` — EVT 预算 m³/day → 乘月天数 ÷ 格面积 × 1000 → mm/month
- `vic_runner.py` `update_statefile()` — 把 `cpr_mm_month × Cv` 加到**第 3 层**土壤水，
  然后按 `max_moist[layer]` 查饱和，超出的部分**逐层往上溢**（3→2→1），写回状态文件

**切换只需把 `--coupling poc` 改成 `foc`**，启动脚本其余不动。

## 2. 开跑前必须解决的两件事（我已量化，你不用重测）

### 2.1 插件读的毛管文件，和存在的「updated」版不是同一个

```
config_module.py:72   'capillary': 'capillary_rise_oc.nc'          ← get_cpr_param 与 update_statefile 实际读的
config_module.py:52   vic_derived_param = 'capillary_rise_oc_updated.nc'  ← 存在，但 load_data() 从不打开
```

两者数值不同（domain 内中位）：

| 变量 | `capillary_rise_oc.nc` | `..._updated.nc` |
| --- | --- | --- |
| `cprate` 有值格 | 514,928（23.5%） | 1,920,307（87.7%），其中非零 531,773 |
| `cpdistinct` | 2.095 | 1.646 |
| `max_moist` 各层 | 170.6 / 2804.0 / 132.6 | 129.4 / 2098.7 / 100.0 |

（`cprate` 覆盖率差很大，但 `get_cpr_param` 会跳过 `rate == 0` 与 NaN，
所以实际 EVT 格数两者接近：514,928 对 531,773。差别主要在 `cpdistinct` 与 `max_moist`。）

### 2.2 `max_moist` 与正在用的土壤 bundle 对不上——**这是最要紧的一条**

`update_statefile` 用 `max_moist[layer]` 当饱和上限。正在用的 bundle 是
`natural_v1/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc`，
由 `depth × (1 − bulk_density/soil_density) × 1000` 推出的 max_moist 各层中位是
**[130.0, 720.5, 100.0] mm**。对比：

| 文件 | 层1 | 层2 | 层3 |
| --- | --- | --- | --- |
| `capillary_rise_oc.nc`（在用） | +40.5 mm，100% 格不同 | **+1798 mm**，100% 不同 | +32.6 mm，100% 不同 |
| `..._updated.nc` | −1.33 mm，78.6% 差 >1mm | **+1115 mm**，100% 不同 | **+0.01 mm，0 格差 >1mm** |

读法：**updated 版的第 1、3 层与 bundle 基本一致（第 3 层逐格一致），第 2 层两版都差 1100–1800 mm。**
毛管水正是加在**第 3 层**、溢出先进**第 2 层**，所以：

- 第 3 层的上限用 updated 版是对的；
- **第 2 层的上限偏高 1000 mm 以上，意味着溢出的水会被第 2 层「吸收」而不是继续往上溢，
  并可能把第 2 层填到 VIC 自己认为装不下的程度。** 这是往 VIC 状态里注入它的物理不接受的水。

**我的假设（未验证，交给你）**：第 2 层差异来自 `depth` 在新旧土壤 bundle 之间变了。
验证方法：从 bundle 逐层算 `depth × 孔隙度 × 1000`，与毛管文件的 `max_moist` 逐层比，
看差异是否可由 `depth` 之比解释。若成立，正确做法是**由正在用的 bundle 重新生成
`max_moist`**，而不是继续用任何一个旧文件。

这与之前 `z0_floodplain` 那次是同一类问题：稳态/生产线换了新产品，耦合插件还读着旧的。
那次漏掉导致一次跑了 14 h / 8 个月的作废。

## 3. 建议做法

1. **先确认负责人的毛管参数已定版**，以及它是哪个文件、哪些变量。别自己猜。
2. **按 §2.2 解决 `max_moist`**。产物写成新文件（后缀 `_v2` 之类），
   通过 `VIC_MF_CAPILLARY_FILE` 环境变量挂接——**不要改插件源码**，
   插件的 `mf_static_file()` 支持按 key 覆盖（`capillary` → `VIC_MF_CAPILLARY_FILE`）。
   写个 `build_coupled_capillary.py` 放 `scripts/modflow_steadystate/`，
   照 `build_coupled_surfaces_v2.py` 的样子：自带验证、写 `.qa.json`、失败非零退出。
3. **单月 FOC smoke**。`--coupling foc`，一个月，独立目录树（`CPL_SIM`）。**要盯**：
   - EVT 包真的注册了（MODFLOW listing 里有 EVT 收支项）
   - `cpr_mm_month` 的量级合理（几 mm/月，不是几百）
   - `update_statefile` 打印的饱和层信息；**状态文件被改写后仍能被下个月读入**
   - 水量平衡：EVT 抽走的水应当等于加进 VIC 土壤的水（这是 FOC 的守恒判据，POC 没有）
4. **重启验证要重做**。POC 的重启逐位一致不能推广到 FOC——FOC 会改写状态文件，
   重启读的是被改过的状态。照 POC 的做法：A 连续 3 个月，B 两个月后重启再跑第 3 个月，
   比对第 3 个月 18 个变量 + 水头。**这一步不过，分段生产不能开。**
5. **通过后才谈生产**。生产的年限、时段、是否 41 年，由负责人定，别自己扩。

## 4. 验收要看什么

- FOC smoke：§3.3 的四条，逐条给数字
- FOC 重启：逐位一致的比对表（18 个 VIC 变量 + `gwl`，最大绝对差）
- 毛管参数：新旧 `max_moist` 与 bundle 的三层对比表，说明为什么新的是对的
- 与 POC 的同期对比：FOC 多的那条通路改变了什么（土壤水、蒸发、discharge）
- 生产阶段：沿用 `accept_coupled_poc.py`，判据与 61 个月时的对照值见状态文档 §5.2

## 5. 会让你白跑一次的坑

**八个写在状态文档 §7**，不重复。FOC 特有的三条：

- **`get_cpr_param` 的 `# TODO: not yet generated` 不是装饰**。它读的三个变量
  （`cpsurface` / `cprate` / `cpdistinct`）在文件里都有值，所以**它不会报错，会安静地跑**——
  但值对不对是另一回事。跑之前先把这三个场画出来看一眼。
- **EVT 的单位换算已修**（commit `5515998e "Fix MODFLOW feedback time-unit conversions"`，
  是 `e083c9f3` 的祖先）：EVT 是 m³/day，**必须**乘月天数换成 mm/month；
  而 RIV 那条相反，**不能**乘月天数（VIC 要 m³/s，只除 86400）。
  **但 EVT 这条在 POC 下一次都没执行过**，所以那 61 个月不能算作对它的验证。
- **`update_statefile` 直接改写状态文件**。一旦写坏，重启会从坏状态继续。
  FOC 的每一步都要确认状态文件写后可读、大小正常（压缩后约 2.4 GB）。

## 6. 交付

1. `docs/MODFLOW_耦合FOC_验收_<日期>.md`（中文）：毛管参数的处理、smoke、重启验证、与 POC 的对比。
2. 新脚本放 `scripts/modflow_steadystate/`，带 header、可复用、不写死路径。
3. `vic_infra/runs/` 每个 Snellius 作业一行，**提交时就写**，带 commit SHA、job ID、实际 SBU。
4. 更新状态文档 `MODFLOW_耦合全球运行_状态与交接_20260913.md` 的 §6.2（FOC 待跑）。
5. 两个仓库都提交推送。**工作树上有其他 agent 并行提交：只 `git add` 自己的路径，
   不要 `git add -A`；提交后立刻 `git log` 确认没被别人的 commit 卷走**（发生过一次）。

## 7. 不要做的事

- **不改 VIC 或耦合插件源码**。耦合驱动在 `wur-wsg/VIC` 仓库里，按 ADR-0003 只能按 SHA 部署；
  确实需要改代码（比如 `get_cpr_param` 的逻辑），走代码侧 agent 与任务书，不要就地改。
- 不动 `vic_coupled/` 的原有输入文件（新文件用后缀，别覆盖）。
- 不删 `Simulation_rstA/` `Simulation_rstB/`（POC 重启验证的证据），
  不删 scratch 上的离线生产线结果。
- 不跑人类影响线；不自行决定生产的年限与时段。
- 正在跑的 POC 十年链（段 3/4/5，作业 26462704/26462705/26462707）**让它跑完**，
  不要为了腾节点取消它。
