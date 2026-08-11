# SoilGrids2-Cosby-residual v10 正式验收

> 验收日期：2026-08-11
> 结论：通过 VIC image-driver soil 生产线验收。

## 验收对象

正式候选文件：

`candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc`

空间范围为 5 arc-minute、纬度约 -56 至 84 度、no-Greenland，并采用当前 VIC
canonical active mask。产品包含三层 soil 参数、来源标志、有效覆盖率、gap-fill
距离、有效深度和 baseflow provenance。

## 科学配置

- 主 predictor：SoilGrids 2.0 250 m 的 sand、silt、clay 和 bulk density。
- transfer function：连续 Cosby/Campbell 参数化。
- 缺口顺序：FAO/WISE 同格点、FAO/WISE 邻近、历史 Nijssen 同父格点、显式标记的
  climate-band island/coastal default；不混入 Nauta/MPR 值。
- soil depth：历史 Nijssen/VIC model-effective depth。第三层按 100 mm 饱和储水
  目标确定，不是 observation-based bedrock depth，保留为可调参数。
- residual moisture：由高吸力端持水曲线推导，不设为零，并强制满足 VIC 水分顺序。
- baseflow 文件字段按 `NIJSSEN2001` 语义记录；`GWM TRUE` 时传统 VIC baseflow
  参数不控制地下水通量，仅为兼容保留。

## 验收证据

全局 QA 报告：

`manifests/soil/soilgrids2_cosby_residual_image_driver_candidate_v10/global_qa_v2.json`

结果包括：

- `ok: true`；
- 2,188,551 个 active cells；
- active 范围主要 soil 变量无缺测；
- 无 inactive fill 污染、密度关系违规、土层厚度违规或水分顺序违规；
- `resid_moist < theta_wp < theta_cr <= theta_fc < porosity` 通过；
- NetCDF schema、无损压缩、shuffle、chunk、fill、原子写出和 checksum 通过。

VIC image-driver smoke test 使用当前 coupled VIC 可执行文件完成全球 cold-start、一个
模型日和 finalization，并生成 daily 输出与成功标志。该测试证明文件可读取和可初始化，
不代表完成水文性能校准。

Cartopy 验收包：

`figures/soil/soilgrids2_cosby_residual_candidate_v10_acceptance_v2`

共 38 张图，包括全球值、参考差异、直方图、纬向统计、来源、物理约束、有效覆盖率及
Amazon、Sahara/Sahel、Himalaya、Maritime Southeast Asia 和 Arctic islands 局部图。
未发现纬度翻转、日期线错位、海洋扩散或异常空白带。

## 对照产品身份

图包使用的参考文件是：

`/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc`

其 soil 字段来自 Nauta 的：

`/lustre/nobackup/WUR/ESG/nauta008/projects/vic-mpr/workdir/04_priori/042_params/vic/vic_params_priori_5m_global.nc`

因此正确名称是 **Nauta VIC-MPR 5′ prior assembled parameter, 2025-04**，不是通用
legacy soil，也不是 Dropper/Nijssen 0.5° 产品。

## `max_moist` 源码语义

当前实际源码：

- repository：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- branch：`modflow_coupled`
- commit：`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
- driver：image driver；classic 不在本工程范围内。

`vic/drivers/shared_image/src/vic_init.c` 读取每层 `depth`、`bulk_density` 和
`soil_density`，但不读取 NetCDF `max_moist`。初始化公式为：

```text
porosity = 1 - bulk_density / soil_density
max_moist = depth * porosity * 1000
```

`depth` 单位为 m，密度比无量纲，内部 `soil_con.max_moist` 单位为 mm。它随后用于
runoff、入渗、层间迁移、冻结土壤和状态初始化。

结论：NetCDF 中的 `max_moist` 不是当前 image-driver 必需输入，也不控制运行结果。
v10 文件保留它仅作为 QA 冗余诊断量，必须等于上述源码公式的结果。

Nauta 组装参考文件中的 `max_moist` 单位为 `m3/m3`，实际不能与内部 mm 储水量直接
相减。第一版 Cartopy 图包中的该直接差异面板从验收证据中排除；修订后的绘图代码从
参考 `depth` 和密度重建同量纲储水量。

## 最终判定和限制

该生产线已经满足正式组装使用条件。验收范围包括参数科学逻辑、全球完整性、物理约束、
空间 QA 和 VIC 初始化可运行性。以下结论不在本次验收范围内：

- 不声称它在流量、水量平衡或能量平衡上优于 MPR 或历史参数；
- 不把 model-effective soil depth 解释为观测土壤或基岩深度；
- 不把 gap-fill/default 来源解释为格点观测；
- 后续若改变 `BASEFLOW`、`GWM`、soil depth 或 transfer function，必须生成新版本并
  重新执行 QA 和 smoke test。
