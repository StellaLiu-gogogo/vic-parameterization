#!/bin/bash
#SBATCH --job-name=albedo-variability
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_variability_%j.out
#SBATCH --error=logs/albedo_variability_%j.err

set -euo pipefail

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_variability_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_albedo_variability_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/analyze_continuous_timeseries_variability.py \
  --dynamic work/modis_regrid/continuous_timeseries/MCD43A3_dynamic_monthly_2003_2022_h18v03.nc \
  --variable albedo_wsa \
  --tier usable \
  --report manifests/verification/continuous_timeseries/MCD43A3_2003_2022_h18v03_variability.json \
  --figure diagnostics/maps/continuous_timeseries/MCD43A3_2003_2022_h18v03_variability.png
