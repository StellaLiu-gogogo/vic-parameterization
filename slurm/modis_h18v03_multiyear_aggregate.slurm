#!/bin/bash
#SBATCH --job-name=cont-multiyear-agg
#SBATCH --array=0-37%4
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_multiyear_aggregate_%A_%a.out
#SBATCH --error=logs/continuous_multiyear_aggregate_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product_index=$((SLURM_ARRAY_TASK_ID / 19))
year_offset=$((SLURM_ARRAY_TASK_ID % 19))
product="${products[$product_index]}"
year=$((2004 + year_offset))
extra_args=()
if [[ "$product" == "MCD15A2H" && "$year" == "2022" ]]; then
  extra_args+=(--allow-missing-doy 97 --allow-missing-doy 289)
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_${product}_${year}_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_${product}_${year}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/aggregate_continuous_year_pilot.py \
  --product "$product" \
  --year "$year" \
  --tile h18v03 \
  --raw-root cache/continuous_multiyear_h18v03 \
  --mcd12-root cache/raw \
  --output "work/modis_regrid/continuous_multiyear_h18v03/${product}_${year}_h18v03_monthly.nc" \
  --map-dir "diagnostics/maps/continuous_multiyear_h18v03/${product}_${year}_h18v03" \
  --report "manifests/verification/continuous_multiyear_h18v03/${product}_${year}_h18v03_monthly.json" \
  --oversample 20 \
  "${extra_args[@]}"
