# Water-use parameter 文件（remote-withdrawal receiving network）源码需求与重构设计

> 日期：2026-08-14
> 权威源码：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> 权威 routing：`outputs/routing/v1.0.0_20260804/vic_global_5min_routing_v1.0.0_20260804.nc`
> 权威 decomposition：`outputs/decomposition/v1.0.0_20260808/…_groups256_….nc`
> 状态：设计待冻结（§6 的三个参数需用户确认），生成器与校验器可先行实现。

---

## 1. VIC 实际需要什么（逐行源码证据）

### 1.1 文件读取路径

| 步骤 | 源码 | 行为 |
|---|---|---|
| 维度 | `wu_start.c:48` | `NWURECEIVING = get_nc_dimension(…, "wu_receiving")` |
| domain 校验 | `wu_start.c:53` | `compare_ncdomain_with_global_domain` —— 网格必须与 domain 完全一致 |
| `Nreceiving` | `wu_alloc_free.c:92-96` | 以 **int** 读入 `wu_con[i].nreceiving` |
| `receiving_id` | `wu_init.c:75-76` | 以 **int** 读入，每个 active cell 一个 ID |
| `receiving` | `wu_init.c:83-107` | 逐层读入 `(wu_receiving, lat, lon)` |

### 1.2 语义（与变量名相反，已数值验证）

`wu_init.c:89-106`：

```c
if (ivar[i] > 0) {                       // 格点 i 的第 k 个条目
    for (j ...) if (ivar[i] == receiving_id[j]) {
        wu_con[j].receiving[n++] = i;    // 把 i 登记为 j 的服务对象
```

`wu_remote.c:163-165`：`iCell2 = wu_con[iCell].receiving[j]` —— `iCell` 出水，`iCell2` 用水。

> **结论（必须写进产品 metadata）**
>
> | 文件变量 | 真实含义 |
> |---|---|
> | `receiving[k][y][x]` | 格点 (y,x) 的第 k 个 **供水源格点** 的 ID（「我从谁取水」） |
> | `Nreceiving[y][x]` | 有多少格点 **从** (y,x) 取水（「我供给谁」的个数） |
> | `receiving_id[y][x]` | 该格点的全局 1-based 线性 ID |

数值验证（legacy 文件）：`ΣNreceiving = 3,484,272`，与「被列为供水源的次数」总和逐格点一致
（7,257,600 / 7,257,600 全等）。

### 1.3 供水物理

`wu_remote.c:205-236`：供水量 = 供水格点自身的 **路由 discharge**
（`rout_var[iCell].dt_discharge`，按 UH 长度累加，除以格点面积换成 mm）。
`wu_remote.c:440-470`：取水直接从供水格点的 `dt_discharge` 扣除。

> ⇒ **供水格点必须是有径流的河道格点**；remote withdrawal 的意义是让缺水格点
> 接入**别的**格点的河道水量（local withdrawal 已经能用自己的 discharge）。

### 1.4 硬约束（违反即 VIC 报错或静默丢链接）

| 编号 | 约束 | 源码 | 违反后果 |
|---|---|---|---|
| **C1** | 网格与 domain 完全一致 | `wu_start.c:53` | 启动报错 |
| **C2** | `wu_receiving` ≥ 每格点最大供水源数 | `wu_init.c:96-100` | `log_err` 中止 |
| **C3** | ID > 0 且能在**本 MPI rank 内**找到 | `wu_init.c:90-104` | 静默丢链接 + `log_warn`，`Nreceiving` 被覆盖 |
| **C4** | `Nreceiving[j]` == 被列为源的次数 | `wu_init.c:109-122` | 同上 |
| **C5** | 依赖图必须无环 | `wu_init.c:172-282` | `log_err("wu_set_routing_order made no progress")` 中止 |
| **C6** | `order(用水方) < order(供水方的下游)` | `wu_init.c:313-331` | `log_err` 中止 |
| **C7** | 无自环 | 同 C5 | 排序死锁 |
| **C8** | 链接不得跨 decomposition 分组 | `wu_init.c` 全部循环用 `local_domain` | 静默丢链接 |
| **C9** | `DECOMPOSITION != RANDOM` | `wu_get_global_param.c:93-97` | 启动报错 |

