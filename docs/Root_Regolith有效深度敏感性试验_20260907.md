# Root--Regolith 有效深度敏感性试验

> 日期：2026-09-07  
> 有效候选：`nauta_mpr_root_regolith_depth_sensitivity_5m_candidate_v2`  
> 状态：全球 build、fail-closed audit 和 VIC image-driver 一日 smoke 均通过。  
> 边界：敏感性试验，不代表正式参数，不允许覆盖 Nauta reproduction 或生产参数。

## 1. 目的与单因素设计

本试验检查 Nauta 第二层广泛达到 5 m 是否可由 root-zone 与可渗透物质厚度约束减少。
从已验收 Nauta v2 候选派生，只修改第二层 `depth`，并按原 storage porosity 同步更新
第二层 `max_moist` 和 `init_moist`。其余 MPR hydraulic、Nijssen baseflow、vegetation、
snow-band 和模板字段保持不变。

上部剖面指 VIC 第一、第二层合计厚度：

```text
upper_profile = max(0.6, min(Pelletier_material,
                             Stocker_root_if_available,
                             3.0))
layer2 = upper_profile - 0.3
```

第三层继续使用 Nauta 的 100 mm storage layer。地下水位 ensemble 只写入诊断文件，
不约束静态 depth，以避免与动态 MODFLOW 地下水边界重复表达。

## 2. 输入与缺测契约

- Pelletier 2016 `average_soil_and_sedimentary-deposit_thickness.tif`，30 arcsec；按发布
  厚度直接使用，不采用旧 VIC-WUR 脚本的 1.2/2.8 m 经验重编码。
- Stocker et al. 2023 `cwdx80_forcing.nc` 与 `zroot_cwdx80_forcing.nc`；官方 MD5 分别为
  `6a24f79d21de2d09f9f9f6324be3cab3` 和 `4e82810384230596b535f8c975bcdd29`。
- 本地全球 5′ groundwater ensemble WTD，仅作诊断。

首次 v1 build 暴露 Pelletier GeoTIFF nodata 声明与字节表示不一致：metadata 为 `-1`，
rasterio payload 为 `255`。v1 因而失效，audit/smoke 被取消并保留
`INVALIDATED_candidate_v1.md`。v2 同时把 `-1/255` 解为 nodata，并 fail closed 要求有限
值范围为 0--50 m。

正确解码后有 34,176 个 active cells 缺 Pelletier：33,365 个在 0.5°内使用最近有效值；
其余 811 个不跨远洋取 donor，而使用有 flag 的 3 m 非限制性 material fallback。

## 3. 全球结果

| 指标 | Nauta reproduction | Root--regolith sensitivity |
|---|---:|---:|
| 第二层最小值 | 0.30 m | 0.30 m |
| 第二层中位数 | 5.00 m | 0.72 m |
| 第二层平均值 | 4.41 m | 1.07 m |
| 第二层上端触顶比例 | 62.82% at >=4.999 m | 17.51% at >=2.699 m |
| 第二层最大值 | 5.00 m | 2.70 m |

相对 Nauta，第二层平均减少 3.34 m，中位差为 -3.78 m。控制来源计数：

- Stocker apparent root depth：510,430；
- Pelletier material thickness：573,301；
- 3 m model maximum：381,905；
- 0.6 m minimum upper profile：722,915。

最后一项占 active cells 的 33.03%，说明固定 0.3 m 第一层和 VIC 的第二层不薄于第一层
约束在浅根/浅土区成为主要结构控制。该候选消除了大范围 5 m plateau，但不能据此直接
判定更真实。

## 4. 工程验证

- build job `42641872`：`COMPLETED/0:0`；
- global audit job `42641873`：`COMPLETED/0:0`, `ok=true`，16 类 violation 全为 0，
  非目标模板字段无差异，最大 init-moist 闭合误差 `2.84e-14 mm`；
- VIC image-driver smoke job `42641874`：`COMPLETED/0:0`，16 MPI ranks，一日冷启动
  完成并生成 33,787,907-byte NetCDF、checksum 和 `SMOKE_SUCCESS`；
- 仓库测试：416 passed。

最终候选 SHA-256：
`51fe90637d428c1a04b3a1855f9a0d0a255b5340122dbd4f4d3456ce9f2af9b0`。

## 5. 交付位置

- 配置：`configs/soil/root_regolith_depth_sensitivity_5m_v1.yaml`
- 候选：`candidates/soil/nauta_mpr_root_regolith_depth_sensitivity_5m_candidate_v2/`
- 全字段诊断：`diagnostics/soil/root_regolith_depth_sensitivity_5m_v1/global_depth_diagnostic_v2.nc`
- 全球对比图：`figures/soil/root_regolith_depth_sensitivity_5m_v1/global_depth_comparison_v2.png`
- build/audit 报告：`manifests/soil/root_regolith_depth_sensitivity_5m_v1/`
- smoke：`diagnostics/soil/root_regolith_depth_sensitivity_5m_v1/vic_smoke/jobs/42641874/`

## 6. 下一步判断

该试验已经适合作为水文敏感性输入，但不是生产候选。进入长期模拟前，应比较至少三个
结构版本：当前 `top=0.3/min layer2=0.3`、允许更薄第二层的 VIC 代码/网格设计，以及
保持土层结构但直接用 root-zone storage capacity 约束 `max_moist`。否则无法区分结果
变化来自深度数据，还是来自 VIC 固定层厚约束。
