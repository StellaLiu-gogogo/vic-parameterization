> 来源：原为 vic-coupled-workflow 仓库 `analysis/indus/10_global_offline/vicwur_gwm_true_offline_modflow_logic.md`（2026-07-15），
> 2026-09-16 迁入本仓库。内容是全球 VIC-WUR 与 offline MODFLOW 的通用逻辑，不限于 Indus；
> Indus 离线人类活动耦合脚本（vic-coupled-workflow `scripts/indus/offline/human_offline_coupling/`）基于这份笔记设计。

# VIC-WUR 在 `GWM==TRUE` 时的 demand 逻辑，以及 offline MODFLOW 数据生成流程

## 1. 目的

这份笔记基于以下两类材料整理：

1. `VIC` 源码，重点是
   - `VIC/vic/plugins/wateruse/src/*.c`
   - `VIC/vic/plugins/irrigation/src/*.c`
   - `VIC/docs/Overview/ModelOverview_vicwur.md`
2. offline MODFLOW 相关脚本，重点是
   - `/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp370_humanimpacted/mf_input/scripts/*.sh`
   - `/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp370_humanimpacted/99TMF6/scripts/*.py`

目标是回答三个问题：

1. `GWM==TRUE` 时，VIC-WUR 如何收集 surface water demand。
2. irrigation requirement 与其他 sectoral demand 有什么本质区别。
3. human-impacted VIC-WUR 结果如何经过后处理，生成 offline MODFLOW 所需的 `abstractions`、`recharge`、`discharge`，并驱动 MODFLOW 仿真。

## 2. 先给结论

### 2.1 `GWM==TRUE` 时最关键的变化

在 `VIC/vic/plugins/wateruse/src/wu_run.c` 的 `calculate_demand()` 中：

- 当 `options.GWM == false` 时，VIC-WUR 会用 `groundwater_frac` 把每个 sector 的 demand 预先拆成：
  - `demand_gw`
  - `demand_surf`
- 当 `options.GWM == true` 时，VIC-WUR **不再在模型内部把 demand 预分给 groundwater**：
  - `demand_gw = 0`
  - `demand_surf = total demand`

因此，在 `GWM==TRUE` 模式下：

- VIC-WUR 内部 water-use 模块把总需求先当成“非地下水已满足前的需求”来处理。
- VIC 输出中的 `OUT_DE_SURF_SECT` 在这个模式下，实质上更接近“待由地表水系统优先满足的总 sectoral demand”。
- groundwater demand 不是由 VIC 运行时直接抽取出来，而是在 **后处理** 阶段，根据 sectoral groundwater fraction、surface water shortage，以及 pumping capacity，再重建成 offline MODFLOW 需要的 `abstractions`。

### 2.2 irrigation 和其他 sector 的根本差别

区别不在于最终都有没有 `demand`，而在于 **demand 的来源**：

- irrigation：
  - demand 由 VIC 模型状态动态计算出来。
  - 计算基础是土壤湿度、`Wcr/Wfc`、root zone、paddy 标志、灌溉效率等。
  - 如果 `IRRIGATION=TRUE`，`wu_get_global_param.c` 会把 irrigation sector 设成 `WU_CALCULATE`，而不是从 forcing 文件直接读 demand。
- 其他 sector（至少 municipal/domestic、livestock、energy、manufacturing）：
  - demand、`groundwater_frac`、`consumption_frac` 都由 forcing 文件读入。
  - 在 `wu_force.c` 中按 sector 逐个加载。

进一步说：

- irrigation 的 `requirement` 是“作物/土壤状态驱动的需水量”。
- 其他 sector 的 demand 是“外部给定的人类用水需求 forcing”。

### 2.3 offline MODFLOW 用的 groundwater abstractions 不是直接来自 VIC 的 `OUT_WI_GW_SECT`

这一点非常重要。

在 `GWM==TRUE` 模式下，offline MODFLOW 使用的 `abstractions` 不是直接取 VIC 输出的 `OUT_WI_GW_SECT`，而是后处理脚本重新构造的：

`groundwater abstractions = sectoral groundwater demand + unmet surface water demand`

然后再按 pumping capacity 做 cap：

`capped abstractions = min(uncapped abstractions, pumpingCapacity)`

最后把这三个变量并成一个文件：

- `OUT_GWRECHARGE`
- `OUT_DISCHARGE`
- `abstractions`

