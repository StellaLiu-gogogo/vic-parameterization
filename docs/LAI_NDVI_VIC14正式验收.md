# LAI / NDVI VIC-14 正式验收

> 验收日期：2026-08-01
> 结论：LAI 与 NDVI 的 static 和 dynamic 产品正式通过当前阶段验收。

## 1. 最终分类和空间范围

产品继续使用 MCD12Q1 `LC_Type2`，并显式执行 Dropper 的 VIC-14 映射：

- raw class 0（水体）排除；
- raw class 1–11映射为 VIC class 1–11；
- raw class 12（cropland）与14（cropland/natural mosaic）合并为VIC class 12；
- raw class 13映射为VIC class 13（urban）；
- raw class 15映射为VIC class 14（barren）。

所有结果应用 `vic_global_5min_domain_nogl.nc` 的 `mask > 0`，固定范围为
−56°至84°、无Greenland。每个年度Cv先完成上述陆地类别映射，再保留
`Cv > 0.001` 的类别并逐格归一化。永久湿地class 11在LC_Type2源数据中为空，
因此保留空槽位但不伪造数值。

## 2. 正式产品

Dynamic产品均包含2003-01至2022-12共240个月，static产品为20年逐日历月
气候态，共12个月。空间维度为`lat=1680, lon=4320`，类别维度为14。

- `outputs/vegetation/final_vic14/lai_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`
- `outputs/vegetation/final_vic14/lai_VIC14_static_climatology_2003_2022_domain_nogl.nc`
- `outputs/vegetation/final_vic14/ndvi_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`
- `outputs/vegetation/final_vic14/ndvi_VIC14_static_climatology_2003_2022_domain_nogl.nc`

所有文件使用NetCDF4无损压缩：deflate level 4、shuffle和Fletcher32。

## 3. QA与缺测填补

最终规则为`strict-first / usable-fallback`。仅当strict观测缺失时才使用usable；
剩余缺测依次采用同格多年同月气候态、同植被类邻域和全球同类同月中位数。
LAI裸地使用显式物理规则。所有填补来源均保存在`gapfill_flag`中。

| 来源 | LAI | NDVI |
|---|---:|---:|
| 原始strict观测 | 52.721% | 58.283% |
| usable fallback | 6.309% | 4.232% |
| 同格多年同月气候态 | 20.839% | 23.288% |
| 同类邻域 | 5.081% | 5.224% |
| 全球同类同月中位数 | 6.826% | 8.974% |
| 裸地物理规则 | 8.224% | 0% |

高纬度地区使用全球同类同月中位数的比例相对较高。这不是未记录的静默填补，
但应作为未来利用更好雪季观测或区域气候态改进的重点。

## 4. 数值和空间验收

- active vegetation class-cell共7,625,599个；static产品各有
  `7,625,599 × 12 = 91,507,188`个有效值；
- active范围内未解决缺测为0；
- LAI范围为0–7，无物理越界；
- NDVI范围约为−0.2–0.999，无物理越界；
- 海洋均为fill value，未再出现水体被标记为常绿针叶林的问题；
- 日期线两侧无明显拼接断裂；
- 全球季节变化、热带森林高值和南北半球季节反相均符合预期；
- LAI与NDVI各生成33张验收图，包括14类逐月图、12个月逐类图、全球图、
  4个区域图和2张gap-fill provenance图。

对应机器可读报告位于：

- `manifests/verification/global_timeseries/final_vic14_lai_dynamic_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_lai_static_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_ndvi_dynamic_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_ndvi_static_2003_2022.json`

## 5. VIC中的用途

LAI可以作为VIC static vegetation parameter中的12个月`LAI`，或作为
`FROM_VEGHIST`动态vegetation history。NDVI不由VIC直接读取；它是线性生成
`fcanopy`的上游数据。fcanopy需单独完成VIC-14一致性验收后，才能与LAI一起
进入最终natural vegetation bundle。
