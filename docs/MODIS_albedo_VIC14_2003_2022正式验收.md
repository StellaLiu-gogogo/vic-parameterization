# MODIS albedo VIC-14 2003–2022正式验收

## 结论

2003–2022全球5 arc-minute、no-Greenland、VIC-14 class-conditioned albedo候选通过数值审计。科学决策采用MODIS-observed barren为正式方案，固定0.2保留为敏感性候选。

## 数值门控

- dynamic维度：240 × 14 × 1680 × 4320；
- static维度：12 × 14 × 1680 × 4320；
- 时间、坐标、类别顺序和Cv domain一致；
- class 11为空槽，海洋和Greenland为fill；
- active class-cell无未解释缺测；
- strict、usable原值保持；
- 两个裸地方案除class 14外逐值一致；
- NetCDF4、deflate 4、shuffle、Fletcher32和chunk门控通过；
- albedo范围在0–1内；
- provenance与support一致。

机器审计：`manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfilled_candidates_full_audit.json`。

## 覆盖与填补

- strict直接观测：73.67%；
- usable新增：20.26%；
- 同格气候态：2.54%；
- usable后剩余缺测主要集中在北半球11月至1月；
- 500 km同类同月最近邻解决原unresolved的55.73%；
- 其余由5度纬度带和全球同类同月支持度加权统计完成。

## 图形验收

主inventory包含41张图，覆盖14类逐月图、12个月类别对比、Cv加权全球图、重点区域、时间序列、年际变异、provenance和裸地差异。补充inventory包含北极投影、日期线与干旱区极值图。

全球季节循环稳定，未发现年份跳变或日期线接缝。全球同类月回退在冬季高纬明显，已在provenance图中明确标识。

## 剩余风险

正式参数可以安全写入VIC参数文件，但MODIS-observed与固定0.2对Sahara等区域的净短波差异较大。建议在代表性沙漠、积雪边缘和高纬格点执行energy-balance smoke test；该测试不阻止参数产品冻结，但属于进入大规模VIC模拟前的运行验收。
