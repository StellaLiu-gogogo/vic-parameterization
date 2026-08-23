# Confirmed design decisions

> Status updated 2026-08-12. Newer dated entries supersede conflicting provisional notes.

## 2026-08-22 Owner decisions: spin-up, production route, combined smoke

Recorded from the owner, same day as the E4b/E5a/E6 gate results. Details and
tracking checklist in `Natural_生产准备计划_20260822.md`.

- **Spin-up: cycle the first 10 forcing years (1979-1988) three times**, then
  review convergence before deciding on more cycles. Cv during spin-up is the
  bundle-v3 static composition (dynamic Cv has no pre-2003 data); the
  static-spin-up-to-dynamic-production handover relies on the v3 union tiles
  plus `lu_apply` conservative state migration.
- **Production route: NAT-PCV** (dynamic Cv via the landuse plugin + monthly
  vegetation-history forcing via FROM_VEGHIST), not NAT-P.
- **Combined smoke before production: 5 years (2003-2007), full production
  candidate configuration** including routing — the dynamic-Cv + FROM_VEGHIST
  combination has never run together. Long-run stability and energy-balance
  convergence are the acceptance focus; SBU economy is explicitly not a
  constraint for this test.
- **STATE_COMPRESS: test level 2** as the production setting. Level 9 state
  writes measured 27 min to 2 h+ on the global domain and are the dominant
  end-of-run cost; level 2 wrote a 3.07 GB routed state within a 38-minute
  total job (E6). Final confirmation after the E6-BASIN/E5b acceptance.
- **Energy-error acceptance threshold, decided**: Option A is the formal
  acceptance gate — area-weighted annual mean |EE| < 0.5 W/m², p99 < 5 W/m²,
  area fraction with |EE| > 1 W/m² below 5%, zero NaN/Inf. Option B is a
  regression warning line, not a failure criterion — mean < 0.1 W/m²,
  p99 < 2 W/m², fraction > 1 W/m² below 2%; crossing B requires manual review
  and a written explanation. Rationale in the plan document §3. This closes the
  energy-error item among the seven owner-ratification items in the design
  document. Measured E4b/E5a baselines (mean ≈ 0.050, p99 ≈ 0.97, 0.92%) pass A
  with ~10x margin and sit inside B.

## 2026-08-22 FILE decomposition is much faster than BASIN — correcting the 2026-08-08 note

**This supersedes the performance claim in the 2026-08-08 entry below.** That entry
recorded "FILE ... 3,332.61 seconds for initialization ... BASIN remains preferable
for faster initialization". Measured on the global 5-arcmin domain (2,188,551 active
cells) at 192 ranks during Gate E6, **the opposite is true**:

| decomposition | measured |
| --- | --- |
| `FILE` (groups256) | reached `rout_start` in **43 s total**, including domain read and decomposition (job 25967407); a corrected run reached model timestep 2 within ~10 min wall (job 25967447) |
| `BASIN` | **still inside decomposition after 15 min 23 s**, never reached `rout_start` (job 25967408, cancelled) |

So FILE is faster by at least a factor of ~20 at this scale, not slower.

The source explains why, and predicts the same ordering:

- `rout_decomposition.c:417` `get_basins_decomposition()` (FILE path) does a
  dedup scan of `ncells_active` against `Nbasin`, where for this product
  `Nbasin = 256` computational groups → ~5.6e8 comparisons.
- `rout_decomposition.c:423` `get_basins_routing()` (BASIN path) traces each cell
  downstream to its terminal to *construct* basins, and yields
  `Nbasin = 79,461` scientific basins, which the subsequent decomposition must
  then process. Both the tracing and the 79k-group handling dominate.

The 2026-08-08 figure was taken at 8 ranks on an earlier state of the code/product
and should not be used for planning. **Recommendation: use `DECOMPOSITION FILE`
with the published `groups256` file for global routed runs.** The scientific
equivalence recorded on 2026-08-08 (zero changed values among 6,565,653 active
discharge values, FILE vs BASIN) is unaffected by this correction and still stands.

Related trap found in the same gate, recorded so it is not re-derived:
`ROUT_STEPS_PER_DAY` must match the routing parameter file's `time` axis.
`vic_global_5min_routing_v1.0.0_20260804.nc` has `time` at 3600 s steps
(`UH_LENGTH = 49`), so it requires **`ROUT_STEPS_PER_DAY 24`**; `1` fails at
`rout_start.c:58` with "ROUT_STEPS_PER_DAY and time in routing parameter file do
not match". It must also divide evenly by `MODEL_STEPS_PER_DAY`
(`rout_get_global_param.c`), which `24 % 1` satisfies.

## 2026-08-18 Version A monthly land-use Option 1/Option 2 decision

- Select Option 1 as the recommended Version A production line: retain annual
  crop-envelope `Cv` within each year while applying monthly MIRCA canopy and
  management forcing. Retain Option 2, which transfers seasonally fallow crop
  area to class 16 barren, only as an explicitly named sensitivity/experimental
  product. Do not substitute Option 2 for Option 1 in baseline simulations.
- Option 2 passed file-level QA for the complete 16-class parameter bundle,
  all 20 monthly-Cv files and all 20 expanded-union monthly vegetation-history
  files. The 2003--2022 static union preallocates class 16 on every meaningful
  seasonal-fallow footprint, and active LAI/fcanopy/albedo missing counts are
  zero. This makes Option 2 technically runnable but does not satisfy runtime
  conservation acceptance.
- The continuous 2018--2022 Ganges 4x4 O1/O2 comparison used the same formal
  Option 2 bundle, climate and expanded-union vegetation history; only monthly
  `Cv` differed. Energy conservation passed for both options (maximum absolute
  O2 energy residual `2.015e-6 W m-2`). Option 2 failed strict water-state
  conservation: maximum daily residual was `7.952e-3 mm` versus `1.008e-5 mm`
  for O1, and maximum O2 five-year cumulative residual per cell was
  `7.953e-3 mm`.
- All O2 water residuals above `1e-3 mm` occurred exactly on month boundaries.
  The maximum event on 2019-12-01 coincided with approximately 0.61034 of the
  cell moving from crop to class 16; four 2019-07-01 events coincided with the
  reverse crop/barren transition. Treat this as a reproducible dynamic-tile
  state-migration defect under Gate R-04, not as ordinary solver noise.
- Preserve the complete Option 2 files, manifests, configs and VIC outputs as
  sensitivity evidence. Reconsider promotion only after the VIC land-use
  plugin explicitly conserves water states during crop/barren area transfer
  and the same multiyear test passes without relaxing the `1e-3 mm` tolerance.

## 2026-08-12 Human-impact albedo gate update

- The formally accepted 2003--2022 VIC-14 MCD43A3 shortwave white-sky albedo
  products are now the authoritative albedo inputs for human-impact crop
  parameterization. Use the MODIS-observed barren product for the main line;
  retain fixed barren albedo 0.2 only as a separately named sensitivity.
