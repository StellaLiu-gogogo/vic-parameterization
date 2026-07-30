# MODIS acquisition and storage design

> Status updated 2026-07-30. Authentication and download mechanisms are operational; the current albedo retry addresses wall-time limits, not Earthdata credentials or memory.

## Authentication

NASA's Earthdata Login documentation currently describes authenticated command
line downloads using an Earthdata Login account, a mode-0600 `.netrc` entry for
`urs.earthdata.nasa.gov`, and a cookie jar. Credentials must be created by the
user outside this project and must never be placed in YAML, Slurm scripts, logs,
or manifests.

Before a bulk download, the relevant LP DAAC application must be authorized in
the user's Earthdata Login profile. The acquisition implementation will first
perform a one-file authentication smoke test.

The smoke test completed successfully on 2026-07-22 with a newly activated
account. `MCD12Q1.A2003001.h10v08.061.2022151161631.hdf` was authenticated,
downloaded, size-checked, SHA-256 hashed, and opened with the HDF4 driver in the
`vic_global` environment. Raw MODIS HDF4 must be read in `vic_global`; the
current `nco_env` GDAL installation lacks its HDF4 plugin.

## Space-bounded lifecycle

For each product/year/tile batch:

1. build an immutable URL inventory;
2. download to a `.partial` path and verify HTTP status and expected size;
3. record a checksum and granule identifier;
4. read science and QA layers;
5. aggregate into a staged compressed NetCDF tile/year product;
6. validate spatial coverage, projection, counts, ranges, and QA fractions;
7. atomically publish the aggregate and its manifest;
8. only then remove the raw granules if configured.

A failed or incomplete batch must retain the raw files needed to diagnose or
resume it. Cleanup is therefore a workflow state transition, not an unconditional
shell deletion.

## Reprojection and aggregation

MODIS tiles use the MODIS sinusoidal grid, while VIC uses regular geographic
cell centres. Reprojection and aggregation will be separated:

- categorical land cover: area-weighted class fractions, never bilinear;
- LAI, albedo, NDVI, and canopy fields: QA-weighted area aggregation;
- nodata and low-quality observations: excluded from the valid-area denominator;
- output diagnostics: valid-area fraction and source-observation count.

The implementation will use explicit CRS metadata and pixel footprints. A
nearest-neighbour result may be generated only as a diagnostic comparison, not
as the accepted aggregation for continuous variables.

Required validation includes synthetic geometry tests, comparison against the
legacy R/C++ output on selected tiles, conservation of valid area, coastal and
dateline cases, and maps of seams between MODIS tiles.
