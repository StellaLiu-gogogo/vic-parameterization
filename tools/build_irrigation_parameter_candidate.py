#!/usr/bin/env python3
"""Build the global 5 arcmin irrigation-parameter candidate."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path


LEGACY = Path("/lustre/backup/WUR/ESG/marin052/irrigationParameters/output/irrigationParameters.nc")
EFFICIENCY_30MIN = Path("/lustre/backup/WUR/ESG/marin052/irrigationParameters/input/irrigationParameters.nc")
GROUNDWATER_2015 = Path(
    "/lustre/backup/WUR/ESG/marin052/waterUseForcing/irrigation/output/gwfrac/"
    "irrigationGroundwaterFraction_5min_global_2015.nc"
)
GRID = Path("/lustre/backup/WUR/ESG/marin052/irrigationParameters/input/lonlat_grid_fullextent.txt")
MASK = Path("/lustre/backup/WUR/ESG/marin052/irrigationParameters/input/landmask.nc")


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    inputs = [LEGACY, EFFICIENCY_30MIN, GROUNDWATER_2015, GRID, MASK]
    missing = [str(path) for path in inputs if not path.exists()]
    if missing:
        raise FileNotFoundError(f"missing candidate inputs: {missing}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vic_irrigation_candidate_") as tmp_name:
        tmp = Path(tmp_name)
        efficiency_normalized = tmp / "efficiency_30min_nan_as_missing.nc"
        efficiency_filled = tmp / "efficiency_30min_nearest_filled.nc"
        efficiency_full = tmp / "efficiency_5min_full.nc"
        efficiency_nogl = tmp / "efficiency_5min_nogl.nc"
        efficiency_legacy_normalized = tmp / "efficiency_legacy_nan_as_missing.nc"
        efficiency_legacy_condition = tmp / "efficiency_legacy_valid_condition.nc"
        efficiency_merged = tmp / "efficiency_5min_gapfilled_only.nc"
        efficiency_masked = tmp / "efficiency_5min_masked.nc"
        groundwater_masked = tmp / "groundwater_5min_masked.nc"
        groundwater_2d = tmp / "groundwater_5min_2d.nc"
        base = tmp / "candidate_base.nc"
        assembled = tmp / "candidate_assembled.nc"

        run(["cdo", "-s", "-O", "setmissval,nan", "-selname,irrigation_efficiency", str(EFFICIENCY_30MIN), str(efficiency_normalized)])
        run(["cdo", "-s", "-O", "setmisstonn", str(efficiency_normalized), str(efficiency_filled)])
        run(["cdo", "-s", "-O", f"remapnn,{GRID}", str(efficiency_filled), str(efficiency_full)])
        run(["cdo", "-s", "-O", "sellonlatbox,-180,180,-56,84", str(efficiency_full), str(efficiency_nogl)])
        run(["cdo", "-s", "-O", "setmissval,nan", "-selname,irrigation_efficiency", str(LEGACY), str(efficiency_legacy_normalized)])
        run(["cdo", "-s", "-O", "setmisstoc,0", str(efficiency_legacy_normalized), str(efficiency_legacy_condition)])
        run(["cdo", "-s", "-O", "ifthenelse", str(efficiency_legacy_condition), str(efficiency_legacy_normalized), str(efficiency_nogl), str(efficiency_merged)])
        run(["cdo", "-s", "-O", "setmissval,-1", "-ifthen", str(MASK), str(efficiency_merged), str(efficiency_masked)])

        run(["cdo", "-s", "-O", "setmissval,-1", "-ifthen", str(MASK), "-seltimestep,1", "-selname,groundwater_fraction", str(GROUNDWATER_2015), str(groundwater_masked)])
        run(["ncwa", "-O", "-a", "time", str(groundwater_masked), str(groundwater_2d)])

        run(["ncks", "-O", "-x", "-v", "groundwater_fraction,irrigation_efficiency", str(LEGACY), str(base)])
        shutil.copy2(base, assembled)
        run(["ncks", "-A", "-v", "groundwater_fraction", str(groundwater_2d), str(assembled)])
        run(["ncks", "-A", "-v", "irrigation_efficiency", str(efficiency_masked), str(assembled)])
        run(["ncap2", "-O", "-s", "veg_class(0)=14;veg_class(1)=15;paddy(0)=0;paddy(1)=1;irr_class(0)=1;irr_class(1)=2", str(assembled), str(assembled)])

        attrs = [
            "-a", "eulaVlliF_,veg_class,d,,",
            "-a", "eulaVlliF_,paddy,d,,",
            "-a", "_FillValue,veg_class,o,i,-1",
            "-a", "_FillValue,paddy,o,i,-1",
            "-a", "missing_value,veg_class,o,i,-1",
            "-a", "missing_value,paddy,o,i,-1",
            "-a", "long_name,groundwater_fraction,o,c,Fraction of irrigation supplied by groundwater",
            "-a", "units,groundwater_fraction,o,c,fraction",
            "-a", "cell_methods,groundwater_fraction,d,,",
            "-a", "long_name,irrigation_efficiency,o,c,Water withdrawal per unit irrigation requirement",
            "-a", "units,irrigation_efficiency,o,c,mm mm-1",
            "-a", "title,global,o,c,VIC-WUR global 5 arcmin irrigation parameter candidate v1",
            "-a", "product_status,global,o,c,candidate_not_promoted",
            "-a", "efficiency_gapfill,global,o,c,nearest valid 30 arcmin source value",
            "-a", "class_contract,global,o,c,veg_class 14 non-paddy; veg_class 15 paddy",
        ]
        run(["ncatted", "-O", *attrs, str(assembled)])
        run(["ncks", "-O", "-4", "-L", "2", str(assembled), str(args.output)])

    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