- Formal VIC-14 acceptance covers the original active class-cell footprint. It
  does not imply that Candidate-L expansion cells already have crop albedo,
  LAI, or fcanopy. Build and audit a parent-crop canopy extension from accepted
  class-12 support before splitting it among management tiles; never inherit
  donor natural-class canopy parameters.
- Resume the management-only production plan in four gates: footprint audit,
  parent-crop canopy extension, 16-class three-tile assembly, and staged VIC
  energy/water-balance smoke tests. Complete-bundle assembly remains blocked by
  the unresolved authoritative crop vegetation-library/root template and the
  static-climatology period decision.
- Keep `IRRIGATION + WATERUSE + WOFOST` planning-only. The albedo acceptance
  does not authorize WOFOST analysis, crop-group production, or model runs.
- Accept 500 km as the same-class nearest-neighbour limit for extending the
  formally accepted VIC class-12 crop canopy onto Candidate-L. Crop-area-
  weighted donor distances are 13.0/59.7/105.6/258.0 km at p50/p90/p95/p99,
  and 99.94% of spatial-extension crop area is within 500 km. Values without a
  donor inside 500 km must retain explicit latitude-band or global crop-month
  provenance; they must not be labelled as nearest-neighbour values.

## 2026-08-06

- Narrow the active human-impact crop configuration matrix to two scientific
  lines: `IRRIGATION + WATERUSE` and `IRRIGATION + WATERUSE + WOFOST`.
  Prioritize and implement only `IRRIGATION + WATERUSE` in the current phase.
  The WOFOST line remains planning-only: do not perform its data analysis,
  parameter production, smoke tests, or model execution until the user resumes
  it explicitly.
- Do not freeze `WOFOST_DIST_SEASON` yet. The current preference is to retain
  both `FALSE` and `TRUE` as future WOFOST candidates and compare them when the
  WOFOST phase is activated. This preference does not authorize current WOFOST
  analysis or execution.
- For the active management-only line, crop calendar, `Cc`, `crop_veg_class`,
  `plant_day`, and `harvest_day` are outside the executable interface because
  the authoritative VIC-WUR source reads them only when WOFOST is enabled.
  MIRCA calendar and subcrop information may be inventoried only as preserved
  provenance needed for the deferred WOFOST plan; it must not drive the current
  `IRRIGATION + WATERUSE` product.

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

## 2026-08-08

- Publish a routing-aware VIC FILE decomposition for routing version
  `v1.0.0_20260804`. Preserve all 79,461 terminal-defined scientific basins in
  the auxiliary `routing_basin` variable, while greedily merging intact basins
  into 256 non-empty computational groups in the VIC-readable `basin` variable.
  No routing edge crosses a computational group. Slurm 41947010 generated the
  file and 8-rank, three-day VIC smoke 41947012 completed initialization,
  simulation and state output. Its first three days contain zero changed values
  among 6,565,653 active discharge values relative to BASIN decomposition.
- ~~Record the current FILE implementation performance limitation: the smoke used
  3,332.61 seconds for initialization and 4,350.35 seconds total because
  `get_basins_decomposition()` performs nested linear searches. Use FILE when a
  fixed reproducible partition is required; BASIN remains preferable for faster
  initialization until the C lookup is optimized.~~
  **CORRECTED 2026-08-22 — see the top entry.** At 192 ranks on the global
  domain, FILE reaches `rout_start` in 43 s while BASIN is still decomposing
  after 15 min. FILE is the faster option, not the slower one. The scientific
  equivalence recorded above is unaffected.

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

## 2026-08-12

- For the human-impact dynamic land-use product, retain the natural-product
  land-area convention: exclude MCD12Q1 LC_Type2 raw class 0 open water and
  normalize remaining terrestrial fractions. If terrestrial support is zero
  inside the canonical VIC active domain, use the approved hierarchical D1
  reconciliation: same-cell multiyear natural composition first, then nearest
  same-year natural composition with donor distance recorded. Evidence-based
  Candidate-L requested crop is fixed first and natural composition occupies
  only the residual area. Do not alter existing natural products, old Cv16
  candidates, or the canonical domain; publish this as a separate v3 candidate
  subject to domain-wide closure and provenance-map QA.
- Reject the v3 same-year nearest-donor fallback for persistent zero-support
  cells because it transfers annual MODIS donor-class noise to remote islands.
  In v4, choose the nearest donor from the 2003--2022 terrestrial climatology
  once and hold its natural composition fixed across years. Candidate-L crop
  fractions remain annual and occupy area before the fixed natural residual.
- Supersede human-impact v4 after approval of the natural Cv barren-fallback
  product. Human-impact v5 uses that product as its canonical-domain baseline:
  cells without terrestrial MODIS support are numerical class-14 barren, not
  nearest-neighbour vegetation. Candidate-L crop may occupy this numerical
  barren only where annual requested crop provides evidence; retain the
  residual as barren and archive the converted fraction, area and footprint.

## 2026-08-14

- Freeze the Version A 16-class interface as a contract, not as a runnable
  parameter bundle. Keep classes 1--11 aligned with the natural VIC14 axis,
  keep class 11 as an explicit reserved/empty slot, keep class 12 as rainfed
  crop, class 13 as urban, class 14 as irrigated non-paddy crop, class 15 as
  irrigated paddy crop, and class 16 as barren/bare soil. Class 16 must remain
  the final class because VIC treats the last `Nbare` class as bare soil.
- Use `Cv > 0` for initialization and union preallocation, but do not promote a
  `Cv > 0.001` heuristic into the interface contract. The initialization path
  and the land-use forcing path both require that any vegetation class that can
  become positive during the run is already allocated in the parameter bundle.
- Keep open-water handling on the natural land-area convention: remove raw
  class 0 water from terrestrial fractions first, then renormalize remaining
  terrestrial support. If the canonical active cell has no terrestrial support
  after this step, use the approved numerical-barren fallback (`class 16 = 1`)
  rather than inventing a water vegetation tile or altering the canonical
  domain.
- Do not collapse the crop-management interface into the vegetation interface.
  Rainfed crop must remain excluded from irrigation mapping, while irrigated
  non-paddy and irrigated paddy remain the only irrigation-mapped vegetation
  classes in Version A. WOFOST crop calendars may still affect demand, but only
  through the crop/management path already confirmed in the source audit.
- Consolidate the Version A acceptance boundary into three independent gates.
  Gate I (interface) requires the frozen 1--16 class axis, class 16 last with
  `Nbare=1`, irrigation mapping `[14, 15]` with paddy flags `[0, 1]`, annual Cv
  closure, correct non-bare `Nveg`, and union preallocation for every class that
  can become positive. Gate P (parameter completeness) additionally requires
  finite and physically valid root, LAI, fcanopy, albedo, roughness,
  displacement and vegetation-library coverage on every allocated tile. Gate R
  (runtime readiness) additionally requires mutually consistent parameter,
  land-use, crop and irrigation files plus initialization and transition smoke
  tests. Passing Gate I alone must never be described as a runnable bundle.
