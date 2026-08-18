# Human-impact Version A 16-class QA 清单

## 1. 使用方法

本清单把验收拆为三个顺序门禁。后一级只有在前一级通过后才可验收：

- **Gate I -- interface**：编号、维度、`Cv`、`Nveg`、allocation 和 mapping 正确。
- **Gate P -- parameter completeness**：所有可能激活的 tile 都有完整、有效物理参数。
- **Gate R -- runtime readiness**：各输入文件彼此一致，并通过 VIC 初始化和动态转换测试。

2026-08-18 更新：下述 2026-08-14 基线描述保留为历史记录。Option 1
现已完成 16-class bundle、年度 Cv、monthly veghist 和 bounded VIC 验证，是推荐的
Version A production line。Option 2 已完成 20 年文件级 QA 和 2018--2022 连续 VIC
试验，但因月界 crop/barren 状态迁移产生最大 `7.952e-3 mm` 水量残差，`R-04`
判定为 fail；因此只能标记为 sensitivity/experimental product，不能替代 Option 1。

原 2026-08-14 基线状态是 **Gate I 已有部分技术 QA 证据，但尚未验收；Gate P 和 Gate R 也未验收**。因此当时的 Cv16 / land-use forcing 只能称为 pre-interface candidate，不能称为可运行 parameter bundle。

2026-08-14 manifest 汇总审计结果为 `8 pass / 1 fail / 6 pending`：

- `I-04 fail`：当前配置引用的 legacy irrigation parameter 使用 `veg_class=[12,14]`，不是 Version A 要求的 `[14,15]`。
- `I-07/I-08/I-09/I-11/I-14/I-15 pending`：分别缺 inactive fill/mask 直接证据、`Nveg` 对 union 的直接验收、最终静态 allocation、raw-water 面积账、allocation 外正值检查和完整年度面积账本。
- 权威机器报告为 `manifests/human_impact/version_a_gate_i_evidence_20260814.json`。

## 2. Gate I：接口硬门禁

| ID | 必须检查 | 通过条件 |
|---|---|---|
| I-01 | class axis | `veg_class` 恰为 1--16，顺序无重复、无缺号 |
| I-02 | bare placement | `NVEGTYPES=16`、`Nbare=1`，class 16 是最后一类且语义为 barren/bare soil |
| I-03 | class semantics | 12=rainfed crop，13=urban，14=irrigated non-paddy，15=irrigated paddy；class 11 保留为空 |
| I-04 | irrigation mapping | irrigation `veg_class=[14,15]`，`paddy=[0,1]`，class 12 不得进入 irrigation mapping |
| I-05 | finite/range | canonical active cells 上所有 `Cv` finite 且 `0 <= Cv <= 1` |
| I-06 | closure | 每个 canonical active cell、每个 forcing year 的 16 类 `Cv` 和为 1，容差必须在产物 manifest 中声明 |
| I-07 | inactive mask | domain-inactive cells 使用约定的 `_FillValue`；不得混入 active-cell closure 统计 |
| I-08 | `Nveg` | `Nveg = count(Cv[class 1:15] > 0)`；class 16 不计入，且结果与静态 allocation 规则一致 |
| I-09 | union allocation | 任一年可能 `Cv>0` 的非 bare class 都在静态 parameter bundle 中预分配；不得仅按起始年分配 |
| I-10 | forcing dimensions | 每个 land-use forcing 文件的 `veg_class` 维度为 16，网格、坐标、calendar 和年份命名符合运行配置 |
| I-11 | open-water policy | raw LC_Type2 class 0 在 terrestrial normalization 前排除，不得映射为 vegetation class |
| I-12 | numerical-barren fallback | 作物分配前，无 terrestrial support 的 canonical active cell 为 class 16 `Cv=1`、classes 1--15 `Cv=0`、`Nveg=0`；有 Candidate-L 年度证据时作物可占用，剩余仍为 class 16 |
| I-13 | fallback provenance | 输出 `cv_barren_fallback_flag` 或等价字段，并报告逐年/静态 cell count、面积和 footprint |
| I-14 | annual transition | 对每对相邻年份报告新增/消失 tile、最大 `Cv` 变化和 union 外正值数；union 外正值必须为 0 |
| I-15 | mass/area accounting | crop、urban、natural、barren 及总 active area 的逐年汇总与生成阶段账本一致 |

