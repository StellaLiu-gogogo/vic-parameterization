# Confirmed design decisions

> Status updated 2026-08-04. Newer dated entries supersede conflicting provisional notes.

## 2026-08-04

- Publish the reviewed routing candidate as the immutable, versioned product
  `outputs/routing/v1.0.0_20260804/vic_global_5min_routing_v1.0.0_20260804.nc`.
  Both production gates passed: the three-day VIC initialization/smoke test
  (Slurm 41827745) completed with exit code 0, and the 31-day January 2010 run
  without external routing forcing (Slurm 41827875; QA 41827877) passed all
  declared water-balance and numerical gates. The monthly maximum absolute
  routing error is 8.37e-11 mm, absolute land water error/runoff is 7.42e-5,
  and the negative-discharge value fraction is 1.60e-4. Publication is additive:
  all earlier routing products and sensitivity candidates remain unchanged.
- Lock the production routing definition to HydroSHEDS 30 arc-second native D8
  mainstem upscaling, HydroBASINS/HydroLAKES center semantics with sink-only
  fallback, six verified periodic dateline links, the confirmed unique Murray
  mouth connection, and a 1e-5 m/m slope floor. The product has 2,188,551 active
  cells, 79,461 self outlets, no downstream IDs outside the active set and no
  multi-cell cycles. Retain the documented low-impact terminal uncertainty as a
  known limitation rather than altering the globally runnable topology.
- Archive the complete, dependency-free workflow explanation as
  `outputs/routing/v1.0.0_20260804/routing_parameters_from_raw_to_final_v1.0.0_20260804.html`.
  It embeds all ten figures as base64 and requires no network connection.
- Retain the first offline report for provenance, but designate
  `routing_parameters_complete_production_process_v1.0.0_20260804_revision2.html`
  as the recommended report. This Chinese-first revision expands the workflow
  into 18 auditable production steps, traces every final NetCDF variable, embeds
  16 evidence figures, and records rejected alternatives and known limitations.

- Treat Lake Alexandrina as an external-draining lake and connect the Murray
  system to the coastal outlet near 35.54 S, 138.96 E. The reviewed
  implementation routes all 16 connected 5 arc-minute lake cells through an
  eight-neighbour internal tree to lake outlet 1066548, then to the unique
  coastal terminal 1062228. It removes all 15 lake-internal self terminals,
  has one external lake edge, no downstream IDs outside the active mask and no
  multi-cell cycles. Global GRDC 100/500/1000 km2 statistics and all 2,361
  station matches are unchanged. Retain the original lake-terminal topology,
  the earlier six-cell mainstem sensitivity, and the unique-outlet candidate as
  immutable evidence. This confirms the lake/outlet treatment only; it does not
  freeze or publish a final routing product.

## 2026-08-01

- Continue using MCD12Q1 `LC_Type2` and apply the explicit Dropper VIC-14
  mapping before final vegetation production: exclude raw water class 0,
  retain raw 1--11 as VIC 1--11, merge raw cropland classes 12 and 14 into
  VIC class 12, map raw 13 to VIC 13, and raw 15 to VIC 14. Apply the current
  no-Greenland domain mask, then retain `Cv > 0.001` and normalize terrestrial
  fractions. Do not treat the earlier raw-class-plus-one 16-slot candidate as
  a VIC-ready product.
- Formally accept the 2003--2022 VIC-14 LAI and NDVI dynamic histories and
  static monthly climatologies. They use strict-first/usable-fallback QA,
  contain no unresolved active values or physical-range violations, and pass
  domain, antimeridian, compression, seasonal-pattern, class and provenance
  map checks. Permanent-wetland class 11 remains an explicit empty slot because
  it is absent from the LC_Type2 observations. Elevated high-latitude global
  class-month fallback remains a documented future refinement.
- Apply vegetation gap filling in this immutable priority order: strict direct
  observation, usable direct observation only when strict is absent, same-cell
  same-class calendar-month climatology, eight-neighbour same-class climatology,
  global class-month median, approved bare-soil physical fallback, unresolved.
  In provenance plots, all accepted direct observations include the usable
  fallback subset; they are not mutually exclusive diagnostics.

## 2026-08-02

- Formally accept VIC-14 fcanopy dynamic and static products after the same
  domain, class, compression, range, completeness and provenance checks used
  for LAI and NDVI. Regenerate all three acceptance suites with unambiguous
  direct-observation/subset labels (33 figures each, 99 total), and remove the
  superseded misleading figure suites and inventories only after successful
  replacement.

## 2026-08-05

- Pause all further Nauta MPR reproduction and production preparation. Retain
  its existing read-only audit evidence and extraction code, but do not spend
  additional work on its unresolved transfer-function inversion until the user
  resumes that route.
- Prioritize two soil products: `vic_soil_fao_wise_cosby_5m_v1` and
  `vic_soil_soilgrids2_cosby_5m_v1`. Develop their common VIC image-driver
  schema and QA together, while keeping texture transfer, vertical aggregation,
  missing-data provenance, and calibration policies route-specific.
- Use `prior_only` as the implementation stage for FAO/WISE-Cosby tiles. This
  permits scientific and numerical validation without silently disaggregating
  historical coarse-grid calibration fields. Full publication remains blocked
  until the calibration policy is explicitly accepted.

## 2026-07-31