即 `vic_output_fluxes*.nc`。

## 3. VIC-WUR 源码逻辑：`GWM==TRUE` 时 demand 是怎样被收集的

## 3.1 water-use demand 的总入口

`VIC/vic/plugins/wateruse/src/wu_run.c`

- `wu_run(iCell)` 先 `reset_wu(iCell)`
- 然后 `calculate_demand(iCell)`

这一步只负责把每个 sector 的 demand 装进 `wu_var`，还没有做资源可用量计算和实际 withdrawal。

## 3.2 `GWM==TRUE` 时 demand 的装载方式

`calculate_demand(iCell)` 的核心分支是：

- `GWM == false`
  - `demand_gw = demand * groundwater_frac`
  - `demand_surf = demand * (1 - groundwater_frac)`
- `GWM == true`
  - `demand_gw = 0`
  - `demand_surf = demand`

这意味着：

1. `groundwater_frac` 在 `GWM==TRUE` 的 VIC 运行时并没有直接用于 `demand_gw`。
2. 所有 sector 的原始需求都先被记入 `demand_surf`。
3. offline groundwater pumping 需要另行重建。

## 3.3 irrigation demand 是怎么来的

### 3.3.1 irrigation 不是外部 demand forcing

`VIC/vic/plugins/wateruse/src/wu_get_global_param.c`

如果 `IRRIGATION=TRUE`：

- irrigation sector 被设成 `WU_CALCULATE`
- 如果同时还提供了 irrigation 的 demand/gwfrac/consumption forcing，会报错

所以 irrigation sector 与其他 sector 的第一层差别就是：

- irrigation：模型内算
- 其他 sector：文件读

### 3.3.2 irrigation requirement 的计算

`VIC/vic/plugins/irrigation/src/irr_run.c`

`irr_run_requirement(iCell)` 中，灌溉需水由土壤状态决定：

- 非 paddy：
  - requirement 目标是把 root zone 补到 `field capacity (Wfc)`
- paddy：
  - 顶层土壤要保持饱和，使用单独的 ponding/saturation 逻辑

触发 demand 的条件不是“只要有 requirement 就灌”，而是：

- soil moisture 低于关键点 `Wcr`
- 并且 requirement > 0
- 并且满足 irrigation season offset 等条件

所以 irrigation module 里有两个相关量：

- `requirement`
  - 向 `Wfc` 或 paddy 饱和状态补足所需的水量
- `flag_req`
  - 是否在本 timestep 真正提出 irrigation demand

### 3.3.3 irrigation requirement 如何进入 water-use 模块

`VIC/vic/plugins/irrigation/src/irr_use.c` 的 `irr_set_demand(iCell)`：

- 汇总所有 irrigated veg/snow band 上 `flag_req == true` 的 requirement
- 计算：
  - `demand`
  - `groundwater`
  - `efficiency`
  - `consumed`
- 最后写入 `wu_force[iCell][WU_IRRIGATION]`：
  - `demand`
  - `consumption_frac = efficiency`
  - `groundwater_frac = groundwater`

这里要注意：

- irrigation 仍然会生成 `groundwater_frac`
- 但在 `GWM==TRUE` 时，这个 `groundwater_frac` **不会在 VIC 内部直接转换成 `demand_gw`**
- 它主要在后处理阶段被重新利用，用来重建 irrigation groundwater demand

## 3.4 其他 sector demand 是怎么来的

`VIC/vic/plugins/wateruse/src/wu_force.c`

对以下 sector，脚本直接从 forcing 读取：

- irrigation（仅当 `IRRIGATION=FALSE` 且提供 forcing 时）
- municipal
- livestock
- energy
- manufacturing

每个 sector 读取三类 forcing：

- `demand`
- `groundwater_frac`
- `consumption_frac`

因此其他 sector 的特征是：

- demand 来源于 forcing，不依赖 VIC 土壤湿度状态
- groundwater fraction 是外部先验比例，不是模型在线求解结果

## 3.5 `GWM==TRUE` 时 local/remote withdrawal 的意义

### 3.5.1 local water use

`VIC/vic/plugins/wateruse/src/wu_run_local.c`

`calculate_availability_local()` 中：

- 当 `GWM == false` 时，VIC 会计算可直接从第三层土壤抽取的 `available_gw`
- 当 `GWM == true` 时，这部分 groundwater availability 分支不执行
- surface water availability 仍照常由 routed discharge、EFR、local dam storage 计算

