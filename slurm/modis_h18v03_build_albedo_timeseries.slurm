#!/bin/bash
#SBATCH --job-name=albedo-timeseries
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_timeseries_%j.out
#SBATCH --error=logs/albedo_timeseries_%j.err

set -euo pipefail

dynamic="work/modis_regrid/continuous_timeseries/MCD43A3_dynamic_monthly_2003_2022_h18v03.nc"
static="work/modis_regrid/continuous_timeseries/MCD43A3_static_climatology_2003_2022_h18v03.nc"
map_dir="diagnostics/maps/continuous_timeseries/MCD43A3_static_h18v03"
report="manifests/verification/continuous_timeseries/MCD43A3_2003_2022_h18v03.json"

if [[ -s "$dynamic" && -s "$static" && -s "$report" && -d "$map_dir" ]]; then
  echo "Validated albedo dynamic/static output set already exists; skipping"
  exit 0
fi
if [[ -e "$dynamic" || -e "$static" || -e "$report" || -e "$map_dir" ]]; then
  echo "Incomplete albedo timeseries output set; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_timeseries_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_albedo_timeseries_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/build_continuous_timeseries.py \
  --product MCD43A3 \
  --pilot-2003 work/modis_regrid/continuous_year_pilot/MCD43A3_2003_h18v03_monthly.nc \
  --annual-dir work/modis_regrid/continuous_multiyear_h18v03 \
  --dynamic-output "$dynamic" \
  --static-output "$static" \
  --map-dir "$map_dir" \
  --report "$report"