- Treat raw LC_Type2 class 0 as excluded open water, not as a VIC vegetation
  class. For canonical active cells left without terrestrial support, class 16
  `Cv=1`, classes 1--15 `Cv=0` and `Nveg=0` are an explicit numerical
  compatibility fallback. Preserve a fallback flag and area/count diagnostics;
  do not label these cells as observed barren or lake physics.
- Class 11 remains reserved and empty for this Version A baseline. Any future
  activation of class 11 requires a separately approved wetland parameterization
  and a new schema version; it is not a gap-filling target in the current QA.
- Adopt `docs/HumanImpact_VersionA_16class_QA清单.md` and
  `manifests/human_impact/version_a_16class_qa_checklist.json` as the canonical
  pre-production QA specification. A failed hard check blocks the associated
  gate; checks marked pending are evidence that the corresponding gate has not
  yet been accepted, not permission to waive it.
- Record the first manifest-based Gate-I audit as not accepted: 8 checks pass,
  I-04 fails, and 6 checks remain pending. The current human-impact run config
  references a legacy irrigation file with vegetation mapping `[12, 14]`, not
  the locked Version A mapping `[14, 15]`; this file is therefore ineligible as
  the Version A irrigation source. Do not edit that external historical file.
  Produce a separate Version A irrigation parameter candidate and re-audit it
  before changing I-04. The pending checks remain open until direct mask/Nveg,
  static allocation, raw-water accounting and complete annual area-ledger
  evidence exists.
- Add a user-approved monthly land-use sensitivity (Option 2) in addition to
  the recommended annual-envelope/monthly-management baseline (Option 1).
  Option 2 scales monthly rainfed, irrigated non-paddy and irrigated paddy
  coverage from simultaneous MIRCA growing areas, transfers the inactive part
  of the reconciled annual crop envelope to class 16, and transfers it back to
  crop in the next growing season. It must preserve monthly Cv closure and
  archive seasonal fallow separately from observed and numerical barren. It is
  not authorized as the main product unless controlled O1/O2 VIC experiments
  show acceptable state redistribution and water/energy behavior.
- Block spatial production of Option 2 at the MIRCA-v2 input-inventory gate.
  The locally retained v2 monthly subset contains only 15 irrigated-rice files
  (three rice seasons for five snapshots), and the sampled NetCDF variable is
  named `harvested_area` with long name `harvested area`. Official v2 README and
  the associated methodology nevertheless define the monthly products as
  growing-area grids produced by combining harvested-area statistics with crop
  calendars from planting through harvest. Treat the semantics as confirmed,
  but preserve both the source variable name and methodology definition in
  provenance. Do not combine the v2 rice subset with the older full-crop monthly
  diagnostics. Resume the pilot only after locating and inventorying the
  checksum-matched complete v2 archive.
- Reject the first local v2 2020 management aggregation from downstream use:
  inherited decimal latitude defaults excluded both canonical endpoint rows,
  producing 1678 rather than 1680 latitudes. Preserve that intermediate for
  audit, change the enclosing defaults to south=-56 and north=84, and require
  exact coordinate identity with the canonical domain in all Option 2 QA.
- Accept the 2020 MIRCA-v2 numeric transformation and three bounded paired
  O1/O2 forcing sets as technical pilots only. Indus, North China Plain and
  Mekong files have 12 monthly records, exact paired grids, Cv closure below
  2.4e-7 and crop-loss/class16-gain imbalance below 1.2e-7. Maximum local
  O2-minus-O1 Cv changes reach 0.94--1.00, so these are deliberately strong
  state-transition tests. Do not start or interpret VIC O1/O2 simulations until
  Gate-P vegetation parameters and the Version-A `[14,15]` irrigation mapping
  are available.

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
## 2026-08-06 Human-impact LC_Type2 and MIRCA grid decisions

- Human-impact cropland extraction remains on MCD12Q1 Collection 6.1
  `LC_Type2`, consistently with the accepted Cv and continuous-variable
  production lines. `LC_Type1` is not introduced.
- MCD12Q1 raw IDs and VIC vegetation IDs must never be used interchangeably.
  Raw 0 is water and is excluded before VIC mapping. VIC has exactly 14
  one-based vegetation classes: VIC 12 is cropland, VIC 13 is urban, VIC 14
  is barren, and VIC class 0 does not exist.
- Raw classes 12 and 14 remain separate in diagnostics before any merge. The
  current 2003 `LC_Type2` observation has zero positive raw-14 cells, so all
  25/50/75/100% raw-14 sensitivity cases are numerically identical for that
  year. This is reported rather than replaced with another classification
  layer or synthetic mosaic area.
- MIRCA-OS monthly NetCDF files contain edge-shifted coordinate variables and
  ir/rf coordinates differ through decimal truncation. The distributed
  5-arcminute GeoTIFF geotransform is treated as spatial authority: global
  WGS84 cell centres are reconstructed at `-179.958333...` to
  `179.958333...` and `89.958333...` to `-89.958333...`; arrays are finally
  written south-to-north to match the VIC domain. Array shape, monotonicity,
  and compatibility within one source cell are checked before correction.
- The first monthly-all-crop aggregation candidate is rejected as a source of
  management total area. Although its labelled month axis can be reconstructed,
  multiple crop grids overlap within the same physical 5-minute cell; direct
  summation reaches 48,440.85 ha in a 2015 rainfed cell, while the distributed
  official MMCAG GeoTIFF is bounded near the grid-cell area. Differences from
  official MMCAG reach 39,909.01 ha. These generated NetCDF diagnostics are
  retained for audit only and must not feed production parameters.
- Distributed MIRCA-OS MMCAG `ir` and `rf` GeoTIFFs are the next candidates for
  management total-area analysis. Monthly Rice grids may be analysed separately
  for paddy composition, but no paddy partition rule is accepted yet.
- The accepted Version-A area hierarchy is definition 2: annual MODIS
  `LC_Type2` supplies the total cropland master area, while official MIRCA-OS
  MMCAG supplies only the normalized irrigated/rainfed management composition.
  Separate `max_ir` and `max_rf` may peak in different months, so their sum is
  retained as a ratio denominator and diagnostic, not interpreted as
  simultaneous physical cropland area. Final rainfed plus irrigated crop area
  must close exactly to the MODIS master wherever a management ratio is used.
- MIRCA snapshot-to-MODIS-year temporal mapping, zero-support gap filling, and
  irrigated paddy/non-paddy partition remain unresolved scientific decisions.
- After mapping the MIRCA-only/MODIS-zero mismatch, strict raw-12 area control
  was rejected. Cropland reconciliation will use three physical-occupancy
  candidates: L=max(MODIS, max(max_ir,max_rf)); M=max(MODIS, midpoint of the
  MIRCA lower/upper interval); U=max(MODIS, min(cell area,max_ir+max_rf)). L is
  the main candidate and M/U are sensitivities.
