# Human-impact synthetic-natural敏感性版说明

## 为什么生成该版本

Candidate-L以MODIS MCD12Q1 LC_Type2 cropland和MIRCA-OS v2种植面积约束共同
建立cropland master。部分格点被MODIS识别为cropland，但MIRCA在同格没有
rainfed或irrigated management support。主产品保留MODIS cropland证据，并将这部分
面积保守归入rainfed。

本敏感性版用于检验：模型结果是否对这些“MODIS有crop、MIRCA无management
support”格点敏感。它不是对历史自然植被的观测重建，也不是主产品。

## 为什么不能直接“恢复MODIS原始自然类”

来源审计表明，2003--2022所有目标格点的Candidate-L新增crop严格为零。
这些crop全部是MODIS原始raw class 12，不是Candidate-L从grassland或barren借用
面积所得。因此MODIS不包含该格点的“原始自然类”；任何自然化都是合成
counterfactual，不能称为观测恢复。

## 科学定义

- 仅处理主产品`rainfed_fallback_fraction > 0`的格点。
- 移除这些格点的VIC class 12 crop。
- VIC classes 1--11和14作为可接收的自然类；class 13 urban严格不变。
- 若本格已有自然面积，按本格自然类composition重分配crop面积。
- 若本格没有自然面积，使用同年最近有效自然composition，longitude周期距离。
- `synthetic_counterfactual_method=1`表示本地composition，`=2`表示最近邻composition。

## 用途与限制

本版本只能与主rainfed-fallback human-impact产品做配对敏感性实验，用于量化
runoff、ET、energy balance、irrigation demand等结果对争议cropland的依赖。禁止
将其当作历史natural baseline、遥感验证产品或替代主产品。主结论应来自主产品，
本版本只用于报告不确定性范围。

## 产品状态

2003--2022产品位于`outputs/human_impact/crop_split_v2_synthetic_natural`。移除面积
为8.33--20.00 Mha；绝大多数格点使用本地composition，最近邻fallback距离最大
仅数个5′网格。urban变化为零，Cv最大闭合误差不超过`2.38e-7`。
