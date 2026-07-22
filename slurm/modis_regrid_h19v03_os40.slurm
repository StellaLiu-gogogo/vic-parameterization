#!/bin/bash
#SBATCH --job-name=modis-h19-os40
#SBATCH --time=00:30:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/modis_regrid_h19v03_os40_%j.out
#SBATCH --error=logs/modis_regrid_h19v03_os40_%j.err

set -euo pipefail
export MPLCONFIGDIR="work/matplotlib/${SLURM_JOB_ID}"
export XDG_CACHE_HOME="work/cache/${SLURM_JOB_ID}"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.regrid_cli \
  --input cache/raw/MCD12Q1/2003/qa/MCD12Q1.A2003001.h19v03.061.2022151162916.hdf \
  --output work/modis_regrid/qa/MCD12Q1_2003_h19v03_LC_Type2_os40.nc \
  --map diagnostics/maps/qa/MCD12Q1_2003_h19v03_LC_Type2_os40.png \
  --oversample 40
