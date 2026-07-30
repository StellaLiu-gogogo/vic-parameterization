# Routing流域约束上尺度设计

> 状态：2026-07-30已完成官方数据下载、选择性解压和属性/全局下游引用审计；下一步为30″栅格化、重点流域pilot和全球候选。

## 1. 为什么需要流域约束

现有30″最大ACC锚点路线已证明DIR/ACC对齐、D8编码、纬度方向和路径追踪均正确，但5′结果仍包含较多自连接。诊断显示大部分位于海岸附近，其余集中于内流与干旱盆地。下一版不应把所有自连接统一“修复”为出流，而应区分：

- 合法海岸出口；
- 合法内流终点；
- 合法湖泊终点；
- 数据边界或掩膜造成的终点；
- 与流域拓扑矛盾、需要换锚点的未解释终点。

## 2. 本地数据盘点

只读搜索范围：

- `/lustre/nobackup/WUR/ESG/liu297`
- `/lustre/backup/WUR/ESG/marin052`
- `/lustre/backup/WUR/ESG/dropp001`

按 `hydrobasin/hybas/hydrolake/hylak/endorheic` 文件名检索，没有找到可确认版本的 HydroBASINS、HydroLAKES 或独立 endorheic 数据。因此没有复用来源不明的本地副本，随后从官方端点下载了固定版本。

可复用的已有数据是 HydroSHEDS 30″ DIR、ACC、DEM、VIC 5′ active mask和已经生成的sink诊断；这些数据不能替代流域多边形及其下游拓扑。

## 3. 官方数据需求

建议使用同一 HydroSHEDS 产品族的数据，避免海岸线和河网来源不一致：

- HydroBASINS standard，版本1c；
- level 12 子流域，并保留属性 `HYBAS_ID`、`NEXT_DOWN`、`ENDO`、`COAST`；
- 覆盖非洲、北极、亚洲、澳洲、欧洲、格陵兰、北美、南美和西伯利亚九个HydroBASINS区域；即使最终域排除格陵兰，也先保留全球原始拼接的一致性；
- HydroLAKES，版本1.0，保留永久湖泊ID和面积属性；
- 来源页面：HydroSHEDS官方网站的 HydroBASINS 与 HydroLAKES 产品页。

不在文档中猜测压缩包体量。下载前应先对官方URL做HEAD或读取下载清单中的 `Content-Length`，把九个HydroBASINS包和一个HydroLAKES包的精确总量写入manifest，再由主agent下载。预计它们远小于MODIS生产数据，但精确空间预算必须以服务器响应为准。

如果官方网站要求交互式许可或登录，用户只需完成许可；凭据不写入脚本或git。原始zip保留到以下检查通过后再决定是否清理：

1. checksum；
2. 版本、CRS和属性完整；
3. 九区无意外重叠/空洞；
4. `NEXT_DOWN`引用完整且无环；
5. rasterize结果与30″ DIR/ACC空间对齐。

## 4. 数据契约

### 4.1 HydroBASINS拓扑表

每个子流域一行：

| 字段 | 类型 | 规则 |
|---|---|---|
| `basin_id` | int64 | 正数且唯一，来自`HYBAS_ID` |
| `next_down` | int64 | 下游`HYBAS_ID`，海岸/终端为0 |
| `endorheic` | bool | 由官方`ENDO`语义转换并记录映射 |
| `coastal` | bool | 由官方`COAST`语义转换并记录映射 |

必须验证所有非零 `next_down` 均存在且图无环。不能要求相邻河段具有相同 `HYBAS_ID`：level 12子流域沿河向下会改变ID，合法性应由 `NEXT_DOWN` 判断。

### 4.2 30″对齐栅格

- `basin_id(fine_y,fine_x)`：int64，陆地像元映射到level 12子流域；
- `lake_id(fine_y,fine_x)`：int64，非湖泊为0；
- 与DIR/ACC完全相同的transform、shape、CRS和像元中心；
- 经度周期边界显式处理，纬度不周期；
- NoData不得隐式改成海岸或内流。

### 4.3 候选追踪表

对每个5′ active cell内所有“有效ACC + 非零合法D8”的30″像元追踪至首次跨越5′边界，至少记录：

- source/target 5′ cell；
- source/target basin ID；
- source lake ID；
- ACC、fine steps、trace status；
- target是否为VIC active；
- basin transition是否合法；
- 最终采用/拒绝原因。

## 5. 算法

1. 对每个5′ active cell收集有效30″候选，而不是先固定最大ACC像元。
2. 将所有候选沿原生D8追踪到第一个新5′ cell。
3. 候选只有同时满足以下条件才可作为普通出流：
   - 成功跨格；
   - 目标5′ cell为active；
   - target basin与source basin相同，或位于其 `NEXT_DOWN` 链上。
4. 合格候选按ACC降序选取；ACC相同用较短trace、再用稳定row-major顺序打破平局。
5. 如果没有合格出流，再判定原生终点：
   - 落在HydroLAKES：`lake`；
   - 所属basin为ENDO：`endorheic`；
   - basin为COAST或`NEXT_DOWN=0`：`coast`；
   - 否则为`unresolved`，不能自动写成合理outlet。