**C5 的精确形式**：`wu_set_routing_order` 要求格点 `i` 处理前，
(a) 所有 routing 上游已处理；(b) 所有**用水方**已处理。
即依赖边为 `upstream → cell` 与 `用水方 → 供水方`。
⇒ **供水方不得位于用水方的上游**；等价地，
**若供水方严格位于用水方的下游路径上，则 C5、C6、C7 自动满足**。

---

## 2. Legacy 文件的实测诊断（重构的依据）

对 `waterUseParameters_historic.nc` 的 3,484,272 条链接做全量拓扑分析：

| 指标 | 结果 |
|---|---|
| 自环 | 0 |
| 无效 ID | 0 |
| 重复 (用水方, 供水方) 对 | 0 |
| **Chebyshev 距离 = 1（紧邻）** | **3,484,270（99.99994%）** |
| 距离 > 1 | **仅 2 条**（1 条距离 3，1 条距离 14） |
| 供水方在用水方下游路径上（≤100 步） | **0 条** |
| 用水方在供水方下游路径上（≤100 步） | **0 条** |
| **两者互不在对方流路上（真正的跨水力联系链接）** | **3,484,272 条 = 100%** |
| 供水方严格低于用水方（VIC `elev`） | **100%**（且 dz>1 m 占 100.000%） |
| 跨 routing basin（新 routing 定义） | 348,929 条 = **10.0%** |
| 跨 **legacy** decomposition 分组 | **0 条（0.00%）** |
| 跨 **新** decomposition 分组 v1.0.0_20260808 | 347,652 条 = **10.0%** |
| `wu_receiving` 维度 | 67，实际仅 7 层非空，`Nreceiving` 最大值 6 |

### 诊断结论（修订）

1. **legacy 规则与 remote withdrawal 的设计初衷是一致的**：
   100% 的链接两端**互不在对方的流路上**，即刻意连接「没有直接河道水力联系」
   的格点，其中 10% 还跨了流域。这一点必须保留，不能改成「沿自身下游路径取水」
   （那等价于 local withdrawal 已有的能力）。
2. **Liu 的 decomposition 是与 receiving network 协同设计的**：
   legacy `deltaBasins_5min_global_major10_filedecomp.nc` 下跨分组链接为 **0 条**，
   说明 `deltaBasins` 刻意把被 receiving 链接连通的流域合并进同一分组。
   换成新 decomposition 后**10% 的链接会被 VIC 静默丢弃**（约束 C8）。
3. **但无环性没有保证**。legacy 依赖「供水方严格更低」这一高程势函数，
   而它要求 routing 也沿高程单调下降。实测：

   | routing | 下游更低 | 平坦 | **逆坡边** |
   |---|---|---|---|
   | 旧 WBT | 93.78% | 0.32% | **5.90%（127,447 条）**，最大抬升 819.8 m |
   | 新 v1.0.0_20260804 | 83.05% | 0.31% | **16.64%（351,021 条）**，最大抬升 1213.9 m |

   高程势函数因此**不成立**——这正是 legacy 需要
   `12clean_receiving_badlinks.py` / `_Cadj` / `_debad` 反复打补丁、
   以及源码里出现 `wu_set_routing_order stalled` 调试块的原因。
   在新 routing 上逆坡边比例翻了近三倍，**照搬旧规则极可能直接导致 VIC 排序死锁**。
4. delta→流域出口的长距离链接在最终文件中**几乎完全消失**（仅剩 2 条），
   远距离调水能力实际上不存在。

> **判定：规则的科学意图保留，实现必须重建**——
> 换用新 routing、换用可证明的势函数、并与 decomposition 协同生成。