`calculate_hydrology_local()` 中：

- `withdrawn_gw > 0` 且 `GWM == false` 时，才会真的把第三层土壤水减掉
- `GWM == true` 时，这个 groundwater 抽取对 VIC 土壤状态的回写不会发生

### 3.5.2 remote water use

`VIC/vic/plugins/wateruse/src/wu_remote.c`

这里的关键改动是 `calculate_demand_remote()`：

- `GWM == false` 时，remote demand 用总未满足需求：
  - `demand_surf + demand_gw - withdrawn_surf - withdrawn_gw - withdrawn_dam - withdrawn_tremote`
- `GWM == true` 时，只考虑未满足的 **非地下水** 部分：
  - `demand_surf - withdrawn_surf - withdrawn_dam - withdrawn_tremote`

这非常符合 `GWM==TRUE` 的设计意图：

- VIC 内部继续尝试用 local surface water、dam、remote surface water 满足需求
- 但把 groundwater 从运行时供水系统中拿掉
- 留给后处理 / offline MODFLOW 再处理

## 3.6 输出变量在 `GWM==TRUE` 时应该怎么理解

`VIC/vic/plugins/wateruse/src/wu_output.c`

总量输出：

- `OUT_DEMAND = demand_gw + demand_surf`
- 但 `GWM==TRUE` 时 `demand_gw=0`，所以 `OUT_DEMAND` 实际等于总 sectoral demand

withdrawal 输出：

- `GWM==TRUE` 时 `OUT_WITHDRAWN` 只累计：
  - `withdrawn_surf`
  - `withdrawn_dam`
  - `withdrawn_tremote`
- 不包含 groundwater / nonrenewable withdrawal

因此在 `GWM==TRUE` 下：

- `OUT_DE_SURF_SECT` 不能机械理解成“真正的 surface-water-only demand”
- 它更像“在 VIC 运行时先交给 surface-water system 去满足的 sectoral demand”
- `OUT_WITHDRAWN` 反映的是 VIC 在线系统实际满足掉的那部分
- `OUT_DEMAND - OUT_WITHDRAWN` 就是后处理中定义 groundwater 补偿需求的关键 shortage 项

## 4. irrigation requirement 与其他 sectoral demand 的区别

## 4.1 来源不同

- irrigation requirement：
  - 来自 VIC 内部土壤湿度、root zone、作物状态、paddy 规则、灌溉效率
- 其他 sectoral demand：
  - 来自外部 forcing

## 4.2 时间变化机制不同

- irrigation：
  - 对天气、土壤含水量、作物阶段敏感
  - 强烈依赖模型状态
- 其他 sector：
  - 随 forcing 文件变化
  - 与 VIC 当前土壤状态没有直接反馈

## 4.3 在后处理中被转换成 groundwater demand 的方式不同

### irrigation

后处理脚本不是直接取 irrigation groundwater demand forcing，而是：

1. 从 VIC 输出取 irrigation 的 `OUT_DE_SURF_SECT`
2. 再乘以 irrigation 的 `gwfrac / (1 - gwfrac)` 比例
3. 重建 irrigation groundwater demand

这套逻辑依赖一个前提：

- 在 `GWM==TRUE` 时，VIC 内部把 irrigation 总 demand 放进了 `OUT_DE_SURF_SECT`

### domestic / industrial

后处理脚本直接做：

- `groundwater demand = external demand * external gwfrac`

所以它们不依赖 VIC 输出的 sectoral demand 字段来重建。

## 4.4 irrigation 的“consumption_frac”含义也更特殊

`irr_set_demand()` 里：

- `wu_force.consumption_frac = irrigation_efficiency`

这和一般直觉不完全一致，但从 VIC-WUR 文档和实现看，它的意思是：

- 总 irrigation demand 已经包含输配水损失和施用损失
- 未 consumed 的 irrigation withdrawal 不是直接回河道，而是留在 soil column

相比之下，非 irrigation sectors 的未 consumed 部分通常作为 return flow 回到 streamflow。

## 5. 从 human-impacted VIC-WUR 结果到 offline MODFLOW 输入：后处理链

## 5.1 总体流程

实际流程分成三段：

