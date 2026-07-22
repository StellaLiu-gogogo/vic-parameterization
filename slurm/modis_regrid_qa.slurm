#!/bin/bash
#SBATCH --job-name=modis-regrid-qa
#SBATCH --time=01:00:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-4%2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/modis_regrid_qa_%A_%a.out
#SBATCH --error=logs/modis_regrid_qa_%A_%a.err

set -euo pipefail

granules=(
  MCD12Q1.A2003001.h17v00.061.2022151162521.hdf
  MCD12Q1.A2003001.h18v00.061.2022151162704.hdf
  MCD12Q1.A2003001.h18v03.061.2022151162731.hdf
  MCD12Q1.A2003001.h19v03.061.2022151162916.hdf
  MCD12Q1.A2003001.h13v14.061.2022151162145.hdf
)
tiles=(h17v00 h18v00 h18v03 h19v03 h13v14)

granule=${granules[$SLURM_ARRAY_TASK_ID]}
tile=${tiles[$SLURM_ARRAY_TASK_ID]}
input="cache/raw/MCD12Q1/2003/qa/${granule}"
output="work/modis_regrid/qa/MCD12Q1_2003_${tile}_LC_Type2_os20.nc"
map="diagnostics/maps/qa/MCD12Q1_2003_${tile}_LC_Type2_os20.png"

export MPLCONFIGDIR="work/matplotlib/${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID}"
export XDG_CACHE_HOME="work/cache/${SLURM_JOB_ID}_${SLURM_ARRAY_TASK_ID}"
export PYTHONPATH=src

conda run --no-capture-output -n vic_global python -m vic_parameter.modis.regrid_cli \
  --input "$input" \
  --output "$output" \
  --map "$map" \
  --oversample 20 \
  --compare-oversample 40
