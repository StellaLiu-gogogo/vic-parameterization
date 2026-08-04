# LAI / NDVI / fcanopy VIC-14 正式验收

> 验收日期：2026-08-02
> 结论：LAI、NDVI与fcanopy的static和dynamic产品正式通过当前阶段验收。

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
- `outputs/vegetation/final_vic14/fcanopy_VIC14_dynamic_monthly_2003_2022_domain_nogl.nc`
- `outputs/vegetation/final_vic14/fcanopy_VIC14_static_climatology_2003_2022_domain_nogl.nc`

所有文件使用NetCDF4无损压缩：deflate level 4、shuffle和Fletcher32。

## 3. QA与缺测填补

最终规则为`strict-first / usable-fallback`。仅当strict观测缺失时才使用usable；
剩余缺测依次采用同格多年同月气候态、同植被类邻域和全球同类同月中位数。
LAI裸地使用显式物理规则。所有填补来源均保存在`gapfill_flag`中。

严格的逐值优先级为：strict原始观测 → usable原始观测 → 同格同类同月多年气候态
→ 八邻域同类同月气候态 → 全球同类同月中位数 → 经批准的裸地物理规则 →
unresolved。任一级成功后不再执行后面的回退。same-cell climatology仅使用同一
5′格点、同一VIC类和同一个日历月的其他年份观测；它不会混用邻格或相邻月份，
但会牺牲被填补年份的真实年际异常。

Provenance图中的`all accepted direct observations (strict + usable)`是所有直接
观测，`usable fallback subset`是其子集，而非另一互斥类别。LAI的全部直接观测
比例为59.030%，NDVI为62.515%。

| 来源 | LAI | NDVI |
|---|---:|---:|
| 原始strict观测 | 52.721% | 58.283% |
| usable fallback | 6.309% | 4.232% |
| 同格多年同月气候态 | 20.839% | 23.288% |
| 同类邻域 | 5.081% | 5.224% |
| 全球同类同月中位数 | 6.826% | 8.974% |
| 裸地物理规则 | 8.224% | 0% |

fcanopy对应比例为：strict原始观测53.396%、usable fallback 3.976%、同格多年
同月气候态21.974%、同类邻域4.740%、全球同类同月中位数7.690%、裸地物理
规则8.224%，unresolved为0。fcanopy由月尺度class-conditioned NDVI按已确认的
线性公式`clip((NDVI - 0.1) / 0.7, 0.01, 1.0)`生成；裸地最终使用显式物理值0。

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
- LAI、NDVI与fcanopy各生成33张新版验收图，包括14类逐月图、12个月逐类图、
  全球图、4个区域图和2张gap-fill provenance图，共99张。新版图明确把
  `usable fallback subset`标为全部直接观测的子集；旧版误导性图件已删除。

对应机器可读报告位于：

- `manifests/verification/global_timeseries/final_vic14_lai_dynamic_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_lai_static_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_ndvi_dynamic_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_ndvi_static_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_fcanopy_dynamic_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_fcanopy_static_2003_2022.json`
- `manifests/verification/global_timeseries/final_vic14_{lai,ndvi,fcanopy}_acceptance_figure_inventory_v2_clear_provenance_labels.json`

新版99张验收图统一位于：

- `figures/final_vegetation_acceptance_vic14_v2/`

已删除被替代的旧目录`figures/final_vegetation_acceptance_vic14/`及其三份旧版
figure inventory，避免后续误用标签含义不准确的图件。

## 5. VIC中的用途

LAI可以作为VIC static vegetation parameter中的12个月`LAI`，或作为
`FROM_VEGHIST`动态vegetation history。NDVI不由VIC直接读取；它是线性生成
`fcanopy`的上游与审计变量。fcanopy已完成VIC-14一致性验收，可以与LAI一起
进入最终natural vegetation bundle。
