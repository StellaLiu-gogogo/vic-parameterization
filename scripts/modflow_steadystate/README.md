# MODFLOW 6 steady-state workflow (rebuilt 2026-08)

Rebuilt from the audited historical implementations; audit report:
`docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md`.

## Pipeline

```
HydroSHEDS 30" DEM
  -> recompute_floodplain_surfaces.py   (one-off; min_dem + Z0_floodplain "v2",
                                         replaces the misaligned PCR-GLOBWB surfaces)
30-yr VIC-WUR daily routed discharge
  -> bankfull_preprocessing.py          (Slurm: slurm/mf_bankfull_preprocessing.slurm)
  -> bankfull product (+ QA JSON)
  -> mf6_steady_state.py                (Slurm: slurm/mf_steady_state_global.slurm)
  -> gwl / wtd / baseflow / riv_drn_params NetCDFs + budget report JSON
```

Production configuration (decided 2026-08-23 after a five-variant global
comparison, see audit doc §5c): `--surfaces v2 --top-source dem --icelltype 0
--dvclose 0.1` — all defaults. The `_wtd.nc` output carries
`wtd_landsurface` and `cpr_valid` for the capillary-rise coupling.

## Key decisions (confirmed 2026-08-22)

- Bankfull = daily annual-maxima series + empirical Weibull, RP = 1.5.
  Placeholder input: `bankfull_discharge_daily_1979_2018.nc` until the final
  30-year product is ready (swap paths at the top of `mf6_steady_state.py`).
- Active domain = VIC `vic_global_5min_domain_nogl.nc` (no Greenland,
  2,188,551 cells); MODFLOW ibound is rebuilt from it every run.
- `icelltype = 0` (confined/linear, PCR legacy). `--icelltype 1` available
  for an unconfined test (expected to struggle to converge).
- IMS closure tightened to `dvclose = 0.1 m` (legacy was 50 m).
- Small rivers (bankfull width < 30 m) stay as drain-style RIV entries
  (stage == bed == surface), the inherited PCR-GLOBWB design; semantics are
  documented in the module docstring of `mf6_steady_state.py`.
- Flat large rivers: slope is floored at 5e-5 instead of silently dropping
  the RIV entry (behavior change vs. the 07 notebook; affected cell count is
  reported in the run diagnostics).
- No STO package -> true steady state (the isimip3b-era notebooks
  accidentally ran a 1-day transient).

## Smoke test

```
python scripts/modflow_steadystate/mf6_steady_state.py \
    --output-root /path/to/testdir --tag smoke --subset 45,52,-5,10
```

Subset edges become no-flow boundaries; subset runs are for mechanics/QA
only, not science.
