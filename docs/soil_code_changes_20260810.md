# Soil parameterization code changes, 2026-08-10

## Scope

This change set develops and audits the 5 arc-minute VIC image-driver soil
parameterization workflow. It does not modify the archived VIC products under
the parent project and does not add generated NetCDF candidates to Git.

## Scientific routes

- SoilGrids 2.0 predictors are aggregated from the 250 m source to the 5 arc-minute
  target grid before applying the continuous Cosby/Campbell transfer functions.
- The historical FAO/WISE route is retained as a prior and gap-fill route. Historical
  Cosby compatibility uses the archived 11-row class table, not the later 12-class
  documentation table.
- The production route is named for its data and method rather than for a person:
  SoilGrids2-Cosby-residual.
- Unresolved island and coastal cells use explicitly flagged climate-band defaults.
  Nauta/MPR values are not mixed into this route.

## Hydraulic parameters and residual moisture

- Texture, bulk density, porosity, Campbell exponent, bubbling pressure, field
  capacity, wilting point, saturated conductivity and quartz fraction are generated
  with explicit units and provenance flags.
- Residual moisture follows the Cosby/Campbell retention curve convention used by
  the audited MPR implementation; it is not set to zero.
- VIC constraints enforce, on every active layer-cell:

  `resid_moist < Wpwp_FRACT * porosity`

  `Wpwp_FRACT < Wcr_FRACT <= Wfc_FRACT`

- Corrections are counted in NetCDF global attributes. The accepted v10 tiles contain
  6,999 wilting-point corrections and zero additional critical-moisture corrections.

## Soil depth and baseflow

- Layer depth follows the historical Nijssen/VIC model-effective-depth approach.
  The third layer is derived from an effective storage target and is explicitly
  documented as tunable rather than observation-based bedrock depth.
- Baseflow semantics are explicit for the image driver. `Ds`, `Dsmax`, `Ws` and `c`
  remain overloaded file variable names whose physical meaning depends on the
  `BASEFLOW` option.
- The current coupled template uses `BASEFLOW NIJSSEN2001` and `GWM TRUE`. With GWM
  enabled, the conventional VIC baseflow parameters are retained for compatibility
  but do not control the groundwater flux.

## Production and NetCDF handling

- Global work is split into 303 active 10-degree tiles and submitted through Slurm.
- Candidate stages use distinct directories and refuse to overwrite existing files.
- NetCDF writes are atomic and use NetCDF4 lossless compression, shuffle and explicit
  chunking/fill conventions.
- SHA-256 files and machine-readable QA reports are produced for formal candidates.
- The global assembler now replaces `resid_moist`; earlier assembly code accidentally
  retained that variable from the non-soil template.
- The v10 global product preserves source flags, gap-fill distance, depth/baseflow
  provenance and per-variable valid-fraction fields.

## Verification status

The accepted global v10 QA report is
`manifests/soil/soilgrids2_cosby_residual_image_driver_candidate_v10/global_qa_v2.json`.
It reports:

- `ok: true`;
- 2,188,551 active cells;
- no schema omissions or non-soil template changes;
- no active missing values or inactive fill contamination;
- no density, depth, moisture-order or residual-moisture violations;
- maximum `max_moist` closure error of 0.000316 mm;
- maximum `init_moist` closure error of 0.000061 mm.

VIC image-driver job 41967927 completed global cold-start initialization, one model
timestep and finalization without a soil error. Its Slurm wrapper subsequently failed
because the inherited `AGGFREQ NMONTHS 1` produced no file for a one-day run. The v2
smoke wrapper uses `AGGFREQ NDAYS 1` and `OMP_NUM_THREADS=1` to produce a formal result
checksum and success marker.

## VIC executable provenance

- Source checkout: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
- Current source HEAD: `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
- Smoke executable commit identifier: `05da81d9772b91374a142300014a592e853c383c`
- Embedded executable state: `VIC-WUR.3.0.0-17-g05da-dirty`

Changes between those commits affect MODFLOW pumping, routing diagnostics and plugin
code, not image-driver soil reading or `vic_init.c`. The binary/source distinction is
therefore recorded rather than silently treating the executable as the current HEAD.

## Excluded artifacts

Generated NetCDF candidates, downloaded raw data, logs, figures, diagnostics,
intermediate rasters and run-generated QA directories remain outside this commit.
