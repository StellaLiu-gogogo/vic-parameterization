# VIC global 5 arc-minute parameter workflow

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

The project is currently in Phase 1: contracts, inventory, safe I/O, and
regridding design. It does not yet produce scientific parameter bundles.
