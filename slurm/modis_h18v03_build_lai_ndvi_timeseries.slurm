#!/bin/bash
#SBATCH --job-name=cont-timeseries
#SBATCH --array=0-1
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_timeseries_%A_%a.out
#SBATCH --error=logs/continuous_timeseries_%A_%a.err

set -euo pipefail

products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_timeseries_${product}_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_timeseries_${product}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/build_continuous_timeseries.py \
  --product "$product" \
  --pilot-2003 "work/modis_regrid/continuous_year_pilot/${product}_2003_h18v03_monthly.nc" \
  --annual-dir work/modis_regrid/continuous_multiyear_h18v03 \
  --dynamic-output "work/modis_regrid/continuous_timeseries/${product}_dynamic_monthly_2003_2022_h18v03.nc" \
  --static-output "work/modis_regrid/continuous_timeseries/${product}_static_climatology_2003_2022_h18v03.nc" \
  --map-dir "diagnostics/maps/continuous_timeseries/${product}_static_h18v03" \
  --report "manifests/verification/continuous_timeseries/${product}_2003_2022_h18v03.json"
