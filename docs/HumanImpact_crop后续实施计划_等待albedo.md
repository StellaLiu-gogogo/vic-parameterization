# Human-impact crop后续实施计划（等待albedo）

## 当前已完成

- MIRCA-OS v2官方数据完整升级与版本审计。
- 2003--2022 Candidate-L v2 cropland master。
- rainfed、irrigated non-paddy、irrigated paddy三类年度面积主产品。
- 无MIRCA support的MODIS crop归入rainfed，并保留fallback追踪变量。
- 2003--2022 synthetic-natural敏感性版及全球/重点区域QA图。

## 等待albedo期间可继续的工作

1. 锁定Version A三个crop vegetation tile的class ID、NetCDF维度、变量名、missing value和
   与VIC vegetation library的映射契约。
2. 从同一parent crop复制root fractions、root depths、roughness、displacement、minimum
   stomatal resistance等静态参数，保证三类仅management/paddy属性不同。
3. 建立三类Cv与总cropland/Candidate-L逐格、逐年闭合QA，包括fallback和synthetic
   sensitivity对照。
4. 定义主产品与敏感性产品的manifest、checksum、provenance和不可混用规则。
5. 准备IRRIGATION+WATERUSE的最小配置、输入检查脚本和小域smoke-test case，但不运行
   最终energy-balance验收。
6. WOFOST线仅保留接口与calendar/group设计，不进行生产分类或模型运行。

## 必须等待albedo后的工作

1. 对Candidate-L扩展footprint重做crop albedo gap filling，不沿用donor natural albedo。
2. 将parent crop的LAI、fcanopy、albedo同步复制到三个Version A tiles；初版不引入
   paddy专属canopy差异，以隔离management水文效应。
3. 生成完整human-impact vegetation parameter bundle，验证Cv、LAI、fcanopy、albedo、root和
   vegetation library的class顺序与footprint完全一致。
4. 运行VIC读取测试、单格水量/能量平衡、重点灌区短期smoke test、全球短期smoke test。
5. 对比主rainfed-fallback与synthetic-natural sensitivity，重点检查energy balance error、ET、
   runoff、soil moisture、irrigation withdrawal和paddy ponding。

## 暂不得做的事

- 不使用临时常数或natural donor albedo冒充正式crop albedo。
- 不在albedo完成前宣布human-impact bundle可用于正式VIC生产。
- 不将synthetic-natural敏感性版当作观测natural baseline。
- 不在Version A稳定前启动WOFOST生产运行。