- Added cropland first draws proportionally from the existing LC_Type2 low-
  vegetation pool (raw 6-10: shrub, savanna, grass), then from raw 15 barren.
  Forest, wetland, and urban are protected. Unmet increments remain explicit;
  they are not satisfied by silently squeezing protected classes.
- Reconciliation is performed in additive full-cell class-fraction space.
  VIC classes remain one-based 1-14 and are normalized only after donor-conserving
  remapping. Energy-balance attribution proceeds through Cv-only, management
  split, paddy, and WATERUSE smoke-test stages.
- Candidate-L unmet increments are retained in place and archived in gridded
  NetCDF, regional/global Cartopy figures, and a 5-degree hotspot manifest.
  They are not redistributed and do not authorize forest, wetland, or urban
  conversion. The 2005/2010/2015 unmet totals are 7.74/9.45/11.36 Mha.
- Annual Candidate L uses temporal Option A: linearly interpolate MIRCA lower
  fractions through the 2000/2005/2010/2015 snapshots and hold 2015 through
  2022. Annual MODIS raw LC_Type2 remains year-specific. M/U remain common-year
  sensitivities until Candidate L passes annual QA and model smoke tests.
- Version A first builds one fully parameterized parent crop canopy, then
  splits its area into rainfed, irrigated non-paddy, and irrigated paddy tiles.
  All three initially duplicate parent LAI, albedo, fcanopy, root, roughness,
  displacement, height, and vegetation-library constants exactly. This keeps
  the area-weighted canopy invariant and isolates management physics.
- Candidate-L expansion creates crop cells outside the accepted natural crop
  footprint. Crop LAI/fcanopy/albedo must therefore be re-gapfilled on the new
  footprint with explicit provenance; donor vegetation parameters cannot be
  retained. Final VIC14 crop albedo and the crop static library/root template
  remain bundle-blocking audits.
- The scientific data arrays in the distributed 2015 MIRCA-OS 5-minute monthly
  irrigated Rice_1/2/3 files are identical to 2005 and are rejected as an
  independent paddy snapshot. Rice_1/2 containers are also byte-identical;
  Rice_3 has different container bytes but no scientific-data differences.
- MIRCA-OS v2 (HydroShare `e4582ca0042148338bb5e0148b749ed6`, March 2026)
  fixes this specific duplication: all 12 monthly records differ between 2005
  and 2015 for each irrigated Rice1/2/3 season. It also restores numeric month
  ordering and a complete 2160 by 4320 grid. Do not mix v2 paddy with v1
  management totals; audit the complete v2 management dataset before choosing
  whether to rebuild all MIRCA-derived products from v2.
- The v2 management chain is now selected and rebuilt independently: five
  2000--2020 MMCAG snapshots and annual 2003--2022 Candidate-L products pass
  generation QA. Paddy partitioning remains decision-blocked where monthly
  Rice exceeds official max_ir (0.056/0/0.677/0.037/0.055 Mha for the five
  snapshots); no clipping or reverse correction is applied automatically.
- User approved the MMCAG-constrained paddy definition: paddy is clipped to
  max_ir and irrigated non-paddy receives the remainder. Five three-way v2
  snapshots pass closure QA. Annual 2003--2022 audit splits retain crop with no
  MIRCA support as an explicit fourth diagnostic, not a vegetation tile; final
  assignment of this 8.33--20.00 Mha requires a separate fallback decision.
- User approved the conservative fallback for the main product: all Candidate-L
  crop with zero MIRCA support is assigned to rainfed, with the fallback field
  retained explicitly. Provenance QA found zero Candidate-L donor conversion in
  every such cell for every year; all fallback crop is original MODIS crop.
  Therefore a proposed "restore original MODIS natural class" sensitivity is
  not scientifically executable: the original MODIS class is crop and contains
  no counterfactual grass/shrub/savanna identity.
- A separately named synthetic-natural sensitivity was approved and generated
  for 2003--2022. It redistributes no-support crop to local VIC natural-class
  composition, using nearest same-year natural composition only where the cell
  has no natural pool. It is explicitly not an observational reconstruction.
  Human-impact bundle assembly and VIC energy-balance acceptance wait for the
  final crop albedo product; temporary or donor-natural albedo is prohibited.
- Version A uses a separate 16-class interface: classes 1--11 unchanged,
  class 12 rainfed crop, class 13 urban, class 14 irrigated non-paddy crop,
  class 15 irrigated paddy crop, and class 16 barren. Barren is last because
  VIC defaults to Nbare=1 and source loops assume the final class is bare soil.
  Irrigation maps veg_class 14/15 with paddy flags 0/1. Annual 2003--2022
  Cv16/Nveg interface files pass closure QA but are explicitly not runnable
  parameter bundles. The next blockers are the accepted parent-crop static
  parameter source and Candidate-L-footprint LAI/fcanopy/albedo completion.
  Direct clipping of rice/max_ir is prohibited. The distinct official 2015
  30-minute Rice GeoTIFF may only be used through an explicitly approved,
  mass-conserving 5-minute disaggregation; otherwise paddy holds the 2010
  fraction after 2010.

## 2026-08-12 Human-impact Version-A crop static baseline

- User approved the `H1 + R1` generic crop baseline for Version A. All three
  management crop tiles use a fixed 1.0 m crop height, monthly roughness
  0.123 m, monthly displacement 0.67 m, root-zone thicknesses
  `[0.3, 0.7, 0.0] m`, and root fractions `[0.46, 0.54, 0.0]`.
- The root fractions are the explicit aggregation of the FAO generic
  40/30/20/10 equal-quarter root-zone water-extraction guideline to the
  0--0.3 m and 0.3--1.0 m intervals. This is a generic management-only
  baseline, not a claim of globally observed crop-specific roots.
- User also accepted the common VIC corn/soy example constants as the
  Version-A candidate: `overstory=0`, `rarc=25 s/m`, `rmin=220 s/m`,
  `wind_h=2 m`, `RGL=100 W/m2`, `rad_atten=0.5`, `wind_atten=0.5`, and
  `trunk_ratio=0.2`.
- Rainfed, irrigated non-paddy, and irrigated paddy static vegetation physics
  must remain exactly identical. Paddy-specific roots or aerodynamic fields
  are sensitivity/Version-B options and cannot replace this baseline.

## 2026-08-14 Water-use 生产线用户决策（第一批）

- **GWM 双线运行**：新的正式 human-impact run 同时生产 `GWM = FALSE`（不与 MODFLOW
  耦合的 benchmark）与 `GWM = TRUE`（MODFLOW offline coupling）两套结果。
  因此 sector groundwater fraction 是 `GWM=FALSE` 线的一等 forcing，必须严格重建；
  在 `GWM=TRUE` 线中它不参与水量分配，只作 diagnostic。两线共用同一套 forcing 文件。
