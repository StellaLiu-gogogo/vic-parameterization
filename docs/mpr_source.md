# Lisanne VIC-MPR source audit

> Historical status updated 2026-07-30. The earlier pause has been superseded by
> the 2026-08-04 authorization to plan both soil reconstruction routes. This file
> remains the source audit; the current implementation design is recorded in
> `docs/Nauta_MPR与Dropper_5分复刻实施计划.md`. Full global production is still
> not authorized.

Reference project:

`/lustre/nobackup/WUR/ESG/nauta008/projects/vic-mpr`

The workflow declares and currently contains global prior products under
`workdir/04_priori/041_mpr` and assembles VIC parameters under
`workdir/04_priori/042_params`. Relevant declared names include:

- `vic_mpr_stage1.nc`
- `vic_mpr_stage2.nc`
- `vic_mpr_infilt.nc`
- `vic_params_priori_5m_global.nc` (about 60 GB; current primary candidate)

The files use the required 4320 by 1680 output grid. Stage 1 contains MPR-derived
`theta_s_out`, `expt`, `Ksat_out`, `infilt_nijssen`, depth, bubble pressure,
quartz, density, field-capacity, wilting-point, residual-moisture, and critical
moisture fields. Stage 2 contains Nijssen `D1` and `D2` baseflow fields. The
assembled candidate contains the expected three-layer VIC soil variables.

This candidate is not clean enough to copy blindly. Its header contains legacy
metadata errors (for example reversed `_FillValue`, incorrect units for `Ws`,
and incorrect attributes for `init_moist` and `phi_s`) and it also appends
vegetation from Liu's earlier parameter file. The second soil route will
therefore extract only the verified soil variables into the new canonical
schema, preserving numeric values while replacing invalid metadata only after
contract checks. Notebook and per-optimization temporary files are not accepted
as final products.