- In each annual 2003--2022 Cv field, retain vegetation class fractions strictly
  greater than `0.001`, set smaller positive fractions to zero, then renormalize
  the retained fractions to sum to one in every active grid cell and year. The
  union activity mask for vegetation histories contains class-cells exceeding
  the threshold in at least one year. Among the fully removed class-cells,
  41,793 have zero valid LAI and NDVI observations in all 240 months under both
  strict and usable QA, while no active grid cell loses all vegetation.
  Thresholds of `0.005` or greater are rejected because they remove class-tiles
  that already contain valid local MODIS observations and broadly alter nveg.

## 2026-07-29 to 2026-07-30

- Snow bands use HydroSHEDS 30 arc-second DEM, 1000 m elevation intervals, at most eight non-empty bands, retained negative elevations, active-cell checks, and fill values for inactive cells.
- Routing breach sensitivity retained the baseline `dist=100`, `max_cost=100`, `flat_increment=0.001`, `fill=true`, `min_dist=false`; alternatives did not justify their additional coastal outlet shifts or deeper cuts.
- Six verified periodic dateline connections will be applied explicitly. A minimum slope of `1e-5 m/m` remains the leading candidate pending the formal routing/VIC smoke test.
- Albedo production will run one year at a time through download, aggregation, mosaic, QA, and an explicit cleanup-eligibility audit. Raw HDF deletion is never automatic.

## 2026-07-22

- Create the new project at `vic_global/vic_parameter`.
- Existing files are immutable reference inputs.
- Re-download MODIS 2003-2022 because the previous raw HDF inventory was
  deleted for space.
- Process MODIS granules in bounded tile/year batches and retain compact,
  validated aggregates instead of a permanent full raw archive.
- Treat MODIS sinusoidal-to-EPSG:4326 conversion as an explicit scientific
  transformation with independent verification.
- Do not reproduce Lisanne's MPR workflow. Locate, validate, and extract its
  final VIC soil product as the second soil alternative.
- Compress generated NetCDF files. Raw downloads may be removed only after the
  aggregate derived from them is verified and its manifest is durable.
- Keep vegetation-class-specific root parameters initially. Root refinement is
  a recorded future extension.
- Keep static and dynamic vegetation/albedo alternatives because VIC is run
  with the energy balance enabled.
- Use xarray's `netcdf4` backend initially. The existing `vic_global`
  environment provides netCDF4 1.6.2 and passed the compressed atomic-write
  smoke test; installing `h5netcdf` is therefore not currently necessary.
- Use 40 by 40 aligned subcell sampling for categorical MCD12Q1 aggregation.
  The initially proposed 20 by 20 method passed mean-fraction convergence but
  one heterogeneous QA tile fell below the predeclared 99.5 percent dominant-
  class agreement gate. Continuous MODIS products require their own resampling
  and QA design and do not inherit this categorical setting.
- Derive VIC fcanopy linearly from class-conditioned monthly NDVI as
  `clip((NDVI - 0.1) / (0.8 - 0.1), 0.01, 1.0)`. Do not square the normalized
  NDVI term. This choice was confirmed by the user after literature review.
- Use daily MCD43A3 shortwave white-sky albedo with the product's own
  mandatory-quality flag for production. Aggregate valid daily retrievals by
  vegetation class and month. Keep the Dropper-compatible LAI-QA/eight-day
  weighting route only as a reproducibility diagnostic. This was confirmed by
  the user after July 2003 gates in an arid tile (h21v06) and a high-latitude
  tile (h17v01); the legacy route had substantially lower coverage and a
  systematic negative difference.
- Treat MODIS sinusoidal tiles whose transformed geographic bounds have
  `left > right` as antimeridian-crossing tiles. Reproject those tiles through
  the full canonical longitude window and retain the geometric footprint mask.
  Do not classify them as non-intersecting. This rule was added after the
  otherwise numerically valid 2003 MCD12Q1 v1 mosaic left about 131,000 active
  VIC cells uncovered in Alaska and northern Russia. The v1 files are retained
  as rejected diagnostics; corrected production candidates use `annual_v2`.
- Keep MCD12Q1-derived Cv at its observed annual resolution. If a VIC input
  interface requires a monthly Cv axis, repeat each annual Cv unchanged for
  that year's 12 months. Do not interpolate between annual maps, because that
  would create unobserved monthly land-cover change. The user confirmed this
  representation after clarifying the MCD12Q1 temporal resolution.
- Build multi-year Cv NetCDFs with a bounded direct writer that reads and
  writes one `year × vegetation class` slice at a time. The initial xarray
  whole-expression implementation exceeded a 48 GiB Slurm cgroup during
  duplicated calculation/write validation. That attempt published no output.
  The streaming implementation preserves the same formulas while avoiding
  whole-product copies in memory. Higher Slurm memory up to 500 GiB remains
  acceptable when a scientifically appropriate algorithm genuinely needs it.
- Allow raw MODIS files to remain concurrently cached up to a project soft
  limit of 10 TB. Continue to produce deletion-candidate manifests, but never
  delete raw inputs automatically.
- Gate global continuous-vegetation production with a full 2003 benchmark:
  download and aggregate all 288 tiles, build support-weighted mosaics, and
  validate antimeridian behavior, seams, coverage, and high-latitude missing
  observations before expanding globally through 2022.
