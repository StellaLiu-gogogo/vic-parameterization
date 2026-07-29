#!/bin/bash
#SBATCH --job-name=fcanopy-global
#SBATCH --time=48:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/fcanopy_global_%j.out
#SBATCH --error=logs/fcanopy_global_%j.err

set -euo pipefail
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/build_global_fcanopy_streaming.py \
  --dynamic-ndvi work/modis_regrid/global_timeseries/MOD13A1_dynamic_monthly_2003_2022.nc \
  --static-ndvi work/modis_regrid/global_timeseries/MOD13A1_static_climatology_2003_2022.nc \
  --dynamic-output work/modis_regrid/global_timeseries/fcanopy_dynamic_monthly_2003_2022.nc \
  --static-output work/modis_regrid/global_timeseries/fcanopy_static_climatology_2003_2022.nc \
  --report manifests/verification/global_timeseries/fcanopy_2003_2022.json \
  --lat-block 120
