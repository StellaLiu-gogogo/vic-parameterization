#!/bin/bash
#SBATCH --job-name=cv-change
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/cv_change_%j.out
#SBATCH --error=logs/cv_change_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_cv_change_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/analyze_cv_changes.py \
  --annual-root work/modis_regrid/annual_v2 \
  --domain ../01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc \
  --output work/modis_regrid/cv_analysis/MCD12Q1_Cv_change_2003_2022.nc \
  --map diagnostics/maps/cv_analysis/MCD12Q1_Cv_change_2003_2022.png \
  --report manifests/verification/cv_analysis/MCD12Q1_Cv_change_2003_2022.json