- **不启用独立 `ENERGY` sector**：沿用 `MAN = manufacturing + energy` 合并方案，
  通过 VIC 的 `MAN_DEMAND / MAN_GROUNDWATER / MAN_CONSUMPTION` 接口输入。
  manufacturing 与 energy 的 sector-specific 中间产品仍必须保留为 diagnostic。
- **历史期数据源**：1979–2021 统一使用 ISIMIP3a `histsoc`，2022 起接 SSP1-2.6 /
  SSP3-7.0。接缝移到 2021/2022，消除 Marin 在 2014/2015 的 industrial 跳变。
- **pumping capacity 单位**：正式产品单位为 **`m3 day-1`**（MODFLOW 输入），
  禁止把 m3/day 的数值标成 `mm day-1`。接收方为 MODFLOW 侧，不是 VIC。
- **water-use parameter 文件重构**：`Nreceiving / receiving / receiving_id` 必须
  基于现行正式 routing `outputs/routing/v1.0.0_20260804/` 重新生成，
  并按 VIC 源码的真实需求（依赖图无环、MPI 分组内闭合、维度最小化）重新设计，
  不沿用 legacy 文件。
- **domain 裁剪记账**：被 no-Greenland domain 裁掉的需求量需单独记账并在 QA
  summary 中报告，但不为此调整算法或改变 domain。
- 未决：livestock demand 方法（见
  `docs/WaterUse_阶段一审计_目录盘点与源码接口.md` Q4 与
  `docs/WaterUse_livestock方法建议.md`）。

## 2026-08-14 Water-use 生产线用户决策（第二批）

- **livestock 方案 B 已作废（2026-08-14 当日更正）**：查询 ISIMIP 官方 API 证实
  `plivww` 在 ISIMIP3a/3b **不存在**（`pdomww`/`pmanww`/`pelecww`/`pirrww` 各 116 个
  数据集，`plivww` 与关键词 `livestock` 均为 0，且不限模型）。WaterGAP 2.2e 本身
  含 livestock 部门，但 ISIMIP 输出协议未发布该变量。方案 B 不可执行。
  改推荐**方案 C′**（FAOSTAT 国家存栏 + 单头系数 + GLW4 空间形状 + SSP 畜牧产量缩放），
  保底选项为**方案 F**（沿用常数总量但统一 historic/future 输入以消除接缝跳变）。
  详见 `docs/WaterUse_livestock方法建议.md` §0 与 §2。**待用户重新决策。**
- **remote withdrawal 的设计初衷确认**：供水方与用水方之间**不应有直接河道水力联系**。
  「沿自身下游路径取水」不是 remote withdrawal 的目标（local withdrawal 已覆盖），
  不得作为生成规则。
- **无环性改用拓扑势函数**：`ford(c) = 1 + max(ford(上游))`，总序 `T=(ford, id)`，
  仅允许 `T(用水方) < T(供水方)` 的链接。高程势函数被实测否定
  （新 routing 有 16.64% 逆坡边），不再使用。
- **新增 water-use 专用 decomposition**：为保证 receiving 链接不跨 MPI 分组，
  单独发布 `vic_global_5min_file_decomposition_wateruse_<version>.nc`。
  现有 `outputs/decomposition/v1.0.0_20260808` 不修改，继续服务 natural run。
- **receiving network 生成参数冻结**：`Rsearch = 3` 格、`Dmax = 50 km`、
  `Amin = 5`（供水方上游累积面积倍数下限）、`Kmax = 5`（每格点最多供水源数）。
- **补回 delta→流域出口链接（R2）**：delta 定义源自
  `/lustre/backup/WUR/ESG/dropp001/Data/Primary/Tessler2015/global_map_2.5min.tiff`，
  按 Droppers 的 majority-rule 聚合到 5′。

## 2026-08-14 Irrigation parameter candidate 与 smoke 排期

- Global 5′ irrigation parameter candidate v1 已完成组件级 QA：使用
  `veg_class=[14,15]`、`paddy=[0,1]`，groundwater 采用 2015 静态源，efficiency
  仅对 legacy 的 8,651 个活动格点 NaN 使用 nearest-valid 30′ 值填补。
- candidate v1 保持 `candidate_not_promoted`，不得修改 legacy 文件，不得提前切换
  正式 human-impact run config。
- 用户决定先完成大部分 human-impact 参数生产，再集中进行更多 image-driver、短时段、
  `IRRIGATION + WATERUSE` 和耦合 smoke test。当前 smoke 延期不是 irrigation 组件生产
  阻塞，但 smoke 仍是正式 bundle 验收和运行配置切换的前置条件。
# 2026-08-14: Version A union tile allocation encoding

- The audited VIC image reader constructs `vidx` only where parameter `Cv > 0`.
  `Nveg` alone cannot identify a future-active class whose start-year Cv is zero.
- The dynamic Version A parameter bundle therefore assigns `Cv=1e-12` to every
  2003--2022 union tile absent in 2003 and removes the inserted total from the
  largest positive 2003 tile in the same cell. This preserves cellwise Cv closure.
- The first annual land-use forcing record restores the exact 2003 Cv. The
  placeholder is an allocation mechanism, not land-cover evidence, and must be
  reported separately in bundle QA and tested in the dynamic-Cv smoke test.

## 2026-08-14 Water-use livestock 方法（更正后决策）

- livestock 采用**方案 C′**：FAOSTAT 国家年度存栏（1961–2021，8 畜种）× 文献单头
  需水系数得到历史总量；SSP 数据库 `Agricultural Production|Livestock` 的 SSP1/SSP3
  区域产量指数缩放 2021 存栏得到 2022–2100 总量；GLW4 2015 八畜种密度在**国家内部**
  归一化作空间 proxy，保证国家总量守恒。
- historic 与 future 必须使用**同一套单头系数、同一空间 proxy、同一代码路径**，
  接缝处只换驱动数据，不换算法。
- 保留温度调节项，但必须补文献依据，并修掉 legacy `calculateLivestockDemand.R`
  中 `drink.map` 在畜种循环内不重置导致的残留计入 bug。
- 「SSP 畜牧产量指数 → 存栏数」是显式假设，必须写入 known limitations。

## 2026-08-14 Water-use receiving network 生成参数收紧

- 敏感性扫描（Slurm 42056448，`qa/water_use/receiving_parameter_sweep.json`）显示
  原参数 `Rsearch=3, Amin=5` 过于宽松：71.2% 的 active cell 获得 remote 水源，
  每格点平均 4.50 个，`max_Nreceiving = 44`。
- 冻结为 **`Rsearch = 2`、`Amin = 20`**（`Dmax = 50 km`、`Kmax = 5` 不变）：
  链接 2,505,414 条，覆盖 34.4% 的 active cell，每格点 3.33 个，
  `max_Nreceiving = 21`，取水距离中位数 18.5 km。
