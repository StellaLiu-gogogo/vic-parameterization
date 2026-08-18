# Human-impact A3 crop静态参数源审计

> 审计日期：2026-08-12
> 状态：字段契约与Version-A数值已于2026-08-12获用户确认；
> 全球A3 crop static component已生产并通过QA；未组装VIC bundle。

## 1. 这一步在做什么

A2已经生成三类crop的逐月LAI、fcanopy和albedo。VIC还需要一组不随年变化的
crop参数，主要描述：

- 根在土壤中有多深、各根区占多少；
- 植被对风的阻力和零平面位移；
- 叶片表面阻力、辐射衰减及其他VIC vegetation-library常数。

Version A的原则仍是三类crop先使用同一组值，只让灌溉和paddy标志不同。

## 2. 权威源码要求

权威源码树：

`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`

审计时commit为`c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`，branch为
`modflow_coupled`。

Image driver直接读取：

- `overstory`：`vic_init.c:125`；
- `rarc`：`vic_init.c:135`；
- `rmin`：`vic_init.c:145`；
- `wind_h`：`vic_init.c:155`；
- `RGL`：`vic_init.c:165`；
- `rad_atten`：`vic_init.c:175`；
- `wind_atten`：`vic_init.c:202`；
- `trunk_ratio`：`vic_init.c:212`；
- `veg_rough`：`vic_init.c:254`；
- `displacement`：`vic_init.c:267`；
- `root_depth`：`vic_init.c:1201`；
- `root_fract`：`vic_init.c:1217`。

VIC对每个active非裸地tile要求root depth总和大于0（`vic_init.c:1240--1253`）。
root fraction不为1时会警告并强制归一（`vic_init.c:1255--1267`），因此产品端必须
先闭合，不应依赖运行时修正。

`CARBON=FALSE`的当前Version A不需要`Ctype`、`MaxCarboxRate`、`LUE`等carbon字段；
若以后开启CARBON，必须另立契约。

## 3. 候选来源审计

### 3.1 旧HumanImpact `04Landcover_param_expand`

结论：**拒绝，不可用于本次生产或验证。**

原因：

- `01update_vic_params_landcover.py:29--30`使用已被用户排除的
  `01oc_natural/03vic_input` parameter文件；
- `01update_vic_params_landcover.py:32--35`明确读取
  `/lustre/backup/WUR/ESG/marin052/parameters/temp/landuseCoverage_untimed.nc`；
- 该脚本将旧class 12重复到新crop classes（`01update...py:65--94`）；
- `05NN_veg_params.py`后续使用网格索引最近邻复制缺值，没有本次A1的
  大圆距离上限和完整provenance契约。

因此旧脚本只能说明历史上的操作，其值和结果不进入新生产线。

### 3.2 当前soil image-driver smoke candidate

结论：**拒绝作为crop静态参数来源。**

原因：文件history同时记录`nauta008` parameter路径与
`01oc_natural/03vic_input` non-soil template。这是混合lineage的soil smoke产品，
不是独立、已验收的crop vegetation-library来源。

### 3.3 当前`vic_coupled/VIC`仓库

结论：**可用于字段契约和运行检查，不能直接提供crop数值。**

仓库包含VIC vegetation-library文档和测试配置，但没有可直接用于全球5′的
crop static parameter产品。

## 4. 建议路线

### Option A：新建一个generic crop template（推荐）

- 从可引用的独立一手资料或正式数据库建立一组generic crop值；
- rainfed、irrigated non-paddy和irrigated paddy初版完全复制同一template；
- 先不为paddy改root、roughness或resistance，避免与management效应混合；
- 每个值记录来源、单位、转换公式和取值理由。

优点是lineage干净且符合Version A的归因目标。代价是需要一次独立资料审计和
VIC smoke验收。

### Option B：使用旧class-12 template

在当前项目来源约束下不可用。只有用户明确改变“不使用Marin文件/
`01oc_natural`源”的原则时才能重新讨论；本计划不推荐改变该原则。

### Option C：按crop group分别建立root/aerodynamic参数

这会把crop type生物物理差异引入Version A，不利于隔离irrigation/WATERUSE/paddy效应。
保留给未来Version B/WOFOST，当前不做。

## 5. 下一步

1. 对Option A进行独立一手来源调研，不读取Marin产品和旧结果数值。
2. 把各字段候选值、来源和物理含义用简单表格提交用户确认。
3. 独立决定static canopy的12个月是否使用已验收的2003--2022全时期气候态。
4. 只有上述两项决定后才生成A3 static crop产品和16-class bundle。

## 6. 独立候选值调研（尚未冻结）

### 6.1 VIC自身可支持的候选

VIC官方`VegLib.md`给出了corn和soy两个示例。它们的以下字段完全一致，
因此可作为Version A generic crop template的第一候选，但仍不等于已冻结：

| 字段 | 候选值 | 单位 | 依据 |
|---|---:|---|---|
| `overstory` | 0 | flag | crop无木本overstory |
| `rarc` | 25 | s m-1 | VIC官方corn/soy示例 |
| `rmin` | 220 | s m-1 | VIC官方corn/soy示例 |
| `wind_h` | 2 | m | VIC官方corn/soy示例 |
| `RGL` | 100 | W m-2 | VIC文档说明crop约为100 |
| `rad_atten` | 0.5 | fraction | VIC默认建议及示例 |
| `wind_atten` | 0.5 | fraction | VIC默认值及示例 |
| `trunk_ratio` | 0.2 | fraction | VIC默认值及示例；对non-overstory不应作物理解读 |

来源为权威源码树内的
`docs/Documentation/Drivers/Classic/VegLib.md`，不是Marin文件，也不是旧参数产品。

### 6.2 不能从上述示例直接冻结的字段

1. `veg_rough`与`displacement`：VIC建议分别用植被高度的`0.123`和
   `0.67`倍，但corn和soy示例采用不同且季节变化的高度。Version A是全球
   generic crop，不应未经选择就拿corn或soy代表全球。
2. `root_depth`与`root_fract`：VIC示例veg library不提供根区分层。作物文献表明
   crop间根深差异大，因此必须明确这是“统一generic假设”，而不是观测到的
   全球逐格点根系。

### 6.3 建议的确认单元

后续只需用户确认两个独立决定，不必逐字段选择：

1. 是否接受表6.1的8个VIC generic crop常数。
2. 从简单候选中选择一个统一crop height和一个generic root profile；选定后再由公式
   生成roughness/displacement并将root fraction闭合到1。

用户已确认表6.1与`H1 + R1`。冻结契约为
`configs/human_impact/version_a_crop_static_v1.yaml`。A3全球产品和QA完成前，
仍不得将本次数值决定误标为可运行16-class bundle。

## 7. 全球生产结果

- Slurm作业：`42017141`，`COMPLETED 0:0`；
- 耗时：`00:01:42`，MaxRSS `1456056 KiB`；
- 活动Candidate-L union crop格点：`1,122,622`；
- crop classes：`[12, 14, 15]`；
- QA：值、root fraction闭合、三tile identity全部通过；
- 产品：
  `work/human_impact/crop_static/HumanImpact_VersionA_A3_crop_static_v1.nc`；
- SHA-256：
  `89e3b154eb6791bd2edee1ea8bc17a364e0a4b940a48ef5387829aa24b4d3cb5`；
- 机器QA：
  `manifests/human_impact/crop_static/A3_crop_static_v1_QA.json`。

该产品仅是三类crop静态组件，不包含其仙13类、Cv/Nveg、soil、snowband或
static canopy，因此不能直接作为VIC parameter file运行。
