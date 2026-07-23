#!/bin/bash
#SBATCH --job-name=albedo-year-agg
#SBATCH --time=04:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_multiyear_aggregate_%j.out
#SBATCH --error=logs/albedo_multiyear_aggregate_%j.err

set -euo pipefail

: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
if (( ALBEDO_YEAR < 2004 || ALBEDO_YEAR > 2022 )); then
  echo "ALBEDO_YEAR must be between 2004 and 2022" >&2
  exit 2
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_MCD43A3_${ALBEDO_YEAR}_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_MCD43A3_${ALBEDO_YEAR}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/aggregate_continuous_year_pilot.py \
  --product MCD43A3 \
  --year "$ALBEDO_YEAR" \
  --tile h18v03 \
  --raw-root cache/continuous_multiyear_h18v03 \
  --mcd12-root cache/raw \
  --output "work/modis_regrid/continuous_multiyear_h18v03/MCD43A3_${ALBEDO_YEAR}_h18v03_monthly.nc" \
  --map-dir "diagnostics/maps/continuous_multiyear_h18v03/MCD43A3_${ALBEDO_YEAR}_h18v03" \
  --report "manifests/verification/continuous_multiyear_h18v03/MCD43A3_${ALBEDO_YEAR}_h18v03_monthly.json" \
  --oversample 20