- 理由：`Amin = 5` 对源头格点而言仍只是小溪，达不到「明显更大的河道」；
  `Rsearch = 2` 保留跨分水岭够到邻谷干流的能力，`Rsearch = 1` 会退回 legacy 的紧邻几何。
- delta→流域出口链接叠加在 top-5 之上，因此 `wu_receiving` 维度为 **6 层**（用户已接受）。
- 该参数可在 demand forcing 建成后按「需求所在位置的覆盖率」复核；重新生成仅需约 1 分钟。

## 2026-08-17 Pumping capacity：直接沿用 datad002 产品，不重建

- 正式 human-impact run 使用
  `/lustre/backup/WUR/ESG/marin052/pumpingCapacity/fixed/output/pumpingCapacity_1979-2100_ssp{126,370}.nc`
  （月度，1979–2100，1464 步，单位 `m3 day-1`）。
- **该产品不是本项目重建的。** 需求加权分配算法（IGRAC 区内 p95 截断 + 稳健分母）
  由 `datad002` 的同事设计与实现，源码在
  `/lustre/nobackup/WUR/ESG/datad002/WWFpumpcapfix/`。
  本项目只做重新打包、校验与发布，**不改动任何数值**。
  所有验收文档与 known limitations 必须显式声明这一点。
- 已核验通过：318 个 IGRAC 区的区域总量守恒（比值在所有分位上恒为 1.014）、
  单位为 m³/day、时间轴完整。
- 已知限制：`regional_abstraction_limit.nc` 原始数据只到 2015，
  2016–2100 的 aquifer cap 固定在 2015 年水平。
- `pumping_capacity` **不再放进 VIC water-use 参数文件**（VIC 与 MODFLOW 都不读它）。

## 2026-08-17 Livestock 未来期驱动：v1 保持 2021 年存栏（待用户确认）

- FAOSTAT 国家存栏（1961–2024，207 国，8 畜种）已下载、清洗、验证完成，
  历史期驱动到位（见 `docs/WaterUse_livestock方法建议.md` §6.1）。
- **SSP 畜牧产量数据不可得**：旧版 SSP Database v2.0 的公开下载已关闭；
  用户登录现任 SSP 门户（v3, 2024）确认其中没有 livestock 变量。
- 建议 v1 对 2022–2100 保持 2021 年存栏不变，并在 known limitations 中写明
  「未来期 livestock 需求不含社会经济路径差异，SSP126/SSP370 的差异仅来自气温」。
- 理由：C′ 的主要科学增益（真实存栏驱动、真实年际变化、接缝同法）在 1979–2021
  已由 FAOSTAT 完全实现；第一套正式 historical run 自 1979 年起，不依赖 SSP；
  livestock 仅占全球取水 1–2%。

## 2026-08-17 Livestock v1 冻结与常数出处

- 用户确认：**2022 年后畜群存栏保持 2021 年水平**（v1）。known limitations 必须写明
  「未来期 livestock 需求不含社会经济路径差异，SSP126/SSP370 差异仅来自气温」。
- legacy 常数出处已追到：**Mekonnen & Hoekstra (2012), Ecosystems 15:401-415**
  （drinking 1.1% + service 0.8% of 2,422 Gm3/yr = 46 Gm3/yr；legacy 合计 48.2，
  service 项 19.58 vs 19.4 吻合到 1%）。原始实现是 Droppers 的
  `saveLivestockDemand.R`，Marin 两版为其移植。
- **发现 Marin 移植时静默改变了归一化语义**：Droppers 让水牛/马与牛共用速率
  （对应 M&H 把水牛并入 beef cattle、驴骡并入 horses），Marin 改成每个畜种用自身
  总数归一化，使该组总量从约 2.7 升到 7.0 km3/yr，马的 service 速率达 116 L/头/天。
  这很可能是 2014/2015 接缝 1.97 倍跳变的成因之一。
- v1 采用**显式单头系数**（m3/头/年，基于 M&H 2012 并保留其畜种分组），
  不再使用「全球总量 ÷ 全球头数」的隐式归一化。
- 温度调节项系数出处未追到，暂标为待定。

## 2026-08-17 Livestock 系数与拆分（已冻结）

- **单头系数**采用 Chapagain & Hoekstra (2003) Value of Water Research Report No. 13
  的 Table 3.8（drinking）与 Table 3.9（service），L/头/天，分 industrial / grazing。
  报告已存本地：`data/raw/water_use/literature/`。
  配置：`configs/water_use/livestock_water_coefficients_ch2003.yaml`。
- **v1 不使用温度调节项**：legacy 的温度三元组不在 CH2003 中，出处未能追到。
  若将来需要温度依赖，须改用有出处的关系重建。
- **肉牛/奶牛用 FAOSTAT `Milk Animals`（element 5318）拆分**，
  `dairy_share = MilkAnimals / CattleStock` 截断到 [0,1]。
  全球 2015 年泌乳牛 2.695 亿，占牛群 18.6%。
- **养殖系统 v1 统一取 mixed**（industrial 与 grazing 的均值，CH2003 自身的约定）。
- **端到端验证通过**：CH2003 系数 × FAOSTAT 存栏得 1996–2005 约 49 km3/yr，
  对比 Mekonnen & Hoekstra (2012) 的 46 km3/yr 偏高约 6.5%，
  差异来自养殖系统权重的简化。

## 2026-08-17 Livestock 产品发布 v1.0.0_20260817

- 产品：`outputs/water_use/livestock/v1.0.0_20260817/`，1979–2100 逐年 5′ `mm/day`，
  122 个文件，489 MB。
- **forcing 频率改为 `YEAR`**（legacy 为 `MONTH`）：v1 无温度调节项，年内无变化，
  月度文件只是把同一值重复 12 次。每文件 1 个时间步、CF 合法 units、显式 calendar。
- 守恒验证：逐年最大相对误差 3.5e-4，未映射国家总量 0。
- 量级验证：1996–2005 约 49 km3/yr vs Mekonnen & Hoekstra (2012) 的 46，偏高 6.5%。
- 新增基础产品：`country_fractions_5min_nogl.nc`（245 国、fractional coverage、UN M49），
  可供 domestic/industrial 等其他 sector 复用。
- 尚未做 VIC smoke test；`LIV_GROUNDWATER` / `LIV_CONSUMPTION` 未重建。
# 2026-08-17: Version A Option 2 bounded VIC conservation pilot

- Accept the 2020 Ganges-plain 4x4 O1/O2 run as a bounded numerical-
  conservation pass, not as global scientific acceptance. Both experiments
  use the same Option2-union static parameter, meteorology and monthly canopy;
  only monthly `coverage` differs.
- Maximum absolute energy residual is `3.0562e-6 W m-2` for O1 and
  `1.9540e-6 W m-2` for O2. Maximum absolute water residual is
  `1.9804e-6 mm` for O1 and `2.1297e-5 mm` for O2. These results do not show
  energy or water non-conservation caused by crop-to-barren transfer.