6. 对 `unresolved` 只输出诊断，不跨basin搜索、不自动连接最近河道。
7. 日期线连接仍使用周期经度，并保留此前验证的六条连接作为独立对照，而不是悄悄覆盖。

`NEXT_DOWN`允许的最大跳数应作为实验参数。初始值为1；只有在证明30″追踪跨过狭小level-12子流域或矢量栅格化边界造成漏跳时，才测试2，不应无限向下游放宽。

## 6. 验收门禁

- basin graph引用完整、无环；
- 30″ raster与DIR/ACC逐项空间一致；
- 所有普通链接都满足active target与拓扑约束；
- 所有self-link都有明确终点类别；
- `unresolved` 数量、空间分布以及与旧候选的差异有全球图和重点流域放大图；
- 海岸、三角洲、内流盆地和大湖分别抽样追踪；
- 日期线、南北边界和区域拼接边界单独统计；
- 与strict、官方5′和当前30″最大ACC候选三方对比；
- 通过VIC routing smoke后才允许成为最终候选。

## 7. 已实现与下一步

已实现：

- `src/vic_parameter/routing_basins.py`：拓扑校验、下游跳转判断、终点分类、受约束锚点选择；
- `tests/test_routing_basins.py`：同流域、合法下游、非法上游、inactive target、海岸、内流、湖泊和拓扑环的合成测试；
- `tools/inventory_routing_constraint_data.py`：只读本地数据盘点工具。
- `src/vic_parameter/routing_constraint_archive.py`：安全选择性解压、全局ID/字段/CRS审计，以及O(n)的`NEXT_DOWN`百万节点无环检查；
- `tools/prepare_routing_constraint_data.py`和对应Slurm脚本：只提取level 12和技术文档，拒绝覆盖且不删除archive；
- `tools/rasterize_routing_constraints_30s.py`和对应Slurm脚本：以现有DIR为唯一模板，直接流式栅格化为分块压缩GeoTIFF，统计覆盖、重叠、空洞、日期线边列和VIC active-domain覆盖。

已只读确认的30″栅格契约为：

- DIR与ACC：`16800 × 43200`；
- EPSG:4326；
- transform为西界-180°、北界84°、像元1/120°、行方向由北向南；
- 范围为经度-180至180°、纬度-56至84°；
- VIC 5′ mask为相同范围的`1680 × 4320`，坐标由南向北，恰好对应每格10×10个30″像元。

湖泊边缘存在尚未冻结的科学选择：

- `center`：仅像元中心位于湖泊多边形内时赋湖泊ID；
- `all_touched`：与湖泊多边形有任何接触的像元均赋ID。

前者更保守，后者能保留更多小湖但扩大湖泊覆盖。栅格化Slurm脚本要求提交者显式设置`ROUTING_LAKE_SEMANTICS`，当前没有替用户固定选择。两种语义都会写入manifest，不能混淆。

拿到官方数据后依次执行：

1. 建下载manifest、记录精确体量和checksum；
2. 验证矢量属性与版本；
3. 构建30″ basin/lake栅格及QA；
4. 在少量重点流域pilot；
5. 审核终点分类和 `max_downstream_hops`；
6. 再提交全球Slurm生产与对比。

在第4至5步产生证据前，不请求选择最终Routing，也不修改任何旧产物。

## 8. 官方下载入口核验（2026-07-30）

已从HydroSHEDS官方产品页核验下载入口，无需Earthdata式账户。直接下载代表接受
相应许可。固定清单见`configs/routing_constraints.yaml`。

- HydroBASINS standard v1c level 01–12九区直链遵循
  `hybas_{region}_lev01-12_v1c.zip`；
- 九区代码为`af/ar/as/au/eu/gr/na/sa/si`；
- HydroLAKES v1.0 polygon shapefile为
  `HydroLAKES_polys_v10_shp.zip`；
- HydroLAKES采用CC-BY 4.0；HydroBASINS沿用HydroSHEDS core许可；
- Africa包HEAD返回`549,296,874 bytes`，官方响应头SHA1为
  `70d84cdb9ae631b4ef18f813a6529049b79aed77`。

## 9. 官方数据生产验收（2026-07-30）

下载作业 `41790389` 已完成。九个HydroBASINS压缩包和一个HydroLAKES压缩包
共 `3,435,784,042 bytes`（约3.20 GiB），均通过ZIP完整性检查；实测size和
SHA1已固定到`configs/routing_constraints.yaml`，archive继续保留。

选择性解压与审计作业 `41790812` 已完成，只提取level-12 basin、HydroLAKES
polygon及其必要shapefile组件和技术文档。解压产物约2.8 GiB。结果为：

- HydroBASINS九区共1,034,083条记录，`HYBAS_ID`全局唯一；
- 所有非零`NEXT_DOWN`均能在九区全局找到，缺失引用为0；
- 终端分类：普通下游750,444、内流235,708、海岸或其他官方终端47,931；
- HydroLAKES共1,427,688条记录，`Hylak_id`全部唯一；
- 所有矢量为一致的WGS84地理坐标系；
- manifest为`manifests/verification/routing/constraints_41790812.json`。

该检查证明源数据的属性和跨区引用完整，但尚未证明图无环，也尚未证明栅格化
后与30″DIR/ACC完全对齐。二者仍是下一阶段的硬门禁。