---

## 3. 重构设计

### 3.1 目标语义（保持 remote withdrawal 的原始设计初衷）

> 缺水格点可以从**与它没有直接河道水力联系**的邻近格点取水
> ——相邻河谷、相邻流域的较大河道、或远距离调水的受水/供水关系。
> 这正是 remote withdrawal 相对 local withdrawal 的**唯一增量能力**：
> local withdrawal 已经能用本格点自己的 `dt_discharge`（`wu_run_local.c:140-153`），
> 所以「沿自身下游路径取水」不构成新增能力，不作为设计目标。

### 3.2 无环性：改用**可证明的势函数**，不再依赖高程

高程势函数已被实测否定（§2 诊断结论 3）。改用 routing 图自身的拓扑层级：

```
ford(c) = 0                                   （无上游的源头格点）
ford(c) = 1 + max{ ford(u) : u 是 c 的上游 }   （其余格点）
```

由定义，routing 边 `u → c` 必然满足 `ford(c) > ford(u)`（严格递增）。
取总序 `T(c) = (ford(c), receiving_id(c))` 作为字典序。

> **规则**：仅当 `T(用水方) < T(供水方)` 时才允许建立链接。
>
> 于是**所有依赖边（routing 上游边 + receiving 边）都严格增大 T**
> ⇒ 依赖图必为 DAG ⇒ 约束 C5、C6、C7 由构造保证，与高程无关，
> 也**不要求两端有任何河道联系**。

### 3.3 生成规则（方案 R1'：跨水力联系取水 + 拓扑势函数）

对每个 active 格点 `d`：

1. 在半径 `Rsearch` 格点的窗口内枚举 active 候选格点 `s`（日期线按周期处理）；
2. 逐条筛选：
   - `s ≠ d`，且 `s` 不在 `d` 的下游路径上、`d` 也不在 `s` 的下游路径上
     （保持「无直接水力联系」的语义；沿流路的取水交给 local withdrawal）；
   - **`T(s) > T(d)`**（无环保证，取代 legacy 的「低 1 m」）；
   - 上游累积面积 `acc(s) ≥ Amin × acc(d)`（供水方必须是明显更大的河道，
     否则登记再多也没有额外水量）；
   - 大圆距离 `≤ Dmax` km；
3. 候选按 `acc(s)` 降序、同 `acc` 时按距离升序排序，取前 `Kmax` 个。

### 3.4 decomposition 协同（新增，必须做）

约束 C8 要求链接两端同属一个 MPI 分组。实测新 decomposition 下
**10.0% 的 legacy 链接跨分组**，会被 VIC 静默丢弃。
Liu 当年正是为此专门生成了 `deltaBasins` 分组（跨分组 0 条）。

因此本产品必须与 decomposition **联合发布**：

1. 先生成 receiving network；
2. 构建「流域—流域」连通图（顶点 = `routing_basin`，边 = 存在跨流域链接）；
3. 对连通分量整体打包，再做负载均衡合并，生成
   `vic_global_5min_file_decomposition_wateruse_<version>.nc`；
4. 校验：跨分组链接数必须为 **0**；同时保持「无 routing 边跨分组」。

> 这会**新增一个 decomposition 版本**（不修改、不删除现有
> `outputs/decomposition/v1.0.0_20260808`，后者继续用于 natural run）。
> 用户已于 2026-08-14 批准。

#### 3.4.1 分组不可拆分 ⇒ ntasks 上限由最大分组决定

`rout_decomposition.c:345-357`：VIC 把分组按格点数降序排列，
贪心分配给当前负载最小的 rank，**一个分组永不拆分**。因此

```
max usable ntasks = active_cells / largest_group
                  = 2,188,551 / 69,678 = 31.4  →  32
```

这正是 routing decomposition 验收时得到 ntasks = 32 的机制来源。
最大分组就是最大的单个 routing basin（69,678 格 = 3.18%），不可再分。

