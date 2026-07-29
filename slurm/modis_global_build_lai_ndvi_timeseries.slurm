#!/bin/bash
#SBATCH --job-name=cont-global-timeseries
#SBATCH --array=0-1
#SBATCH --time=48:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_global_timeseries_%A_%a.out
#SBATCH --error=logs/continuous_global_timeseries_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1)
product="${products[$SLURM_ARRAY_TASK_ID]}"
dynamic="work/modis_regrid/global_timeseries/${product}_dynamic_monthly_2003_2022.nc"
static="work/modis_regrid/global_timeseries/${product}_static_climatology_2003_2022.nc"
report="manifests/verification/global_timeseries/${product}_2003_2022.json"
if [[ -s "$dynamic" && -s "$static" && -s "$report" ]]; then exit 0; fi
if [[ -e "$dynamic" || -e "$static" || -e "$report" ]]; then
  echo "Incomplete timeseries set; refusing overwrite" >&2; exit 1
fi
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/build_global_continuous_timeseries_streaming.py \
  --product "$product" \
  --first-year-file "work/modis_regrid/global_2003/mosaic/${product}_2003_global_monthly.nc" \
  --annual-pattern "work/modis_regrid/global_2004_2022/mosaic/{product}_{year}_global_monthly.nc" \
  --dynamic-output "$dynamic" --static-output "$static" --report "$report" \
  --lat-block 120
