#!/bin/bash
#SBATCH --job-name=build-cv
#SBATCH --time=06:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/build_cv_%j.out
#SBATCH --error=logs/build_cv_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_build_cv_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/build_cv_products.py \
  --annual-root work/modis_regrid/annual_v2 \
  --dynamic-output work/modis_regrid/cv/MCD12Q1_Cv_dynamic_annual_2003_2022.nc \
  --static-output work/modis_regrid/cv/MCD12Q1_Cv_static_2003_2022.nc \
  --map diagnostics/maps/cv/MCD12Q1_Cv_static_2003_2022.png \
  --report manifests/verification/cv/MCD12Q1_Cv_2003_2022.json
