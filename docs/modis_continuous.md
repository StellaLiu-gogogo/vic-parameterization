# Continuous MODIS products: pinned inputs and provisional QA policy

> Status updated 2026-07-30. The strict and usable QA branches remain intentionally available until multiyear comparisons support a final scientific choice.

## Pinned Collection 6.1 inputs

The production period is 2003-2022. Real HDF4 granules from `h18v03` on
2003-01-01 were opened before defining the decoder.

| Quantity | Product and cadence | Science layer | Native decoding |
|---|---|---|---|
| LAI | MCD15A2H, 8-day, 500 m | `Lai_500m` | stored uint8 times 0.1 |
| FPAR diagnostic | MCD15A2H | `Fpar_500m` | stored uint8 times 0.01 |
| Shortwave albedo | MCD43A3, daily 16-day window, 500 m | `Albedo_BSA_shortwave` and `Albedo_WSA_shortwave` | stored int16 times 0.001 |
| NDVI | MOD13A1, 16-day, 500 m | `500m 16 days NDVI` | stored int16 divided by 10000 |

The MOD13 HDF attribute calls 10000 a scale factor, unlike the multiplicative
CF-style attributes in MCD15A2H and MCD43A3. Decoding is therefore pinned per
product and layer; a generic `raw * scale_factor` operation is forbidden.

## QA variables verified in the files

- MCD15A2H: `FparLai_QC` plus `FparExtra_QC`. The first contains MODLAND,
  sensor, dead-detector, cloud-state, and SCF confidence bits.
- MCD43A3: `BRDF_Albedo_Band_Mandatory_Quality_shortwave`, paired with both
  shortwave albedo layers.
- MOD13A1: `500m 16 days VI Quality` and the simpler
  `500m 16 days pixel reliability` layer.

Two masks will be retained during QA development:

1. strict: best/main-algorithm retrievals only;
2. usable: includes documented lower-confidence retrievals but excludes fill,
   cloud-contaminated, snow/ice where relevant, and failed retrievals.

No final choice between these masks is made until maps and coverage statistics
from representative tropical, arid, high-latitude, coastal, and seam tiles have
been reviewed. Outputs must retain valid-area fraction, observation count, and
the fraction rejected by QA.

## VIC vegetation-class conditioning (confirmed from Dropper's source)

The final VIC field is not a two-dimensional grid-cell albedo. It has dimensions
`veg_class, month, lat, lon` (the R source writes the equivalent order
`lon, lat, veg_class, month`). Dropper's spatial aggregation assigns every
native MODIS pixel to its native land-cover class and accumulates albedo sums
and weights separately for each target cell, class, and month. LAI and NDVI use
the same class-conditioned structure.

Consequently, a two-dimensional MODIS aggregation is diagnostic only. The
production workflow must combine co-registered MCD12Q1 class labels with each
MCD15A2H, MCD43A3, and MOD13A1 observation before spatial aggregation. It must
never compute one grid-cell mean and copy it across vegetation classes.

Dropper explicitly selected `Albedo_WSA_shortwave`, not BSA, then used the LAI
QC-derived weights and reduced otherwise-valid lower-quality MCD43 retrievals
to a small weight. The new workflow will reproduce WSA as the legacy baseline,
while retaining BSA only as a scientific sensitivity alternative if warranted.

Missing class-month values also require explicit treatment. Dropper first used
circular adjacent-month interpolation and then class-specific Gaussian spatial
filling, with a much wider second pass. Its final fallback set remaining active
class cells to zero. We will reproduce the intent but not silently retain that
zero fallback: remaining gaps and every fill stage will be mapped and counted
before a final policy is selected.