- Retain Option 2 as sensitivity-only pending regional and multiyear tests.
  It produces material hydrologic and energy-partitioning differences, and the
  O2-O1 shortwave month-boundary change is `1.945` times the non-boundary p99.
- Expand the static allocation union and class-16 monthly vegetation-history
  coverage over every seasonal-fallow footprint before global O2 production.
  The pre-pilot bundle allocated class 16 only over annual barren union and
  correctly failed when monthly forcing introduced unallocated class-16 Cv.

## 2026-08-17 Yan et al. (2022) 取水量：仅作交叉校验，不进入生产链

- 数据集与人口 proxy 同源（Sci Data 9, 640；figshare 19387406）。
  本地已取 `Country_W_Data.zip` + 两个来源清单（未下载 902 MB 格点版），
  存于 `data/raw/water_use/yan2022/`。
- **不能替代 ISIMIP**：(1) 只有总取水量、无部门拆分；(2) 只到 2020、无 SSP 情景；
  (3) 118/198 国取自 FAO AQUASTAT，与 ISIMIP 模型的率定来源重叠，不独立；
  (4) 57 国无任何来源标注，数值全由人均法重建。
- **登记为国家级总取水量的量级/趋势交叉校验源**，须待 domestic + industrial +
  irrigation 三项齐备后使用，且应排除 57 个无来源国家。
- 单位为 **1e4 m3**。换算后全球 2010 年 4,111 km3/yr（参考 ~3,900–4,000），
  India 663 / China 602 / USA 490 km3/yr（参考 ~760 / ~600 / ~480），量级合理。
- domestic / industrial 正式源仍为 ISIMIP3a histsoc + ISIMIP3b SSP（决策不变）。

## 2026-08-17 人口 proxy：数据集已溯源，legacy 处理方式经实测正确

- proxy 数据集为 **Yan et al. (2022), Sci Data 9, 640**（与取水量同源），
  1 km、1960–2020、逐年、六洲分幅、人口仅分布在人造地表上。
  2000 年全球合计 6.013e9（实际 6.14e9，覆盖 98%）。**可引用，无需替换。**
- **更正两条先前的错误判断**：
  1. `gdalwarp -r bilinear` 并非缺陷。源数据物理量是**密度**（人/km²），
     bilinear + `× cellarea` 组合实测守恒到 **99.62%**；
     改用 `-r sum` 反而会重复乘面积（实测只剩 55%）。**沿用 legacy 做法。**
  2. `gdalbuildvrt` 六洲拼接无重叠：实测 48,603 个有人口格点中，
     来自一个以上大洲的为 **0**。不会丢失或重复。
- **唯一必须修的环节**：人口只落在建成区，30′ 单元内无建成区时
  `pop_scale` 为 NaN，被 `setmisstoc,0` 归零 ⇒ domestic 2014 年丢 2.73%。
  重建时改用 livestock 已验证的「proxy 全零回退面积均分」策略。
- 亚洲瓦片为 Robinson（非等积）投影，需在文档标注。
- 待办：2021 年及以后的人口 proxy 来源（数据集止于 2020）。

## 2026-08-18 domestic / industrial 1979–2021 重建完成

- 产品：`outputs/water_use/sectors/v1.0.0_20260818/`，385 MB，214 个文件。
  domestic + industrial 的 demand 与 consumption_fraction，1979–2021 逐年，
  `YEAR` 频率、每文件 1 步、CF 合法时间轴。附 5′ 人口 proxy（1979–2020）。
- **人口 proxy 重投影改用 `-r sum`**：legacy 的 `bilinear + ×面积` 在非等积的
  Asia（Robinson）瓦片上高估 11.7%，全球偏高约 7%。实测 `-r sum` 对 Albers 与
  Robinson 两类投影均精确守恒（100.00%）。新 proxy 全球人口为 UN 参考值的 97.7–98.8%。
- **阻断性检查通过**：每个有 active 子格的 0.5° 父格守恒残差为 **0.0**。
  legacy 的 `setmisstoc,0` 静默丢弃路径已消除——43 年合计救回
  domestic 352.0 km3、industrial 367.6 km3。
- 剩余损失仅为 domain 裁剪（父格无任何 active 子格），约 1 km3/yr，逐年单独记账。
- 2021 年沿用 2020 年人口图（数据集止于 2020），已记录。
- 待办：SSP 期（2022–2100）、gwfrac、VIC smoke test。

## 2026-08-18 sectoral gwfrac 重建完成（1979–2021）

- 产品：`outputs/water_use/gwfrac/v1.0.0_20260818/`，87 MB，173 个文件。
  domestic / industrial / irrigation / livestock 四个 sector。
- 来源：WaterGAP 0.5° `Arc_ID` 表（`G_FRACTGW_{DOM,MAN,IRRIG}.txt`，67,420 陆地格）。
  **源数据无时间维**，各年文件内容相同。
- 相对 legacy 的改动：向量化 Arc_ID join（原为 67,420 次 R 循环）；
  用**有界最近邻扩张**（≤12 步、逐步记账）替代无约束的 `cdo fillmiss`；
  扩张仍未覆盖的 248 个父格填**全球均值**而非 0（0 等于断言 100% 地表水）。
- 与 legacy 一致性：domestic 均值 0.3483 vs 0.3484，仅 0.16% 的格点差异 >0.01。
- **irrigation 不作 forcing**：VIC 从 `IRRIGATION_PARAMETERS` 读静态二维场
  （`irr_init.c:144-156`）。已单独输出 `irrigation_groundwater_fraction_static_5min.nc`。
- **待用户决策**：livestock gwfrac 目前沿用 legacy 的 0（100% 地表水）。
  WaterGAP 无 livestock 表；牧区实际大量用地下水，此设定可能高估干旱区地表取水。
  工具已支持 `--livestock-policy domestic` 借用 domestic 占比。
- 未确认：WaterGAP 表的版本与上游文献引用。

## 2026-08-18 SSP 期补齐，1979–2100 时间序列完整

- 产品：`outputs/water_use/sectors/v1.1.0_20260818/`（1.5 GB，846 个文件）与
  `outputs/water_use/gwfrac/v1.1.0_20260818/`（246 MB，489 个文件）。
  histsoc 1979–2021 + ssp126/ssp370 2022–2100，domestic 与 industrial 各含
  demand 与 consumption_fraction；gwfrac 四个 sector 全期。
- **SSP 期的亚 0.5° 人口 proxy 冻结在 Yan et al. 2020**，而不是改用
  GPWv4 2015 + ISIMIP SSP 30′（legacy 做法）。理由：两种方案的亚父格形态都是
  静态的，用同一份 proxy 可使 2021/2022 接缝**不含 proxy 切换**，
  且全期只用一个可引用的 proxy。