1. `mf_input/scripts/vic_processing.sh`
   - 从 VIC-WUR 输出生成
     - `vic_gwrecharge_meters_day_1979-2100.nc`
     - `vic_discharge_m3_s_1979-2100.nc`
     - `groundwaterAbstractions_m3_day_1979-2100_uncapped.nc`
     - 以及 capped 版本
     - 最终 `vic_output_fluxes.nc` / `vic_output_fluxes_uncapped.nc`
2. `mf_input/scripts/MODFLOWpreprocessing/modflow_preprocessing.sh`
   - 用 fixed pumping capacity 再生成 `vic_output_fluxes_fixed.nc`
3. `99TMF6/scripts/offline_transient_mf*.py`
   - 读取 `vic_output_fluxes*.nc`
   - 逐月运行 offline MODFLOW

另有：

- `mf_input/scripts/vic_processing_dynamicpumping.sh`
  - 对已经生成的 uncapped abstraction，再套用 dynamic pumping capacity，生成 `vic_output_fluxes.nc`

## 5.2 第一步：从 VIC 输出提取 recharge 和 discharge

`mf_input/scripts/vic_processing.sh`

### recharge

- 从原始 VIC 输出提取 `OUT_GWRECHARGE`
- 单位由 `mm/month` 转成 `m/day`
  - `divdpm`
  - `divc,1000`
- 重新设置 monthly time axis 和 reftime

输出：

- `mf_input/output/vic_gwrecharge_meters_day_1979-2100.nc`

### discharge

- 从原始 VIC 输出提取 `OUT_DISCHARGE`
- 保持 `m3/s`
- 同样重设 time axis / reftime

输出：

- `mf_input/output/vic_discharge_m3_s_1979-2100.nc`

## 5.3 第二步：重建 sectoral groundwater demand

### 5.3.1 irrigation groundwater demand

`vic_processing.sh` 的做法是：

1. 读取 irrigation groundwater fraction：
   - `forcing/wateruse/irrigation/gwfrac/*1979*`
2. 计算 irrigation surface water ratio：
   - `1 - gwfrac`
3. 计算 irrigation groundwater/surface-water ratio：
   - `gwfrac / (1 - gwfrac)`
4. 从 VIC 原始输出抽取 irrigation sector 的 `OUT_DE_SURF_SECT`
   - `sellevidx,5 -selvar,OUT_DE_SURF_SECT`
5. 用
   - `irrigation groundwater demand = irrigation surface-water demand * gw/surf ratio`
   重建 irrigation groundwater demand
6. 转成 `mm/day`
7. 去掉 `wu_class` 维

这里的核心逻辑是：

- 在 `GWM==TRUE` 下，irrigation 的总需求先落在 `OUT_DE_SURF_SECT`
- 后处理再依据原 irrigation gw fraction，把其中应归为 groundwater 的那部分倒算出来

### 5.3.2 domestic / industrial groundwater demand

脚本逐年处理：

- `domestic groundwater demand = domestic demand * domestic gwfrac`
- `industrial groundwater demand = industrial demand * industrial gwfrac`

然后把全年 12 个月拼成一年，再把 1979-2100 所有年份拼接。

### 5.3.3 关于 livestock / energy / manufacturing

这里必须严格按脚本说：

- VIC-WUR 源码支持的 water-use sectors 多于 3 个
- 但 `mf_input/scripts/vic_processing.sh` 实际只把
  - irrigation
  - domestic
  - industrial
  纳入 offline MODFLOW groundwater abstraction 的构造流程

我没有在这条脚本链中看到 livestock 或 energy 被并入最终 `groundwaterAbstractions_m3_day_1979-2100*.nc`。

因此文档只能得出：

- **脚本实现层面**，offline MODFLOW 的 groundwater abstractions 只明确使用了这 3 类来源。
- `industrial` 是否严格等同于 VIC-WUR 理论里的 `manufacturing`，脚本本身没有明确注释说明，我不在这里做额外推断。

## 5.4 第三步：把 unmet surface water demand 也转成 groundwater abstractions

`vic_processing.sh` 中：

1. 提取总 demand：
   - `OUT_DEMAND`
2. 提取总 withdrawn：
   - `OUT_WITHDRAWN`
3. 计算：
   - `unmetSurfaceWaterDemand = OUT_DEMAND - OUT_WITHDRAWN`
4. 转成 `mm/day`

这一步的物理含义是：