Gate I 任何一项失败，均禁止进入 parameter assembly。

## 3. Gate P：参数完整性硬门禁

以下检查覆盖 union 中所有可能激活的 classes 1--15，以及 VIC 要求的 class 16 bare tile：

| ID | 必须检查 | 通过条件 |
|---|---|---|
| P-01 | roots | 非 bare allocated tiles 的 `root_depth` finite/nonnegative，`root_fract` finite/nonnegative 且逐 tile 和为 1 |
| P-02 | monthly canopy | `LAI`、`fcanopy`、`albedo` 在全部 allocated class-cell-month 上 finite；范围分别满足已锁定物理约束 |
| P-03 | aerodynamic fields | roughness、displacement 及 vegetation-library constants 对所有引用 class 存在且范围有效 |
| P-04 | parent-crop identity | classes 12、14、15 的初始 root、canopy、aerodynamic 和 library 参数完全相同，差异仅来自管理/灌溉路径 |
| P-05 | expanded crop footprint | v5 crop-from-numerical-barren union 上不再存在沿用旧 Candidate-L footprint 导致的缺值 |
| P-06 | class 16 coverage | numerical-barren fallback footprint 上 bare-soil所需静态和动态字段完整，并与批准的 fallback 常数一致 |
| P-07 | class 11 inactivity | class 11 `Cv` 全为 0；当前版本不得通过填入未经批准的 wetland 参数来掩盖缺口 |
| P-08 | urban treatment | class 13 的参数来源、物理解释和范围 QA 已记录；若尚未定稿，Gate P 保持失败 |
| P-09 | no unresolved values | active/allocated support 上 NaN、`_FillValue`、非法值和 unresolved provenance count 均为 0 |
| P-10 | provenance | 每个生成字段有来源、版本、生成脚本、输入 checksum 或不可变路径及 QA 产物引用 |

## 4. Gate R：运行就绪硬门禁

| ID | 必须检查 | 通过条件 |
|---|---|---|
| R-01 | cross-file identity | parameter、land-use、crop、irrigation 文件的 grid、class ID、mask 和配置完全一致 |
| R-02 | initialization smoke | VIC image driver 可用 16 类 parameter 初始化，无 class lookup、root fraction、维度或 allocation error |
| R-03 | land-use transition smoke | 至少覆盖 `0 -> positive`、`positive -> 0` 和 fallback/crop 转换，`lu_apply` 无未分配 class 错误 |
| R-04 | state conservation | 转换前后水、雪、土壤湿度/冰及相关状态迁移满足插件定义的守恒/容差诊断 |
| R-05 | irrigation branches | rainfed 无 irrigation mapping；classes 14/15 分别走 non-paddy/paddy 路径，withdrawal 与 demand 输出可解释 |
| R-06 | no-WOFOST baseline | Version A 非 WOFOST 配置完整运行；若启用 `WATERUSE`，crop-management 依赖仍必须满足 |
| R-07 | restart | 动态 `Cv` 年界前后 restart 连续，canopy water 不因初始化顺序被非物理清空 |
| R-08 | bounded regional run | 选取自然、rainfed、urban、两类 irrigated、numerical-barren 和年度转换样本完成短期区域运行 |
| R-09 | outputs QA | 能量/水量关键输出 finite，paddy/non-paddy 差异方向合理，无异常面积放大或 tile 重复计数 |
| R-10 | reproducibility | 运行配置、可执行版本、输入 manifest、日志和 QA 摘要归档，可从干净工作目录复现 |

## 5. 发布判定

- **Interface candidate**：仅 Gate I 全部通过。
- **Parameter candidate**：Gate I + Gate P 全部通过，但尚未完成运行验收。
- **Runnable Version A candidate**：Gate I + Gate P + Gate R 全部通过。
- 任一 hard check 为 `fail` 或 `pending` 时，不得使用更高一级名称。
- 当前 `version_a_16class_contract.json` 中列出的 blocked fields 必须逐项关闭后，才允许将 `complete_parameter_bundle` 改为 built/accepted。

机器可读检查定义：`manifests/human_impact/version_a_16class_qa_checklist.json`。

汇总审计命令由 `tools/audit_version_a_gate_i.py` 提供；它只读取现有 manifests，不修改生产 NetCDF。
