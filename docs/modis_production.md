# MODIS continuous vegetation production design

> Status updated 2026-07-30. The production framework now passes 50 tests; LAI/NDVI multiyear aggregation and the 2003 albedo retry/dependency chain are the active runs.

## Scope

Production covers 2003–2022 on 288 MODIS tiles and creates class-conditioned
monthly LAI, shortwave white-sky albedo, NDVI, and derived fcanopy. The frozen
compact work plans contain 240 calendar months and 69,120 tile-month batches
per source product.

## Bounded batch contract

Each batch is one `product/year/month/tile`. It must:

1. freeze exact CMR granule identities for that batch;
2. download into an isolated resumable cache;
3. verify identity, count, size, and absence of partial files;
4. aggregate native science and QA pixels jointly with native MCD12 LC_Type2;
5. combine observations with `calendar overlap days × valid subcell count`;
6. atomically write compressed monthly output, map, and JSON QA report;
7. emit a deletion candidate manifest only after output validation.

No production workflow automatically deletes raw files.

## Calendar weighting

- MCD43A3 is daily and contributes one day per valid daily retrieval.
- MCD15A2H nominal eight-day composites are split at month boundaries.
- MOD13A1 nominal sixteen-day composites are split at month boundaries.
- The final composite of a calendar year is clipped at January 1 of the next
  year, so leap and non-leap years close exactly.

For example, July 2003 MCD15A2H uses DOY 177, 185, 193, 201, and 209 with
overlap days 3, 8, 8, 8, and 4. Every month is tested to close to its exact
calendar length.

## Static and dynamic outputs

- Dynamic: a strict continuous monthly axis from January 2003 through December
  2022 (240 months).
- Static: 12 calendar-month climatologies. Each source month is weighted by
  its accumulated valid subcell-days, not averaged equally across years.
- Missing or duplicate months are fatal assembly errors.

## QA

Physics gates currently enforce LAI 0–10, WSA albedo 0–1, NDVI -0.2–1, and
fcanopy 0.01–1. Coverage remains a reported metric rather than a silent fill.
Every production stage writes class maps and JSON statistics. Filling is a
separate, traceable stage.

The framework test suite currently passes 50 tests. The environment emits one
pre-existing NumPy binary-size runtime warning while exercising NetCDF, but
the atomic compressed-write test succeeds; this warning remains recorded for
dependency cleanup before final production publication.

## Full-year pilot status

The first complete seasonal pilot uses tile `h18v03` in 2003. Frozen input
counts and sizes are:

- MCD15A2H: 46 granules, 0.35 GiB;
- MOD13A1: 23 granules, 0.92 GiB;
- MCD43A3: 365 granules, 32.78 GiB.

LAI and NDVI have completed download verification and monthly aggregation.
Both strict and usable QA tiers remain in the pilot NetCDFs. All 12 months pass
their physical-range gates. LAI strict finite coverage ranges from 0 to 0.140
of all class-cells, while usable ranges from 0.116 to 0.141. NDVI strict ranges
from 0.046 to 0.157 and usable from 0.093 to 0.157. These denominators include
all 16 classes across the tile, including class-cell combinations that are not
present, so they are comparative diagnostics rather than land-only coverage.

Across all months, usable QA adds 176,768 LAI class-cells and 91,802 NDVI
class-cells relative to strict QA, predominantly in winter. Where both tiers
are finite, their weighted mean absolute differences are 0.337 for LAI and
0.00919 for NDVI. Linear monthly fcanopy has also been produced for both tiers.
Of usable fcanopy values, 0.757% clip to 0.01 and 7.244% clip to 1.0.

The zero strict-LAI winter month is expected retrieval behavior and shows why
the production QA tier cannot be selected from summer scenes alone. No final
LAI, NDVI, or albedo tier is fixed until global coverage diagnostics are
reviewed. The 2003 albedo pilot has completed monthly aggregation and passed
physical-range QA.

## Long-term tile and global benchmark status

Tile `h18v03` now has validated 2003-2022 dynamic (240-month) and static
(12-month support-weighted climatology) LAI, NDVI, and linear fcanopy products.
The corresponding 2004-2022 albedo raw archive is downloading.

The global 2003 LAI/NDVI inventories cover 288 tiles. LAI contains 13,136
granules (50.05 GiB) and NDVI contains 6,580 granules (186.68 GiB). Sixteen
`v00/v01` high-latitude tiles lack some polar-winter acquisitions in both
products; these are documented source gaps rather than download failures.
There are no empty tiles, unexpected acquisition days, or duplicate
acquisitions. Download job `41626830` verifies each of 576 product-tile
batches independently.
