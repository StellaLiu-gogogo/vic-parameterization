"""Unit tests for the FAOSTAT livestock stock extraction."""

from __future__ import annotations

import pandas as pd
import pytest

from vic_parameter.wateruse_livestock import (
    AGGREGATE_AREA_CODES,
    SPECIES,
    global_totals,
    interpolate_and_extend,
    tidy_stocks,
)


def raw_row(area_code, area, item_code, year, unit, value, element="Stocks"):
    return {
        "Area Code": area_code, "Area": area, "Item Code": item_code,
        "Element": element, "Year": year, "Unit": unit, "Value": value,
    }


class TestTidyStocks:
    def test_thousand_animals_are_converted_to_head(self):
        raw = pd.DataFrame([raw_row(1, "X", 1057, 2015, "1000 An", 5.0)])
        assert tidy_stocks(raw)["head"].iloc[0] == pytest.approx(5000.0)

    def test_animals_unit_is_passed_through(self):
        raw = pd.DataFrame([raw_row(1, "X", 866, 2015, "An", 5.0)])
        assert tidy_stocks(raw)["head"].iloc[0] == pytest.approx(5.0)

    def test_china_aggregate_is_dropped(self):
        """Area 351 contains area 41; summing both double counts."""
        raw = pd.DataFrame([
            raw_row(351, "China", 1034, 2015, "An", 477e6),
            raw_row(41, "China, mainland", 1034, 2015, "An", 471e6),
        ])
        out = tidy_stocks(raw)
        assert set(out["area_code"]) == {41}
        assert out["head"].sum() == pytest.approx(471e6)
        assert 351 in AGGREGATE_AREA_CODES

    def test_regional_aggregates_are_dropped(self):
        raw = pd.DataFrame([
            raw_row(5000, "World", 866, 2015, "An", 1e9),
            raw_row(3, "Albania", 866, 2015, "An", 10.0),
        ])
        assert list(tidy_stocks(raw)["area_code"]) == [3]

    def test_unknown_unit_is_rejected(self):
        raw = pd.DataFrame([raw_row(1, "X", 866, 2015, "tonnes", 5.0)])
        with pytest.raises(ValueError, match="unexpected FAOSTAT stock units"):
            tidy_stocks(raw)

    def test_species_mapping_covers_the_eight_animals(self):
        assert sorted(SPECIES.values()) == ["Bf", "Ch", "Ct", "Dk", "Gt", "Ho", "Pg", "Sh"]


class TestAggregation:
    def test_global_totals_sums_countries(self):
        raw = pd.DataFrame([
            raw_row(1, "A", 866, 2000, "An", 10.0),
            raw_row(2, "B", 866, 2000, "An", 5.0),
        ])
        g = global_totals(tidy_stocks(raw))
        assert g.loc[2000, "Ct"] == pytest.approx(15.0)


class TestInterpolation:
    def test_interior_gaps_are_interpolated(self):
        stocks = pd.DataFrame({
            "area_code": [1, 1], "area": ["A", "A"], "species": ["Ct", "Ct"],
            "year": [2000, 2002], "head": [100.0, 200.0],
        })
        out = interpolate_and_extend(stocks, range(2000, 2003))
        assert out.set_index("year")["head"].loc[2001] == pytest.approx(150.0)

    def test_edges_are_held_not_extrapolated(self):
        stocks = pd.DataFrame({
            "area_code": [1, 1], "area": ["A", "A"], "species": ["Ct", "Ct"],
            "year": [2000, 2001], "head": [100.0, 200.0],
        })
        out = interpolate_and_extend(stocks, range(1999, 2004)).set_index("year")["head"]
        assert out.loc[1999] == pytest.approx(100.0)
        assert out.loc[2003] == pytest.approx(200.0)

    def test_linear_extrapolation_is_refused(self):
        stocks = pd.DataFrame({
            "area_code": [1], "area": ["A"], "species": ["Ct"], "year": [2000], "head": [1.0],
        })
        with pytest.raises(ValueError, match="needs sign-off"):
            interpolate_and_extend(stocks, range(2000, 2002), method="linear")


COEF = {
    "adult_coefficients": {
        "beef_cattle": {"drinking": {"industrial": 38.0, "grazing": 22.0},
                        "service": {"industrial": 11.0, "grazing": 5.0}},
        "dairy_cattle": {"drinking": {"industrial": 70.0, "grazing": 40.0},
                         "service": {"industrial": 22.0, "grazing": 5.0}},
        "swine": {"drinking": {"industrial": 14.0, "grazing": 8.0},
                  "service": {"industrial": 50.0, "grazing": 25.0}},
        "broiler_chicken": {"drinking": {"industrial": 0.18, "grazing": 0.18},
                            "service": {"industrial": 0.09, "grazing": 0.09}},
        "laying_hen": {"drinking": {"industrial": 0.30, "grazing": 0.30},
                       "service": {"industrial": 0.15, "grazing": 0.15}},
    },
    "species_mapping": {"Ct": "beef_cattle", "Pg": "swine", "Ch": "broiler_chicken"},
}


