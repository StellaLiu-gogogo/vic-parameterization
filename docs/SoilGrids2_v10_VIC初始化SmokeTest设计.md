# SoilGrids2 v10 VIC 初始化 Smoke Test 设计

## 目的

验证 SoilGrids2-Cosby-residual v10 全局 soil 候选能被当前 VIC image driver 完整读取、完成 cold-start 初始化并运行一个模型日。该测试不是水文性能验证。

## 输入来源

| 项目 | 来源 | Smoke 中的处理 |
|---|---|---|
| Soil parameters | `vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10` | 唯一主动替换项 |
| Global template | `vic_coupled/Data/VIC/templates/global/vic_global_5min_natural_template.txt` | 复制后生成独立配置 |
| Domain | `vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc` | 保持当前 coupled 配置 |
| Meteorological forcing | WFDE5 v2.0；降水为 WFDE5 CRU+GPCC v2.0 | 使用 1979 年文件 |
| Routing parameters | `vic_global_5min_routing_param_strict_domain_nogl_python.nc` | 保持模板设置 |
| Decomposition | `deltaBasins_5min_global_major10_filedecomp.nc` | 保持模板设置 |
| Plugin discharge forcing | `glob_nat_poc_forcing_discharge_1979.nc` | 保持模板设置 |
| Vegetation、snow band 和其他非-soil参数 | 来自全局 v10 文件继承的现有 image-driver template | 不在 smoke 中单独修改 |

## 运行设置

- 时间：1979-01-01 至 1979-01-01
- `INIT_STATE FALSE`
- 禁用 `SAVE_STATE`、`STATENAME`、`STATEYEAR`、`STATEMONTH`、`STATEDAY`、`STATESEC` 和 `STATE_FORMAT`
- `BASEFLOW NIJSSEN2001`
- `GWM TRUE`
- 16 MPI ranks，320 GB RAM
- 结果写入按 Slurm job ID 隔离的新目录

`GWM TRUE` 时 VIC soil 文件中的 baseflow 四参数不会控制常规 VIC baseflow 通量，但保留当前 global template 的真实配置语义。

## VIC 版本证据

- 源码 checkout：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- 当前 HEAD：`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
- executable 内嵌版本：`VIC-WUR.3.0.0-17-g05da-dirty`
- 可定位 commit：`05da81d9772b91374a142300014a592e853c383c`
- executable 编译时间：2026-07-19 23:09:43

`05da81d9..c0350feb` 的变更限于 MODFLOW pumping、routing diagnostics 和 plugin 文件，没有修改 image-driver soil 读取或 `vic_init.c`。因此该 executable 可用于本次 soil 初始化验证；报告不得把 binary 错记为由当前 HEAD 编译。

## Fail-closed 通过标准

1. 配置生成成功且 checksum 存在。
2. 参数文件、VIC executable 和配置文件 checksum 被记录。
3. 不存在 active state input/output 设置。
4. VIC MPI 进程返回 0。
5. 不出现 soil 初始化、wilting/residual、NaN、维度、mask 或 NetCDF 读取错误。
6. 至少产生一个非空结果文件。
7. 所有结果文件生成 SHA-256 checksum。
8. 仅在以上条件全部满足后创建 `SMOKE_SUCCESS` 标志。

## 非目标

- 一天运行不能用于判断 runoff、baseflow、groundwater recharge 或 energy balance 的长期合理性。
- 本测试不比较流量观测，不替代后续 water/energy balance 和多年稳定性测试。