- VIC 在线系统已经满足掉的部分，是 local/remote surface water + dam withdrawal
- 剩下没满足的那部分，在 offline 假设里转成 groundwater abstraction demand

因此最终 uncapped groundwater abstraction 的构造公式是：

`GW abstractions_uncapped = sectoral GW demand + unmet surface water demand`

脚本随后把单位从 `mm/day` 转成 `m3/day`：

- `divc,1000`
- 再乘 `input/area.nc`

输出：

- `mf_input/output/groundwaterAbstractions_m3_day_1979-2100_uncapped.nc`

## 5.5 第四步：pumping capacity 限制

### fixed pumping

`mf_input/scripts/MODFLOWpreprocessing/modflow_preprocessing.sh`

使用：

- `/lustre/backup/WUR/ESG/marin052/pumpingCapacity/fixed/output/pumpingCapacity_1979-2100_ssp370.nc`

做：

- `min(uncapped abstractions, pumping capacity)`

得到：

- `groundwaterAbstractions_m3_day_1979-2100_fixed.nc`
- `vic_output_fluxes_fixed.nc`

### dynamic pumping

两条脚本都出现了 dynamic pumping：

- `mf_input/scripts/vic_processing_dynamicpumping.sh`
- `99TMF6/scripts/slurm_postprocessing_dynamicpumping.sh`

真正生成 MODFLOW 输入通量的是前者。

它使用：

- `/lustre/backup/WUR/ESG/marin052/pumpingCapacity/dynamic/output/pumpingCapacity_1979-2100_ssp370.nc`

同样做：

- `min(uncapped abstractions, pumping capacity)`

然后 merge 成：

- `mf_input/output/vic_output_fluxes.nc`

注意：

- dynamic pumping capacity 文件中的变量名是 `regional_pumping_limit`
- 单位是 `cubic meters per day`

## 5.6 第五步：生成 `vic_output_fluxes*.nc`

最终给 offline MODFLOW 的标准输入通量文件包含 3 个变量：

- `OUT_GWRECHARGE`，单位 `meters/day`
- `OUT_DISCHARGE`，单位 `m3/s`
- `abstractions`，单位 `m3/day`

例如：

- `mf_input/output/vic_output_fluxes.nc`
- `mf_input/output/vic_output_fluxes_uncapped.nc`
- `mf_input/output/vic_output_fluxes_fixed.nc`

其中 `vic_output_fluxes.nc` 当前 history 显示，是在 2026-05-22 由

- recharge file
- discharge file
- capped groundwater abstractions file

merge 得到的。

## 6. offline MODFLOW 脚本是怎样消费这些输入的

## 6.1 脚本族

`99TMF6/scripts/` 下主要有：

- `offline_transient_mf.py`
- `offline_transient_mf_uncapped.py`
- `offline_transient_mf_fixed.py`
- `offline_transient_mf_dynamicpumping.py`
- 若干 validation / WWF 变体

这些脚本主体结构几乎一样，差别主要在：

- workspace 输出目录
- `vic_output_path`

## 6.2 每个月读取哪些 VIC/MODFLOW forcing

以 `offline_transient_mf.py` 为例，每个 stress period（月）会读取：

- `OUT_GWRECHARGE`
  - 作为 MODFLOW `RCH`
- `abstractions`
  - 作为 MODFLOW `WEL`
- `OUT_DISCHARGE`
  - 与 bankfull discharge 一起构造 `RIV`

对应函数：

- `rch_input(rch_nat)`
- `wel_input(abs_rate)`
- `riv_input(qaverage, qbank)`

`wel_input()` 里非常直接：

- 对每个 land cell，如果 `abstractions > 0`
- 就生成 `[(0, i, j), -q]`
- 即第一层抽水井，负号表示 pumping

所以 offline MODFLOW 并不重新判断 sector，也不区分 irrigation / domestic / industrial。
它只接受一个已经后处理好的总 groundwater abstraction 栅格。

## 6.3 offline MODFLOW 的其他 package

脚本构建的 package 包括：

- `DIS`
- `NPF`
- `STO`
- `CHD`
- `WEL`
- `RCH`
- `RIV`
- `DRN`
- `OC`

并逐月输出：

- `gwl/gwl_YYYY-MM-DD.nc`
- `baseflow/baseflow_YYYY-MM-DD.nc`

## 7. `99TMF6/scripts` 里的 postprocessing 做了什么