class TestSubgroupSplit:
    def test_share_is_milk_animals_over_stock(self):
        from vic_parameter.wateruse_livestock import subgroup_share

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ct"],
                               "year": [2015], "head": [1000.0]})
        milk = pd.DataFrame({"area_code": [1], "year": [2015], "head": [200.0]})
        assert subgroup_share(stocks, milk, "Ct")["share"].iloc[0] == pytest.approx(0.2)

    def test_share_is_clipped_to_one(self):
        from vic_parameter.wateruse_livestock import subgroup_share

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ct"],
                               "year": [2015], "head": [100.0]})
        milk = pd.DataFrame({"area_code": [1], "year": [2015], "head": [150.0]})
        assert subgroup_share(stocks, milk, "Ct")["share"].iloc[0] == pytest.approx(1.0)

    def test_missing_milk_data_means_no_dairy(self):
        from vic_parameter.wateruse_livestock import subgroup_share

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ct"],
                               "year": [2015], "head": [100.0]})
        milk = pd.DataFrame({"area_code": [], "year": [], "head": []})
        assert subgroup_share(stocks, milk, "Ct")["share"].iloc[0] == pytest.approx(0.0)


class TestNationalDemand:
    def test_mixed_system_is_the_mean_of_the_two_systems(self):
        from vic_parameter.wateruse_livestock import mixed_system_coefficient

        assert mixed_system_coefficient({"industrial": 38.0, "grazing": 22.0}) == pytest.approx(30.0)

    def test_beef_only_herd_uses_beef_rate(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ct"],
                               "year": [2015], "head": [1000.0]})
        out = national_demand(stocks, COEF)
        # beef mixed rate = (38+22)/2 drinking + (11+5)/2 service = 30 + 8 = 38 l/day
        assert out["demand_m3_yr"].iloc[0] == pytest.approx(1000.0 * 38.0 * 365.0 / 1000.0)

    def test_dairy_share_raises_the_cattle_rate(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ct"],
                               "year": [2015], "head": [1000.0]})
        dairy = pd.DataFrame({"area_code": [1], "year": [2015], "share": [1.0]})
        out = national_demand(stocks, COEF, {"Ct": (dairy, "dairy_cattle")})
        # dairy mixed rate = (70+40)/2 + (22+5)/2 = 55 + 13.5 = 68.5 l/day
        assert out["demand_m3_yr"].iloc[0] == pytest.approx(1000.0 * 68.5 * 365.0 / 1000.0)

    def test_units_are_cubic_metres_per_year(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Pg"],
                               "year": [2015], "head": [1.0]})
        # swine mixed = (14+8)/2 + (50+25)/2 = 11 + 37.5 = 48.5 l/day -> 17.7 m3/yr
        assert national_demand(stocks, COEF)["demand_m3_yr"].iloc[0] == pytest.approx(48.5 * 365 / 1000)


    def test_layer_share_raises_the_chicken_rate(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ch"],
                               "year": [2015], "head": [1000.0]})
        layers = pd.DataFrame({"area_code": [1], "year": [2015], "share": [1.0]})
        out = national_demand(stocks, COEF, {"Ch": (layers, "laying_hen")})
        # laying hen = 0.30 + 0.15 = 0.45 l/day vs broiler 0.18 + 0.09 = 0.27
        assert out["demand_m3_yr"].iloc[0] == pytest.approx(1000.0 * 0.45 * 365.0 / 1000.0)

    def test_partial_share_is_a_weighted_mean(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1], "area": ["A"], "species": ["Ch"],
                               "year": [2015], "head": [1000.0]})
        layers = pd.DataFrame({"area_code": [1], "year": [2015], "share": [0.5]})
        out = national_demand(stocks, COEF, {"Ch": (layers, "laying_hen")})
        assert out["rate"].iloc[0] == pytest.approx(0.5 * 0.27 + 0.5 * 0.45)

    def test_split_for_one_species_does_not_touch_another(self):
        from vic_parameter.wateruse_livestock import national_demand

        stocks = pd.DataFrame({"area_code": [1, 1], "area": ["A", "A"],
                               "species": ["Ch", "Pg"], "year": [2015, 2015],
                               "head": [1000.0, 1000.0]})
        layers = pd.DataFrame({"area_code": [1], "year": [2015], "share": [1.0]})
        out = national_demand(stocks, COEF, {"Ch": (layers, "laying_hen")}).set_index("species")
        assert out.loc["Pg", "rate"] == pytest.approx(48.5)
