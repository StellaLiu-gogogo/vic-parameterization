# Soil parameter phase-1 audit

> Scope
>
> This document records the current evidence-based audit of the two candidate VIC soil parameterization lines, with emphasis on the image driver semantics and the scientific usability of the Nauta VIC-MPR product.
>
> Authoritative VIC source tree used for semantic tracing:
> `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
>
> - repository: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> - branch: `modflow_coupled`
> - commit: `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`

## 1. Current semantic finding

The current VIC image driver reads the soil NetCDF variables `Ds`, `Dsmax`, `Ws`, and `c` directly, but when `BASEFLOW = NIJSSEN2001` is selected, these values are internally converted during initialization before entering the runtime ARNO baseflow equation.

That means:

- file variable names stay `Ds/Dsmax/Ws/c`
- runtime meaning changes with the `BASEFLOW` option
- the same variable name can carry different physical semantics depending on the chosen algorithm

This is the core reason a file-level existence check is not sufficient.

## 2. Nauta VIC-MPR product audit

Candidate final product:

`/lustre/nobackup/WUR/ESG/nauta008/projects/vic-mpr/workdir/04_priori/042_params/vic/vic_params_priori_5m_global.nc`

### 2.1 What it is

- Global 5 arc-minute grid
- Latitude range: `-55.9583333333333` to `83.9583333333333`
- Longitude range: `-179.958333333333` to `179.958333333333`
- Dimensions:
  - `lat = 1680`
  - `lon = 4320`
  - `nlayer = 3`
  - `veg_class = 14`
  - `month = 12`
  - `root_zone = 3`

The workflow and parameter templates show that the MPR workflow is explicitly configured for `BASEFLOW = NIJSSEN2001`.

### 2.2 Scientific completeness

The file contains the expected VIC soil variables for the current image driver:

- `infilt`
- `Ds`
- `Dsmax`
- `Ws`
- `c`
- `expt`
- `Ksat`
- `init_moist`
- `phi_s`
- `elev`
- `depth`
- `avg_T`
- `dp`
- `bubble`
- `quartz`
- `bulk_density`
- `soil_density`
- `Wcr_FRACT`
- `Wpwp_FRACT`
- `Wfc_FRACT`
- `rough`
- `snow_rough`
- `annual_prec`
- `resid_moist`
- `fs_active`

So, at the variable-completeness level, the candidate is close to a full image-driver soil file.

### 2.3 Metadata and schema problems

The header audit shows several metadata defects and semantic ambiguities:

- `Ws:units = ",mm"` is malformed
- `init_moist:standard_name = "depth"` is wrong
- `phi_s:standard_name = "depth"` is wrong
- `Cv` uses `eulaVlliF_ = NaN` instead of a normal `_FillValue`
- `Ds`, `Dsmax`, and `Ws` are described as Nijssen parameters in the header, but the current VIC image driver still reads the same variable names and then converts them internally if `BASEFLOW = NIJSSEN2001`

These are not just cosmetic issues. They are exactly the sort of problems that can make a file look valid while still being semantically dangerous.

### 2.4 Candidate conclusion

Current provisional classification:

- not “directly usable as-is”
- likely “repairable with small format/metadata cleanup”

Reason:

- the core soil variables are present
- the 5′ global domain is correct
- the product is clearly built for the current image-driver workflow
- but there are metadata defects and vegetation append contamination risk in the assembled file

I do not yet classify it as fully production-ready until:

- the exact soil-only extraction is verified
- the bad attributes are corrected
- run_cell / domain coherence is checked against the current active mask
- a VIC image-driver initialization smoke test passes

## 3. Dropper 0.5° soil/baseflow trace

Relevant legacy source:

`/lustre/backup/WUR/ESG/dropp001/VIC_support`

Key scripts:

- `Scripts/Transform/Parameters/CreateBaseflowMap_Nijssen_0.5deg.R`
- `Scripts/Transform/Parameters/CreateSoilMap_Nijssen_0.5deg.R`
- `Scripts/Transform/Parameters/CreateVICParameters_Nijssen_0.5deg.R`

### 3.1 What the legacy workflow does

The legacy workflow reads:

`../../../Data/Primary/Nijssen2001/0.5deg/global_soil_param_new`

and explicitly writes:

- `D1`
- `D2`
- `D3`
- `D4`

into the transformed baseflow maps.

The generated soil workflow also keeps the classic soil variables in the same historical Nijssen naming convention.

### 3.2 Scientific meaning

The legacy scripts confirm that the historical 0.5° product was built around Nijssen-style baseflow semantics rather than a modern explicit ARNO file schema.

That means the historical route and the current image-driver route are only comparable if:

- the selected VIC `BASEFLOW` option is known
- the file variables are interpreted under the correct semantic convention
- any new 5′ product preserves the same transfer logic, not just the same variable names

## 4. Working conclusion for route selection

### Nauta route

Current status:

- candidate product exists
- scientifically close to the target
- needs metadata repair and a stricter validation pass

### Dropper route

Current status:

- source logic is traceable
- legacy baseflow semantics are explicit
- a 5′ remake should be built from the original soil predictors, not by interpolating 0.5° output

### Provisional recommendation

Use the Nauta product as the closest MPR candidate for extraction and audit, while rebuilding the Dropper-compatible route from source predictors as the second scientifically independent soil line.

The final decision still depends on:

- mask/domain QA
- baseflow semantic QA
- VIC initialization smoke test
- comparison of the recovered soil distributions
