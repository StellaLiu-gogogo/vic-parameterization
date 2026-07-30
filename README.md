# VIC global 5 arc-minute parameter workflow

> 状态更新：2026-07-30。工程已进入全球生产与并行参数模块验证阶段；当前实时状态以 `docs/项目状态与遗留事项.md` 和 `docs/MODIS生产监控记录.md` 为准。

This project builds reproducible natural and human-impact parameter bundles for
the VIC-WUR 5 arc-minute grid. Existing files elsewhere in `vic_global` and all
reference trees are treated as read-only inputs.

## Non-negotiable rules

1. Never edit or replace a source dataset or an existing VIC parameter file.
2. Write products only below this project's `work/`, `cache/`, `outputs/`,
   `logs/`, and `diagnostics/` directories.
3. Refuse to overwrite an existing product unless a future, explicit versioning
   mechanism has selected a new output path.
4. Run memory-intensive global operations through Slurm.
5. Validate a staged product before atomically publishing it.
6. Delete downloaded MODIS granules only after the derived aggregate passes
   completeness, checksum, range, projection, and coverage checks.
7. Compress all NetCDF outputs using chunked NetCDF4/HDF5 encoding.

## Confirmed scope

- Grid: global longitude, latitude -56 to 84 degrees, no Greenland land cells.
- Natural vegetation: static and dynamic alternatives.
- MODIS study period: 2003-2022.
- Soil alternatives: WISE/Saxton generated here and a verified final product
  extracted from Lisanne Nauta's VIC-MPR workflow.
- Human impacts: historical 1979-2022 and SSP126/SSP370 2015-2100 land use,
  dams, irrigation, water use, and pumping capacity. Climate forcing is out of
  scope for now.

The project now has tested MODIS production code plus pilot implementations for
snow bands, terrain, and routing. LAI/NDVI multiyear production and the 2003
albedo retry chain are active. No final scientific parameter bundle has yet
been published.
