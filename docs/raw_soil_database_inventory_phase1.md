# Raw soil database inventory phase 1

> Purpose
>
> This is an evidence-first inventory of candidate raw soil databases for VIC soil parameterization. It separates official, already-verified facts from route-specific assumptions that still need source-level confirmation.

## 1. Databases already confirmed as relevant

| Database | Status | Current version / source evidence | Resolution | Depth layers | Key variables | Coverage | License | Access |
|---|---|---|---|---|---|---|---|---|
| SoilGrids | Verified current ISRIC soil system | SoilGrids 2.0 / SoilGrids250m, official docs state version 2.0 and 250 m resolution | 250 m | 6 standard depths | bulk density, sand, silt, clay, coarse fragments, pH, SOC, CEC, TN, water content at pressure heads | Global | CC-BY 4.0 | Web services / WebDAV / GEE assets / soilgrids.org |
| WoSIS | Verified relevant ISRIC profile database | ISRIC official docs describe WoSIS latest dynamic service and snapshot 2023 | point profiles, not gridded | profile-based | harmonized soil profiles and properties | Global point data | Public licenses vary by record | WFS / snapshot TSV / GraphQL, depending on release |
| WISE v3.1 | Verified relevant ISRIC harmonized global profile dataset | Listed by ISRIC soil geographic databases as a core product | profile-based harmonized dataset | profile-based | harmonized soil properties for broad-scale modeling | Global | Not yet fully resolved in this audit | ISRIC data/catalog references |
| HWSD v1.2 | Verified historical global raster database | FAO soils portal lists HWSD v1.2 as 30 arc-second raster database | 30 arc-second | Harmonized soil mapping units | soil map units + linked attributes such as depth, SOC, texture, bulk density, water storage | Global | FAO/IIASA/ISRIC collaborative product; exact reuse terms need dataset-specific confirmation | FAO soils portal / archives |

## 2. Route-specific observations

### 2.1 MPR route

- The current Nauta VIC-MPR workflow explicitly uses SoilGrids 2017 in the project README and stage templates.
- The stage files also show a transfer-function workflow rather than direct copying of legacy VIC soil outputs.
- The final candidate is therefore a downstream derived product, not a raw soil database.

### 2.2 Dropper route

- The legacy Bram/Dropper scripts point to `global_soil_param_new` under `Nijssen2001/0.5deg`.
- That path is a legacy derived product and not a raw modern soil database.
- For a 5′ remake, the original soil predictors must be re-evaluated from source databases rather than interpolating the 0.5° output.

## 3. Candidate raw source families to audit next

| Database family | Likely role in VIC soil work | Current audit status |
|---|---|---|
| SoilGrids / WoSIS | Primary candidate for modern predictor-based reconstruction | Verified as relevant; version details partly confirmed |
| WISE / WISE30sec | Historical broad-scale soil transfer baseline | Relevant; version and access path need a cleaner citation chain |
| HWSD | Historical fallback / comparison baseline | Relevant; should not be assumed current-best |
| GSDE / OpenLandMap / ISRIC derivatives | Possible alternate soil source layers | Not yet verified for this project |
| GLHYMPS | Candidate hydraulic conductivity support layer | Not yet verified for this project |
| HiHydroSoil | Candidate hydraulic support layer | Not yet verified for this project |
| Pelletier depth / bedrock products | Candidate soil depth / regolith depth support | Not yet verified for this project |

## 4. Next required evidence

The next audit step should collect, for each candidate source:

- official version
- publication date
- resolution
- depth layers
- variable list
- coverage
- uncertainty products
- licensing and download mechanism
- whether the source is raw predictor data or already a derived VIC-style parameter product

Only after that can the soil route comparison be turned into a final implementation plan.

## 5. SoilGrids 2.0 official-source verification update

> Query date: 2026-08-05. Documentation pages were last updated on 2025-12-04
> (WebDAV access) and 2026-02-24 (layers/FAQ).

| Item | Verified value |
|---|---|
| Product | SoilGrids250m version 2.0, rolling release |
| Resolution | 250 m |
| Standard depths | 0–5, 5–15, 15–30, 30–60, 60–100, 100–200 cm |
| Prediction summaries | mean, Q0.05, Q0.50, Q0.95 |
| Required VIC predictors | sand, silt, clay, bdod |
| QA/uncertainty predictors | cfvo, soc, wv003, wv1500 and predictor quantiles |
| Access | anonymous WebDAV master VRT, OVR and GeoTIFF tiles under `https://files.isric.org/soilgrids/latest/data/` |
| License | CC BY 4.0 |
| Primary citation | Poggio et al. (2021), *SOIL* 7, 217–240 |

Mapped integer units require explicit decoding: texture is g/kg divided by10 to percent;
`bdod` is cg/cm3 divided by100 to kg/dm3, equivalently multiplied by10 to kg/m3;
`cfvo` is volume per mille divided by10 to volume percent; water-content layers are
`10^-3 cm3/cm3` and divide by10 to volume percent.

The official soil mask is based on ESA 2015 land cover and excludes urban, inland water,
glacier and bare-surface classes. Consequently, disagreement with the VIC active mask is
expected, especially in deserts, coasts, islands and high latitudes. Gap filling must retain
a source flag and cannot silently treat all missing cells as ocean.

Because `latest` is mutable, reproducible production requires a download-time snapshot
manifest containing every resolved layer/tile URL, HTTP modification metadata and SHA-256.
The deterministic expected-layer catalog is implemented in
`src/vic_parameter/soil/soilgrids_catalog.py`; it does not itself download global data.

Official evidence:

- https://docs.isric.org/globaldata/soilgrids/WebDav.html
- https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html
- https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_04.html