`slurm_postprocessing.sh`、`slurm_postprocessing_fixed.sh`、`slurm_postprocessing_dynamicpumping.sh` 的逻辑基本一致：

1. 收集 monthly `gwl/*YYYY-MM*`
2. `cdo sellevel,1` 取 top head
3. 补时间轴后 `mergetime`
4. 应用 landmask，得到 `analysis/gwl_1979-2100.nc`
5. 截取 `2026-2100`
6. 与 natural run 的 `sustainable_head_370_aquifers.nc` 对比
7. 计算：
   - `headSustainability_ssp3_rcp70_2026-2100.nc`

这里要区分：

- 这些 `postprocessing` 脚本是 **分析 MODFLOW 结果**
- 不是生成 `vic_output_fluxes*.nc` 的前处理

换句话说：

- `mf_input/scripts/*.sh` 是“从 VIC 结果生成 MODFLOW forcing”
- `99TMF6/scripts/slurm_postprocessing*.sh` 是“从 MODFLOW 结果生成分析产品”

## 8. 一条完整的运行链

按脚本关系，可以把 offline 流程写成：

1. 运行 human-impacted VIC-WUR，得到原始 monthly 输出
   - `04Output/VIC-WUR_historic_ssp370_humanimpacted.1979-01.nc`
2. 运行 `mf_input/scripts/vic_processing.sh`
   - 生成 recharge、discharge、uncapped abstractions
3. 运行其中一个 pumping-capacity 处理脚本
   - fixed: `mf_input/scripts/MODFLOWpreprocessing/modflow_preprocessing.sh`
   - dynamic: `mf_input/scripts/vic_processing_dynamicpumping.sh`
4. 得到 `vic_output_fluxes*.nc`
5. 运行 `99TMF6/scripts/offline_transient_mf*.py`
   - 逐月进行 offline MODFLOW
6. 运行 `99TMF6/scripts/slurm_postprocessing*.sh`
   - 汇总 groundwater head
   - 生成 sustainability 分析结果

## 9. 这套逻辑里最容易误解的几点

### 9.1 `OUT_DE_SURF_SECT` 在 `GWM==TRUE` 下不是“纯地表水需求”

在源码实现里，它承接的是总 demand。
因此后处理用它去重建 irrigation groundwater demand，并不矛盾。

### 9.2 offline MODFLOW 的 pumping 不是 VIC 在线 groundwater withdrawal 的简单拷贝

offline pumping 来自：

- 外部 groundwater fraction 重建出的 sectoral groundwater demand
- 加上 VIC 没有满足的 surface water shortage

这是一个“需求侧重建”的过程，不是直接读取 `OUT_WI_GW_SECT`。

### 9.3 `99TMF6/scripts` 和 `mf_input/scripts` 分工不同

- `mf_input/scripts`：生成 MODFLOW forcing
- `99TMF6/scripts/offline_transient_mf*.py`：运行 MODFLOW
- `99TMF6/scripts/slurm_postprocessing*.sh`：分析 MODFLOW 输出

## 10. 基于当前浏览结果的明确结论与保留项

### 明确结论

1. `GWM==TRUE` 时，VIC-WUR 在运行时把 sector demand 全放入 `demand_surf`，而不是在模型内部分配到 `demand_gw`。
2. irrigation demand 是动态计算的，其他 sector demand 来自 forcing。
3. offline MODFLOW 的 `abstractions` 由后处理重建，而不是直接使用 VIC 在线 groundwater withdrawal。
4. 该后处理采用：
   - sectoral groundwater demand
   - 加上 unmet surface water demand
   - 再按 pumping capacity 截断
5. `offline_transient_mf*.py` 只消费最终合成的 `vic_output_fluxes*.nc`。

### 保留项

1. `industrial` 在脚本里是否严格对应 VIC-WUR 理论中的 `manufacturing`，脚本没有明说。
2. livestock / energy 为什么没有进入这条 offline groundwater abstraction 链，脚本没有给出解释；这里只能如实记录“未被纳入当前脚本实现”。

如果你希望，我下一步可以继续补两类内容：

1. 再做一份“按函数调用顺序”的简图版说明。
2. 继续追 `VIC/vic/plugins/modflow` 和你当前 `vic_coupled` 仓库里的 coupled runtime，补上 online coupled 与这里 offline 方案之间的对应关系。
