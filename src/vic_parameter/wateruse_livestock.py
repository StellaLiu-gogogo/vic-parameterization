"""National livestock head counts from the FAOSTAT bulk production dataset.

Two traps in the raw bulk file have to be handled explicitly:

* poultry (chickens, ducks) is reported in ``1000 An`` while the mammals are in
  ``An``, so values cannot be summed before converting;
* ``Area Code 351`` ("China") is an aggregate that already contains
  ``41`` (China, mainland), ``96`` (Taiwan), ``214`` (Hong Kong SAR) and
  ``128`` (Macao SAR).  Summing it together with its members double counts
  roughly 0.48 billion pigs in 2015.

Species codes follow the eight animals used by the legacy livestock demand
script so the two can be compared directly.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SPECIES = {
    946: "Bf",   # Buffalo
    866: "Ct",   # Cattle
    1057: "Ch",  # Chickens
    1068: "Dk",  # Ducks
    1016: "Gt",  # Goats
    1096: "Ho",  # Horses
    1034: "Pg",  # Swine / pigs
    976: "Sh",   # Sheep
}

#: FAOSTAT area codes that aggregate other reported areas and must be dropped.
AGGREGATE_AREA_CODES = {351}  # "China" = mainland + Taiwan + Hong Kong + Macao

#: Regional/economic aggregates start here in the FAOSTAT area code system.
REGION_CODE_FLOOR = 5000

UNIT_TO_HEAD = {"An": 1.0, "1000 An": 1000.0}


def load_stocks(csv_path: str, chunksize: int = 2_000_000) -> pd.DataFrame:
    """Read the normalized FAOSTAT bulk CSV and return livestock stocks.

    Returns a tidy frame with columns ``area_code, area, species, year, head``
    where ``head`` is in animals, aggregates removed.
    """
    usecols = ["Area Code", "Area", "Item Code", "Element", "Year", "Unit", "Value"]
    frames = []
    for chunk in pd.read_csv(csv_path, encoding="latin-1", usecols=usecols, chunksize=chunksize):
        sel = chunk[
            chunk["Item Code"].isin(SPECIES)
            & (chunk["Element"].astype(str).str.strip() == "Stocks")
        ]
        if len(sel):
            frames.append(sel)
    raw = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=usecols)
    return tidy_stocks(raw)


def tidy_stocks(raw: pd.DataFrame) -> pd.DataFrame:
    """Convert a raw FAOSTAT stocks selection into head counts per country."""
    df = raw.copy()
    df = df[~df["Area Code"].isin(AGGREGATE_AREA_CODES)]
    df = df[df["Area Code"] < REGION_CODE_FLOOR]

    unknown = set(df["Unit"].dropna().unique()) - set(UNIT_TO_HEAD)
    if unknown:
        raise ValueError(f"unexpected FAOSTAT stock units: {sorted(unknown)}")

    df["species"] = df["Item Code"].map(SPECIES)
    df["head"] = df["Value"].astype(float) * df["Unit"].map(UNIT_TO_HEAD).astype(float)
    df = df.dropna(subset=["head"])
    out = df.rename(columns={"Area Code": "area_code", "Area": "area", "Year": "year"})
    return out[["area_code", "area", "species", "year", "head"]].reset_index(drop=True)


def global_totals(stocks: pd.DataFrame) -> pd.DataFrame:
    """Global head count per species and year (index: year, columns: species)."""
    return stocks.groupby(["year", "species"])["head"].sum().unstack().sort_index()


def interpolate_and_extend(
    stocks: pd.DataFrame, years: range, method: str = "hold"
) -> pd.DataFrame:
    """Reindex each country/species series onto ``years``.

    Gaps inside the reported period are linearly interpolated.  Years before
    the first or after the last report are held constant -- extrapolating
    livestock trends is a scientific choice that must be made explicitly, not
    silently by this helper.
    """
    if method != "hold":
        raise ValueError("only 'hold' is implemented; linear extrapolation needs sign-off")

    pieces = []
    for (area_code, species), grp in stocks.groupby(["area_code", "species"]):
        series = grp.set_index("year")["head"].sort_index()
        series = series[~series.index.duplicated(keep="last")]
        full = series.reindex(sorted(set(series.index) | set(years)))
        full = full.interpolate(method="index", limit_area="inside").ffill().bfill()
        full = full.reindex(years)
        pieces.append(
            pd.DataFrame(
                {
                    "area_code": area_code,
                    "area": grp["area"].iloc[0],
                    "species": species,
                    "year": full.index,
                    "head": full.to_numpy(),
                }
            )
        )
    return pd.concat(pieces, ignore_index=True)


# --- water demand from head counts -------------------------------------------------

MILK_ANIMALS_ELEMENT = 5318   # "Milk Animals", item "Raw milk of cattle"
LAYING_ELEMENT = 5313         # "Laying", item "Hen eggs in shell, fresh"
CATTLE_ITEM = 866
MILK_CATTLE_ITEM_NAME = "Raw milk of cattle"

LITRES_PER_M3 = 1000.0


def subgroup_share(
    stocks: pd.DataFrame, subgroup_counts: pd.DataFrame, species: str
) -> pd.DataFrame:
    """Fraction of a herd/flock belonging to a higher-demand subgroup.

    FAOSTAT reports one stock per species while Chapagain & Hoekstra (2003)
    separate beef from dairy cattle (38 vs 70 l/day drinking) and broilers from
    laying hens (0.18 vs 0.30).  ``Milk Animals`` and ``Laying`` supply those
    splits.  The share is clipped to [0, 1] because the two elements are
    reported independently and can disagree slightly.
    """
    herd = stocks[stocks["species"] == species][["area_code", "year", "head"]]
    merged = herd.merge(
        subgroup_counts.rename(columns={"head": "subgroup_head"}),
        on=["area_code", "year"], how="left",
    )
    merged["subgroup_head"] = merged["subgroup_head"].fillna(0.0)
    merged["share"] = np.where(
        merged["head"] > 0, np.clip(merged["subgroup_head"] / merged["head"], 0.0, 1.0), 0.0
    )
    return merged[["area_code", "year", "share"]]


def mixed_system_coefficient(entry: dict) -> float:
    """Mixed-system value: the mean of the industrial and grazing values.

    This is the convention Chapagain & Hoekstra (2003) themselves adopt for the
    mixed farming system.
    """
    return 0.5 * (float(entry["industrial"]) + float(entry["grazing"]))


def national_demand(
    stocks: pd.DataFrame,
    coefficients: dict,
    splits: dict[str, tuple[pd.DataFrame, str]] | None = None,
) -> pd.DataFrame:
    """National livestock water demand in m3/yr from head counts.

    ``coefficients`` is the parsed ``livestock_water_coefficients_ch2003.yaml``.
    ``splits`` maps a species code onto ``(share_frame, subgroup_category)``;
    the species rate becomes the share-weighted mean of its default category
    and the subgroup category.  Without a split the whole herd takes the
    default rate, which understates demand for cattle and chickens.
    """
    adult = coefficients["adult_coefficients"]
    mapping = coefficients["species_mapping"]

    def litres_per_day(category: str) -> float:
        entry = adult[category]
        return (
            mixed_system_coefficient(entry["drinking"])
            + mixed_system_coefficient(entry["service"])
        )

    df = stocks.copy()
    df["rate"] = df["species"].map({k: litres_per_day(v) for k, v in mapping.items()})

    for species, (share_frame, subgroup_category) in (splits or {}).items():
        share = share_frame.rename(columns={"share": f"_share_{species}"})
        df = df.merge(share, on=["area_code", "year"], how="left")
        col = df[f"_share_{species}"].fillna(0.0)
        is_species = df["species"] == species
        base = litres_per_day(mapping[species])
        sub = litres_per_day(subgroup_category)
        df["rate"] = df["rate"].where(~is_species, base * (1.0 - col) + sub * col)
        df = df.drop(columns=[f"_share_{species}"])

    df["demand_m3_yr"] = df["head"] * df["rate"] * 365.0 / LITRES_PER_M3
    return df[["area_code", "area", "species", "year", "head", "rate", "demand_m3_yr"]]
