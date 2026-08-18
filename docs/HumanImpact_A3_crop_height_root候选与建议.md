# Human-impact A3 crop height与root候选与建议

> 日期：2026-08-12
> 状态：候选方案，未冻结，不是正式A3 bundle。

## 1. 为什么只剩这两项

VIC官方corn/soy示例已可为`rarc`、`rmin`、`RGL`等8个常数提供
一致候选。官方示例不能解决全球generic crop的：

- 高度，因为corn和soy高度不同；
- 根系，因为VIC vegetation library不包含root-zone数值。

Version A的目标是隔离irrigation、WATERUSE和paddy management效应，所以三个
management tiles仍必须使用同一组height和root。

## 2. Crop height选项

VIC文档给出：

`veg_rough = 0.123 * crop_height`

`displacement = 0.67 * crop_height`

### H1：固定1 m（推荐作为Version A基准）

- `crop_height = 1.0 m`；
- 12个月`veg_rough = 0.123 m`；
- 12个月`displacement = 0.67 m`。

理由：FAO-56给出的wheat和rice最大高度均为1 m，而field maize为2 m。
1 m是透明的generic折中，不假装能代表每种作物。

优点：简单、可追溯，不增加新的物候假设。
局限：休耕或收获后月份仍保留1 m aerodynamic height。LAI/fcanopy仍会限制实际
canopy效应，但height本身不随生长期变化。

### H2：按LAI建立月度高度

例如在0.05--1.5 m之间随LAI变化，然后计算roughness/displacement。

优点：表面上更符合生长季。
拒绝作为首版基准：项目目前没有LAI-to-height观测关系，会引入一个新的
人工科学定义。

### H3：直接使用VIC corn或soy示例高度曲线

拒绝作为全球generic crop基准：选corn或soy都会无证据地代表其他作物，
而且示例月份是特定北半球生长季，不适用于全球。

## 3. Root profile选项

VIC的`root_depth`是各root zone的厚度，其和是总根深；`root_fract`是每个
root zone的根比例。root zones不是soil layers，VIC会按两者的深度重叠计算
每个soil layer的根比例。

FAO列出的代表根深包括：rice 0.5 m、soybean 0.6 m、maize 0.9 m、wheat 1.0 m。
FAO同时给出一个通用垂向取水经验：根区从上到下的4个等厚区段分别取水
40%、30%、20%和10%。这是简化规则，不是全球观测地图。

### R1：1 m generic root，FAO垂向比例（推荐）

- `root_depth = [0.3, 0.7, 0.0] m`；
- `root_fract = [0.46, 0.54, 0.0]`。

`0.46/0.54`由FAO的`40/30/20/10`规则分段线性聚合而来：前0.3 m包含首个
0.25 m的40%及第二区段前0.05 m的6%；余下0.7 m为54%。

优点：总根深位于主要作物范围内，第一边界与项目0.3 m表层soil边界一致，
数值转换完全可重现。
局限：对rice偏深，对某些深根作物偏浅。

### R2：1 m generic root，50/50简化比例

- `root_depth = [0.3, 0.7, 0.0] m`；
- `root_fract = [0.5, 0.5, 0.0]`。

优点：与当前Natural Root-A形式一致，方便隔离land-cover split效应。
局限：50/50是项目级简化，对crop的独立资料支持弱于R1。

### R3：按paddy和non-paddy使用不同根深

例如paddy使用0.5 m，其他crop使用1.0 m。

拒绝作为Version A基准：这会使paddy tile同时改变management和root physics，破坏
“三tile植被参数相同”的归因设计。可以作为后续敏感性试验。

## 4. 组合建议

Version A基准建议使用`H1 + R1`：

- 高度1.0 m；
- roughness 0.123 m；
- displacement 0.67 m；
- 总根深1.0 m；
- 根区`[0.3, 0.7, 0.0] m`；
- 根比例`[0.46, 0.54, 0.0]`；
- rainfed、irrigated non-paddy、irrigated paddy完全相同。

这一组合不声称是全球每个crop的真实高度和根系；它是一个有外部资料
边界、转换透明、专门用于management-only归因的generic baseline。

## 5. 冻结后的生产门禁

1. 将选定值写入独立YAML contract和decision log。
2. 生成三crop classes静态参数，并校验逐格点三tile完全相同。
3. 验证`sum(root_fract)=1`、总根深、roughness/displacement公式和fill mask。
4. 仅在A3整体QA通过后组装16-class human-impact bundle。
5. R3或任何按management改root的产品必须另标sensitivity，不得替换基准。
