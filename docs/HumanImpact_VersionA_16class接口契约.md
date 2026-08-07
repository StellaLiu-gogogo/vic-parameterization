# Human-impact Version A 16-class接口契约

## Class顺序

Human-impact使用独立16-class契约，natural VIC14产品不变。classes 1--11沿用
LC_Type2对应自然类；12为rainfed crop；13保持urban；14为irrigated non-paddy
crop；15为irrigated paddy crop；16为barren。

barren必须放在最后。权威源码默认`Nbare=1`，并在vegetation root检查中将
`NVEGTYPES-Nbare`之后的类别当作bare soil。因此不能在natural class 14 barren后
直接追加crop classes。

## Irrigation映射

Irrigation plugin的`irr_class`只映射vegetation classes 14和15：

- `veg_class=[14,15]`
- `paddy=[0,1]`

rainfed class 12不进入irrigation mapping。plugin使用1-based `veg_class`减1索引VIC
vegetation map，因此文件中ID必须与本契约完全一致。

## Cv与Nveg

`Cv(veg_class,lat,lon)`在有效footprint逐格闭合为1。`Nveg(lat,lon)`统计classes
1--15中`Cv>0`的非bare tiles，不包含class 16 barren。VIC只为`Cv>0`类别建立
active vegetation tile，irrigation plugin随后按class 14/15定位相应tile。

## 当前产品边界

Cv16文件只是接口和面积契约，不是可运行VIC parameter bundle。在root、LAI、
fcanopy、albedo、roughness、displacement、vegetation library等变量完整组装与验收
前，禁止将该文件填入VIC `PARAMETERS`。

## 源码依据

- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_all/src/initialize_options.c:78`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_image/src/vic_init.c:1140`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/drivers/shared_image/src/vic_init.c:1240`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_alloc_free.c:61`
- `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC/vic/plugins/irrigation/src/irr_init.c:94`