#### 3.4.2 跨流域链接会发生渗流，必须加分组容量上限

把「被跨流域 receiving 链接连通的流域」无条件合并会引发渗流：
相邻流域沿分水岭必然到处相接，最终连成一个巨块。
用 legacy 链接投影到新 basin 定义做的最坏情形估计：

| | 分量数 | 最大分量 | max usable ntasks |
|---|---|---|---|
| 合并前（现行 256 分组） | — | 69,678（3.18%） | **31.4** |
| 无约束合并 | 24,318 | **1,289,773（58.93%）** | **1.7** |

> 该估计使用的是建立在**旧 WBT routing** 上的 legacy 链接、投影到**新** basin 定义，
> 因此是上界而非预测；新规则的 `Amin = 5` 会先滤掉大量分水岭两侧的小流域互连。
> 但无论如何，**合并必须带容量上限**，否则并行度会崩溃。

**做法**：union-find 合并，容量上限 `cap = ceil(active_cells / ntasks) = 68,392`。
跨流域链接按价值排序（供水方累积面积降序）逐条尝试合并，
任何会使分量超过 `cap` 的链接**予以丢弃**，并在 QA 中报告丢弃数与丢弃比例。
流域**内部**的链接不产生任何合并成本，全部保留。

#### 3.4.3 分组数应当减少而不是增加

`get_basins_decomposition()`（`rout_decomposition.c:210-300`）对
`ncells_active × Nbasin` 做三轮嵌套线性查找，其中**后两轮没有 break**。
成本 `O(ncells_active × Ngroups)`，与 ntasks 无关。

- 现行 256 分组：初始化实测 **3,332 s**（decomposition v1.0.0_20260808 README）。
- Liu 的 legacy `deltaBasins_..._filedecomp.nc`：**24,578 分组**，
  按同一比例外推初始化约为其 96 倍 —— 与 Marin 作业申请 `--time=10-00:00:00`
  相符，很可能是其运行极慢的主要原因之一。

因此 water-use decomposition 目标分组数取 **128**：
相对 256 把初始化成本减半，同时保持每 rank 约 4 个分组的装箱自由度。

### 3.5 备选方案（供对比，不作为主产品）

- **R0（legacy 复刻）**：相邻且低 >1 m。仅用于新旧对比 QA。
  在新 routing 上预计会产生大量环，必须记录其失败率作为反证。
- **R2（R1' + 流域出口/调水）**：为 Tessler 2015 delta 格点额外登记所属流域出口，
  恢复 README 第 7 步原意，补回缺失的远距离调水能力。
  出口的 `ford` 通常远大于 delta 格点 ⇒ 满足 `T(s) > T(d)`，安全。
  需先确定 delta 数据的正式来源与版本。

### 3.4 输出文件规格

```
vic_global_5min_wateruse_params_<version>.nc
dimensions:  lat=1680, lon=4320, wu_receiving=<实际最大值，不留空层>
variables:
  receiving_id (lat,lon)  int   = routing downstream_id（1-based），inactive = -1
  Nreceiving   (lat,lon)  int   = 被多少格点列为供水源，inactive = -1
  receiving    (wu_receiving,lat,lon) int = 供水源 ID，未用 = 0，inactive = -1
  pumping_capacity (lat,lon) float, units = "m3 day-1"（MODFLOW 用，见 decisions）
```

- 数据类型统一 **int**（VIC 用 `get_scatter_nc_field_int` 读取），
  不再像 legacy 那样存成 float32（float32 在 1.7e7 以内可精确表示整数，
  但存 int 更安全、更小、语义更清楚）。
- `long_name` 必须写清 §1.2 的真实方向语义，不再用误导性的 "Receiving cell ID"。
- 删除 legacy 的错误属性（`receiving_id:units="years AD"`、`wu_receiving:long_name="Dam class"`）。
- zlib 压缩 + 合理 chunking；预期体积从 1.9 GB 降到 **≪0.2 GB**。

