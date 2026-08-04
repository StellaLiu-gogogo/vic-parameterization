#!/bin/bash
#SBATCH --job-name=albedo-raw-clean
#SBATCH --time=08:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_raw_cleanup_%j.out
#SBATCH --error=logs/albedo_year_raw_cleanup_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
[[ "$ALBEDO_YEAR" =~ ^20(0[3-9]|1[0-9]|2[0-2])$ ]]

project_root="/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter"
target="${project_root}/cache/global_albedo_2003_2022/MCD43A3/${ALBEDO_YEAR}"
expected_target="${project_root}/cache/global_albedo_2003_2022/MCD43A3/${ALBEDO_YEAR}"
download_audit="manifests/verification/global_albedo_2003_2022/downloads/MCD43A3_${ALBEDO_YEAR}_all_tiles_audit.json"
cleanup_report="manifests/verification/global_albedo_2003_2022/cleanup/MCD43A3_${ALBEDO_YEAR}_cleanup_eligibility.json"
physical_report="manifests/verification/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_physical_qa.json"
mosaic="work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_monthly.nc"
deletion_report="manifests/verification/global_albedo_2003_2022/cleanup/MCD43A3_${ALBEDO_YEAR}_raw_deleted_${SLURM_JOB_ID}.json"

test "$(realpath -e "$target")" = "$expected_target"
test -s "$download_audit"
test -s "$cleanup_report"
test -s "$physical_report"
test -s "$mosaic"
test ! -e "$deletion_report"

expected_files=$(python - "$ALBEDO_YEAR" "$download_audit" "$cleanup_report" "$physical_report" <<'PY'
import json
import sys

year = int(sys.argv[1])
download = json.load(open(sys.argv[2]))
cleanup = json.load(open(sys.argv[3]))
physical = json.load(open(sys.argv[4]))
if download.get("year") != year or download.get("complete") is not True:
    raise SystemExit("Annual download audit is not complete")
if download.get("present_granule_count") != download.get("expected_granule_count"):
    raise SystemExit("Downloaded granule count does not match inventory")
if cleanup.get("year") != year or cleanup.get("eligible_for_raw_hdf_cleanup") is not True:
    raise SystemExit("Cleanup eligibility audit is not true")
if physical.get("product") != "MCD43A3" or physical.get("year") != year:
    raise SystemExit("Physical QA report does not describe the requested year")
for tier, classes in physical["class_statistics"].items():
    for veg_class, stats in classes.items():
        if stats["below_zero_count"] or stats["above_one_count"]:
            raise SystemExit(f"Out-of-range values in {tier} class {veg_class}")
        if stats["missing_value_with_support_count"]:
            raise SystemExit(f"Missing values with support in {tier} class {veg_class}")
print(download["expected_granule_count"])
PY
)

files_before=$(find "$target" -type f -name '*.hdf' | wc -l)
other_files=$(find "$target" -type f ! -name '*.hdf' | wc -l)
bytes_before=$(du -sb "$target" | awk '{print $1}')
test "$files_before" -eq "$expected_files"
test "$other_files" -eq 0

find "$target" -type f -name '*.hdf' -delete
find "$target" -depth -type d -empty -delete
test ! -e "$target"

python - "$deletion_report" "$ALBEDO_YEAR" "$files_before" "$bytes_before" "$expected_target" <<'PY'
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

report, year, files, size, target = sys.argv[1:]
payload = {
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "product": "MCD43A3",
    "year": int(year),
    "deleted_target": target,
    "deleted_hdf_files": int(files),
    "deleted_bytes": int(size),
    "raw_target_exists_after": Path(target).exists(),
    "preserved_products": {
        "global_monthly_mosaic": True,
        "tile_monthly_products": True,
        "manifests": True,
        "qa_outputs": True,
        "figures": True,
    },
}
path = Path(report)
temporary = path.with_suffix(path.suffix + ".tmp")
temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
os.replace(temporary, path)
print(json.dumps(payload, indent=2, sort_keys=True))
PY
