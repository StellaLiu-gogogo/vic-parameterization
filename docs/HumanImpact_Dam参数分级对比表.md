# Dam 参数分级对比

由 `tools/compare_dam_parameter_tiers.py` 生成，请勿手工编辑。

Domain: 2188551 active 5 arcmin cells。Service walk 在 dam/cell 平均流量比低于 0.1 时停止。

| metric | T1_core | T2_standard | T3_extended | T4_dense |
|---|---|---|---|---|
| what it is | core / high-impact reservoirs only | standard: large + medium reservoirs | extended: adds small regulating reservoirs (legacy q4cap20) | dense: near-complete instream GDW coverage |
| QUALITY <= | 3 | 3 | 4 | 4 |
| DOR_PC >= | 10.0 | 10.0 | 10.0 | 10.0 |
| CAP_MCM >= | 500.0 | 100.0 | 20.0 | 5.0 |
| GDW records kept | 1203 | 3441 | 8119 | 15021 |
| **dam_class (VIC NDAMTYPES)** | 1203 | 3420 | 7982 | 14291 |
| global / local | 1199 / 4 | 3258 / 162 | 6294 / 1688 | 8180 / 6111 |
| countries | 102 | 129 | 149 | 155 |
| storage (km3) | 5768 | 6242 | 6641 | 6712 |
| share of GDW instream storage | 78.63% | 85.10% | 90.54% | 91.50% |
| dams with no GDW year | 62 | 383 | 1833 | 5151 |
| serviced cells | 22885 | 36973 | 55195 | 70646 |
| share of active cells serviced | 1.05% | 1.69% | 2.52% | 3.23% |
| share of surface demand serviced | 4.26% | 7.30% | 11.51% | 15.18% |
| share of river discharge serviced | 27.63% | 28.80% | 30.74% | 31.99% |
| sum(Nservice) | 32173 | 52480 | 80204 | 109467 |
| mean Nservice | 26.7 | 15.3 | 10.0 | 7.7 |
| parameter file (MB) | 1.9 | 3.4 | 6.0 | 9.4 |
| build time (s) | 2.4 | 6.1 | 13.1 | 23.0 |
