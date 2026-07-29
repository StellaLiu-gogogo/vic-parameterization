#!/usr/bin/env python3
"""Read-only eligibility audit before deleting one raw global albedo year."""

from __future__ import annotations
import argparse, json
from pathlib import Path
import netCDF4

def main():
    p=argparse.ArgumentParser(); p.add_argument("--year",type=int,required=True); p.add_argument("--report",type=Path,required=True); a=p.parse_args()
    if not 2003<=a.year<=2022: raise ValueError(a.year)
    root=Path("manifests/verification/global_albedo_2003_2022")
    downloads=list((root/"downloads").glob(f"MCD43A3_{a.year}_*.json"))
    aggregations=list((root/"aggregation").glob(f"MCD43A3_{a.year}_*.json"))
    tile_files=list(Path("work/modis_regrid/global_albedo_2003_2022/by_tile/MCD43A3").glob(f"MCD43A3_{a.year}_*_monthly.nc"))
    mosaic=Path(f"work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_{a.year}_global_monthly.nc")
    qa=Path(f"work/modis_regrid/global_albedo_2003_2022/qa/MCD43A3_{a.year}_global_qa.nc")
    qa_report=root/"mosaic"/f"MCD43A3_{a.year}_global_qa.json"
    readable=0
    for path in tile_files:
        with netCDF4.Dataset(path) as d:
            if len(d.dimensions["month"])!=12 or len(d.dimensions["veg_class"])!=16: raise ValueError(path)
        readable+=1
    for path in (mosaic,qa):
        if path.is_file():
            with netCDF4.Dataset(path): pass
    checks={"download_reports":len(downloads),"aggregation_reports":len(aggregations),"tile_netcdf":len(tile_files),"readable_tile_netcdf":readable,"mosaic":mosaic.is_file(),"qa_netcdf":qa.is_file(),"qa_report":qa_report.is_file()}
    eligible=all((checks["download_reports"]==288,checks["aggregation_reports"]==288,checks["tile_netcdf"]==288,checks["readable_tile_netcdf"]==288,checks["mosaic"],checks["qa_netcdf"],checks["qa_report"]))
    payload={"year":a.year,"eligible_for_raw_hdf_cleanup":eligible,"checks":checks,"note":"Read-only audit; this tool never deletes files."}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    if a.report.exists(): raise FileExistsError(a.report)
    a.report.write_text(json.dumps(payload,indent=2,sort_keys=True)+"\n"); print(json.dumps(payload,sort_keys=True))
    if not eligible: raise SystemExit(2)

if __name__=="__main__": main()
