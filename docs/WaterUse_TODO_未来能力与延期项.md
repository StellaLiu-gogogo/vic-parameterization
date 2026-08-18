# Water-use 生产线 TODO：未来能力与明确延期项

> 建立日期：2026-08-14
> 本文只登记「确认想做、但当前明确不做」的事项。任何一项开工前都必须先获得用户授权。

---

## TODO-1（用户已表态想要，当前暂缓）：让 VIC 支持时变 irrigation groundwater fraction

**状态**：`DEFERRED — 用户 2026-08-14 明确表示未来确实想要此能力，但暂时不做。`

**现状（源码证据）**

- irrigation 的 groundwater fraction 目前来自 `IRRIGATION_PARAMETERS` 文件中的
  **静态二维场**：
  `vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:144-156`
  （`get_scatter_nc_field_double(..., "groundwater_fraction", d2start, d2count, dvar)`，
  paddy tile 被强制设为 `0.0`）。
- `irr_use.c:86,104` 把该静态值写入 `wu_force[iCell][iSector].groundwater_frac`。
- `PLUGIN_FORCE_TYPE IRR_GROUNDWATER` 虽然在 `plugin_set_force_type.c:87` 有解析入口，
  但 `wu_force.c:66` 只读取 `WU_INPUT[k] == WU_FROM_FILE` 的 sector；
  而 `wu_get_global_param.c:150-152` 在 `IRRIGATION = TRUE` 时强制
  `WU_INPUT[WU_IRRIGATION] = WU_CALCULATE`。
  ⇒ **`IRR_GROUNDWATER` forcing 文件永远不会被读取。**

**实现该能力需要的最小源码改动（仅登记，不实施）**

1. 在 `irr_con_struct` 之外增加一个可选的年度/月度 irrigation gwfrac forcing 槽位，
   或允许 `WU_IRRIGATION` 在 `WU_CALCULATE` 模式下仍读取 `FORCING_IRR_GROUNDWATER`。
2. 修改 `wu_force.c` 的 sector 循环条件，使 groundwater/consumption 分支
   独立于 demand 分支的输入模式。
3. 修改 `wu_get_global_param.c:106-117` 的三文件联合校验，改为逐变量校验。
4. paddy 强制 0 的规则需重新确认是否仍适用于时变输入。
5. 需要配套 restart/state 一致性与 MPI broadcast 检查。

**当前替代方案**：irrigation gwfrac 仍作为 `IRRIGATION_PARAMETERS` 的静态场生产；
时间维度的 irrigation gwfrac 只作为 **diagnostic 产品**输出，不进入 VIC。

**当前必须做的清理**：新的 VIC config 中**不再写** `PLUGIN_FORCE_TYPE IRR_GROUNDWATER`
行，也不再生产 122 年 × 2 情景的 `irrigation_gwfrac_YYYY.nc` forcing 文件
（Marin 版本共约 122×2 个文件从未被读取）。

---

## TODO-2：独立 `ENERGY` sector

**状态**：`DEFERRED — 用户 2026-08-14 决定沿用 MAN = manufacturing + energy 合并。`

源码本身支持 5 个 sector（`wu_force.c:65-94`），`ENE_DEMAND / ENE_GROUNDWATER /
ENE_CONSUMPTION` 接口完整可用。WaterGAP2-2e 的 `pmanww` 与 `pelecww` 已可支撑拆分。
若将来需要区分火电冷却与制造业的季节性与 consumption fraction，可直接启用，
无需改源码。**要求：manufacturing 与 energy 的 sector-specific 中间产品必须保留。**

---

## TODO-3：`wu_set_receiving` 的 O(N²) 初始化性能

`wu_init.c:83-107` 对每个 receiving 层做一次
`for i in ncells_local: for j in ncells_local` 的线性查找，
复杂度 `O(NWURECEIVING × ncells_local²)`。
legacy 文件 `NWURECEIVING = 67`（实际只用 7 层）使该成本再放大约 10 倍。

短期缓解（本项目内可做，不改源码）：把 `wu_receiving` 维度压到实际最大值。
长期修复（需授权改源码）：把 `receiving_id → local index` 的查找换成哈希表或排序索引。

---

## TODO-4：`wateruse.h` 注释错误

`vic_coupled/VIC/vic/plugins/wateruse/include/wateruse.h:100-101`
中 `consumption_frac` 与 `groundwater_frac` 的 doxygen 注释互换。
纯注释问题，不影响数值。修复需授权改源码。