- 守恒：全部 6 组（2 sector × 3 experiment）**父格残差均为 0.0**。
- **2021/2022 接缝步降幅度较大，本版本未做偏差订正**：
  | sector | histsoc 2021 | ssp126 2022 | ssp370 2022 |
  |---|---|---|---|
  | domestic | 640.8 | 517.9（−19.2%） | 584.9（−8.7%） |
  | industrial | 1096.3 | 796.3（**−27.4%**） | 949.4（−13.4%） |
  成因是 ISIMIP3a histsoc 与 ISIMIP3b SSP modelavg 是两套不同产品
  （2015 年二者相差仅约 3%，但 histsoc 在 2015–2021 增长更快，差距累积）。
  用户已表示接缝「跳就跳吧」，故按原样发布；若后续需要，可加乘性偏差订正
  把 SSP 序列锚定到 histsoc 的 2021 端点。
- SSP 的 consumption 取自 `*wc_2015soc_*`，**不随情景变化**，仅 withdrawal 有情景差异。

## 2026-08-18 用户决策（第三批）

- **livestock gwfrac 维持 0**（100% 地表水，沿用 legacy）。已知限制照旧记录。
- **2021/2022 接缝的偏差订正：不做**，按原样保留步降。

## 2026-08-18 完整 water-use forcing 的 VIC smoke test 通过

- Slurm array 42085811，2010-01-01…03，全球 5′，32 MPI，挂载全部 9 条 water-use
  forcing + 新的 receiving network 与 water-use decomposition。
- **GWM=TRUE**（保留外部 baseflow）11m26s、exit 0、0 ERROR；
  **GWM=FALSE**（关闭 ROUTING_FORCE，gwfrac 生效）29m53s、exit 0、0 ERROR。
- **水量闭合未因 water use 变差**：`OUT_WATER_ERROR` 的 max/mean/超阈格点数
  与「需求为 0」的基线运行完全相同（0.1048 / 1.79e-05 / 16,577）。
- **forcing 确实被应用**：同配置下对比无需求基线，78.1% 的格点河道流量发生变化，
  全球净效应为负（取水），局地正值来自回流与 remote withdrawal 调配。
- 注意：GWM=TRUE 与 GWM=FALSE 的流量量级不可直接比较，两者同时改了 ROUTING_FORCE。
- 遗留：仅 3 天、未测 restart；IRRIGATION=FALSE（irrigation 参数未重建）；
  SSP 期 forcing 未单独 smoke；NONRENEWABLE_WITHDRAWAL 分支未测。

## 2026-08-18 irrigation 参数候选（他人产出）复核结论

> **已由下节的口径核查废止。** 本节保留为审计过程记录；其中
> “`irrigation_efficiency > 1` 正确”和“质量可用”的判断不得作为生产依据。

- 文件：`outputs/human_impact/irrigation_parameter_candidate_v1/irrigationParameters_5min_candidate_v1.nc`。
- **结构符合 VIC 源码要求**：`irr_class` 维度 + `veg_class`/`paddy`/
  `groundwater_fraction`/`irrigation_efficiency`。`irrigation_offset` 仅在
  `OFFSET_IRRIGATION=TRUE` 时需要（当前 FALSE），缺失不构成阻碍。
- 本项目独立复核：网格与 domain 完全一致、active 格点 100% 覆盖、无 fill/NaN；
  `groundwater_fraction` 均值 0.2556 与本项目 WaterGAP 版本**完全一致**
  （仅 0.18% 格点差 >0.01，同源不同填补）；
  `irrigation_efficiency` 1.389–4.348，是**乘在 demand 上得 withdrawal 的倍率**
  （`irr_use.c:87-88`），>1 正确，对应效率 23%–72%。
- 其自带 QA manifest 13 项检查全过，但这些检查未覆盖 efficiency 与 VIC
  消费/回流计算的语义契约，因此不能据此判定 v1 可用于生产。
- **唯一缺口**：`integration_smoke` 为 `deferred`，标注
  `required_before_run_config_switch`。本项目已建成 smoke 框架，
  可直接补跑 `IRRIGATION=TRUE + WATERUSE=TRUE`。

## 2026-08-18 irrigation efficiency 口径问题与修正副本

- **发现**：`irrigation_parameter_candidate_v1`（他人产出）与 Marin 的 legacy
  `irrigationParameters.nc` 的 `irrigation_efficiency` 均为 1.389–4.348，
  存的是「取水/需水」= 1/效率（两文件的 long_name 自述如此）。
  而 VIC 有两处用法都要求 (0,1]：
  `irr_use.c:95` 的 `demand *= (1/efficiency)`，
  与 `irr_use.c:103` 的 `consumption_frac = efficiency`
  （`wu_run_local.c:292` 用它算 `returned = withdrawn*(1-consumption_frac)`）。
- **实证**（Slurm 42086803，2010-07-01…10，全球冷启动 A/B）：
  源值 consumed/withdrawn = 1.3519、returned/withdrawn = −0.3519、
  **415,091 个格点回流为负**；取倒数后为 0.5266 / +0.4734 / **0 个负格点**。
  两组 `OUT_WATER_ERROR` **完全相同** ⇒ 该缺陷对 VIC 的水量诊断是**静默的**。
- **产出**：`outputs/human_impact/irrigation_parameter_candidate_v2_efficiency_corrected/`
  —— 仅对 `irrigation_efficiency` 取倒数，其余变量逐格不变，
  由 `tools/build_irrigation_efficiency_correction.py` 生成，不修改源文件。
- **影响**：Marin 已完成的 human-impact 运行使用同一 legacy 口径，
  灌溉取水被低估、灌溉回流为负，且无任何告警。
- **处理决定**：采用数据侧修正，现行候选为 v2；v1 仅保留作来源与差异审计，
  不得用于 VIC 运行配置。v2 在完成正式 integration smoke 前保持 candidate 状态，
  不 promote。

## 2026-08-18 irrigation efficiency 口径冻结为 [0, 1]

- 用户已与 `candidate_v1` 的作者确认：**`irrigation_efficiency` 一律采用 [0, 1] 口径**
  （每单位取水中被作物用掉的比例），与 VIC `irr_use.c:95`、`irr_use.c:103` 的
  两处用法一致。**不再使用「取水/需水」的倒数口径。**
- 修正**在数据侧**进行，不改源码。
- 该约定已写成可执行检查：`src/vic_parameter/irrigation_parameters.py`
  的 `validate_dataset()` 拒绝任何 >1 的 efficiency 并输出诊断；
  `tools/build_irrigation_efficiency_correction.py` 写出前强制调用。
  测试见 `tests/test_irrigation_parameters.py`（13 项）。
- 现存文件检查：`candidate_v2`（本项目修正版）通过；
  `candidate_v1` 与 Marin 的 legacy 文件均不通过（全域 >1）。
- **后续任何 irrigation 参数产品都必须通过该检查才能发布。**
