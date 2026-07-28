#!/bin/bash
#SBATCH --job-name=albedo-multiyear-agg
#SBATCH --array=0-18%4
#SBATCH --time=04:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_multiyear_aggregate_%A_%a.out
#SBATCH --error=logs/albedo_multiyear_aggregate_%A_%a.err

set -euo pipefail

year=$((2004 + SLURM_ARRAY_TASK_ID))
output="work/modis_regrid/continuous_multiyear_h18v03/MCD43A3_${year}_h18v03_monthly.nc"
map_dir="diagnostics/maps/continuous_multiyear_h18v03/MCD43A3_${year}_h18v03"
report="manifests/verification/continuous_multiyear_h18v03/MCD43A3_${year}_h18v03_monthly.json"

if [[ -s "$output" && -s "$report" && -d "$map_dir" ]]; then
  echo "Validated output, report, and map directory already exist; skipping ${year}"
  exit 0
fi
if [[ -e "$output" || -e "$report" || -e "$map_dir" ]]; then
  echo "Incomplete albedo output/report/map set for ${year}; refusing to overwrite" >&2
  exit 1
fi

missing_args=()
if (( year == 2022 )); then
  missing_args+=(--allow-missing-doy 355)
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_MCD43A3_${year}_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_MCD43A3_${year}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/aggregate_continuous_year_pilot.py \
  --product MCD43A3 \
  --year "$year" \
  --tile h18v03 \
  --raw-root cache/continuous_multiyear_h18v03 \
  --mcd12-root cache/raw \
  --output "$output" \
  --map-dir "$map_dir" \
  --report "$report" \
  --oversample 20 \
  "${missing_args[@]}"
