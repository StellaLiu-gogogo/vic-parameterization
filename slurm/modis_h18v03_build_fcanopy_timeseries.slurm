#!/bin/bash
#SBATCH --job-name=fcanopy-timeseries
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/fcanopy_timeseries_%j.out
#SBATCH --error=logs/fcanopy_timeseries_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_fcanopy_timeseries_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_fcanopy_timeseries_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR" "$XDG_CACHE_HOME"

conda run --no-capture-output -n vic_global python \
  tools/build_fcanopy_timeseries.py \
  --dynamic-ndvi work/modis_regrid/continuous_timeseries/MOD13A1_dynamic_monthly_2003_2022_h18v03.nc \
  --static-ndvi work/modis_regrid/continuous_timeseries/MOD13A1_static_climatology_2003_2022_h18v03.nc \
  --dynamic-output work/modis_regrid/continuous_timeseries/fcanopy_dynamic_monthly_2003_2022_h18v03.nc \
  --static-output work/modis_regrid/continuous_timeseries/fcanopy_static_climatology_2003_2022_h18v03.nc \
  --map-dir diagnostics/maps/continuous_timeseries/fcanopy_static_h18v03 \
  --report manifests/verification/continuous_timeseries/fcanopy_2003_2022_h18v03.json