### 3.5 必做校验（生成后自动执行，写入 QA summary）

1. `receiving_id` 与官方 routing `downstream_id` 逐格点相等。
2. 无自环、无重复对、无指向 inactive 格点。
3. `Nreceiving` 与实际被引用次数逐格点相等。
4. `wu_receiving` == 实际最大供水源数。
5. **依赖图无环**：用与 `wu_set_routing_order` 相同的规则做拓扑排序，
   必须能排完全部 active 格点（这是对 C5 的离线复现）。
6. **C6 复现**：对每条链接检查 `order(用水方) < order(供水方的下游)`。
7. **分组闭合**：每条链接的两端 `basin`（decomposition group）相同。
8. 距离分布、供水源累积面积比、每格点供水源数分布统计。
9. 与 legacy 文件的系统对比（链接数、距离分布、受影响格点）。

### 3.6 QA 图件

全球图：`Nreceiving`、每格点供水源数、remote-withdrawal 距离、
供水源累积面积比、source/receiver 分类图、新旧网络差异图。
区域放大：Indus、Ganges–Brahmaputra、North China Plain、Central Valley、
High Plains、Nile、Euphrates–Tigris、western Europe、Murray–Darling、
日期线附近、84°N 与 56°S 边界。

---

## 4. 与其他产品的接口

- 依赖：routing v1.0.0_20260804（`downstream`, `downstream_id`, `cell_dist`）、
  decomposition v1.0.0_20260808（`basin`, `routing_basin`）、官方 domain。
- **routing 一旦更换，本文件必须重新生成**（写入 manifest 的显式依赖）。
- `pumping_capacity` 与 receiving network 无科学耦合，仅共处一个文件；
  单位固定 `m3 day-1`，消费方为 MODFLOW。

---

## 5. 实施计划

1. `src/vic_parameter/water_use/receiving.py`：路径搜索 + 候选筛选 + 网络组装（纯 Python/numpy）。
2. `src/vic_parameter/water_use/receiving_qa.py`：§3.5 全部校验 + 统计。
3. `tools/build_wateruse_receiving_network.py`：CLI，读 YAML 配置。
4. `configs/water_use/receiving_network_r1.yaml`：参数与输入路径。
5. `tests/water_use/test_receiving.py`：小型人工网格的 index 约定、方向、无环、
   `Nreceiving` 一致性、跨分组、日期线单元测试。
6. 先在单流域（Indus）跑 pilot，QA 通过后再全球（Slurm）。

---

## 6. 需要用户确认的三个参数

| 参数 | 含义 | 建议值 | 理由 |
|---|---|---|---|
| `Rsearch` | 候选供水源的搜索半径（格点） | **3**（≈25 km） | legacy 只用 1（紧邻）；放宽到 3 才能真正接到邻近干流，同时控制候选规模 |
| `Dmax` | 最大取水距离 | **50 km** | 现实提水/输水工程的常见上限；超过此距离应视为调水工程单独建模 |
| `Amin` | `acc(供水方) / acc(用水方)` 下限 | **5** | 保证供水方是明显更大的河道；legacy 无此判据，导致大量无效链接 |
| `Kmax` | 每格点最多几个供水源 | **5** | legacy 实际最大 6；维度越小 VIC 初始化的 O(N²) 成本越低 |

另需确认：

- **是否接受新增一个 water-use 专用 decomposition 版本**（§3.4）。
  若不接受，则必须把 receiving 链接限制在同一 `routing_basin` 内，
  会损失约 10% 的跨流域链接（即牺牲一部分 remote withdrawal 的原始意图）。
- 是否采用 **R2**（为 delta 格点补回流域出口链接）？若采用，需先确定 delta 数据的
  正式来源与版本（legacy 用的是 `dropp001/Data/Primary/Tessler2015/global_map_2.5min.tiff`）。
- 是否同时生成 **R0（legacy 复刻）** 作为对比基线？（建议生成，仅用于 QA。）
