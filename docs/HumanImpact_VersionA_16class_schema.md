# Human-impact Version A 16-class schema

> 依据当前 `vic_parameter` 内已验收契约、源码审计和现有产品整理。
>
> 这份 schema 的目的不是宣布“所有类都已经有完整物理参数”，而是冻结当前 Version A 的接口编号、分类职责和运行约束。

## 1. 总体原则

- 1--11 保持为自然 vegetation 轴的编号区间。
- 12--15 是 human-impact crop/management 相关编号。
- 16 必须是最后一个 class，并承担 barren / bare soil 语义。
- `veg_class` 是 VIC vegetation-library 的引用索引，NetCDF 里的编号必须与源码和 irrigation mapping 一致。
- `Nveg` 统计的是 `Cv > 0` 的非 bare vegetation tiles，不等于 `veg_class` 的总数。
- `Nbare=1`，因此 bare soil 通过额外的最后 tile 表示。

## 2. 当前 16-class 定义

| Class | Status | Meaning | Irrigation mapped | Crop mapped | Notes |
|---:|---|---|---|---|---|
| 1 | natural | evergreen needleleaf forest | no | no | unchanged natural vegetation |
| 2 | natural | evergreen broadleaf forest | no | no | unchanged natural vegetation |
| 3 | natural | deciduous needleleaf forest | no | no | unchanged natural vegetation |
| 4 | natural | deciduous broadleaf forest | no | no | unchanged natural vegetation |
| 5 | natural | mixed forest | no | no | unchanged natural vegetation |
| 6 | natural | closed shrubland | no | no | unchanged natural vegetation |
| 7 | natural | open shrubland | no | no | unchanged natural vegetation |
| 8 | natural | woody savanna | no | no | unchanged natural vegetation |
| 9 | natural | savanna | no | no | unchanged natural vegetation |
| 10 | natural | grassland | no | no | unchanged natural vegetation |
| 11 | reserved/empty in current product | permanent wetland slot, currently no effective coverage | no | no | current products keep this slot empty |
| 12 | human crop | rainfed crop | no | yes | management tile; no irrigation mapping |
| 13 | human non-crop | urban | no | no | kept as explicit low-vegetation/urban class |
| 14 | human crop | irrigated non-paddy crop | yes | yes | irrigation veg class 14 |
| 15 | human crop | irrigated paddy crop | yes | yes | irrigation veg class 15, paddy=1 |
| 16 | bare | barren / bare soil | no | no | must remain last |

## 3. Class semantics that matter for VIC

### 3.1 Natural axis

- Classes 1--10 are the natural vegetation classes that preserve the legacy VIC14 structure.
- Class 11 is treated as a reserved slot in current products because the current inventory and QA indicate no effective terrestrial coverage.

### 3.2 Human crop axis

- Class 12 is rainfed crop and must not be included in irrigation mapping.
- Class 14 is irrigated non-paddy crop.
- Class 15 is irrigated paddy crop.
- Classes 14 and 15 are the only irrigation-mapped vegetation classes in Version A.

### 3.3 Urban and barren

- Class 13 remains urban, not a crop class.
- Class 16 is barren and must be the final class because VIC treats the last `Nbare` classes as bare soil.

## 4. `Cv` / `Nveg` / bare handling

- `Cv` is allowed to be zero for any class.
- A class with `Cv=0` may still be present in the bundle if it is part of the union preallocation.
- `Nveg` counts non-bare active vegetation tiles only.
- The final sum over all active tiles must be 1 after initialization and land-use forcing.

## 5. What this schema does not claim

- It does not claim that class 11 already has a physical wetland parameter bundle.
- It does not claim that all crop classes have independent WOFOST parameters.
- It does not claim that class 13 has a finalized urban physics treatment.
- It does not claim that the current human-impact bundle is runnable end-to-end; the current status is still interface-locked, not fully assembled.

## 6. Canonical source references

- `docs/HumanImpact_VersionA_16class接口契约.md`
- `docs/HumanImpact_VersionA源码接口审计_阶段1.md`
- `docs/HumanImpact_VersionA_dynamic_landuse源码接口审计.md`
- `manifests/human_impact/version_a_16class_contract.json`
- `manifests/human_impact/version_a_dynamic_landuse_union_audit.json`
- `vic_coupled/VIC/vic/plugins/irrigation/src/irr_alloc_free.c`
- `vic_coupled/VIC/vic/drivers/shared_image/src/vic_init.c`
