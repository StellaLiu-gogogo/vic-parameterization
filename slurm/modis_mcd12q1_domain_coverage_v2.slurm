#!/bin/bash
#SBATCH --job-name=mcd12-domainqa
#SBATCH --array=1-19%4
#SBATCH --time=00:20:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/mcd12_domain_qa_%A_%a.out
#SBATCH --error=logs/mcd12_domain_qa_%A_%a.err

set -euo pipefail
year=$((2003 + SLURM_ARRAY_TASK_ID))
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_mcd12_domain_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python tools/check_landcover_domain_coverage.py \
  --land-cover "work/modis_regrid/annual_v2/MCD12Q1_LC_Type2_${year}_os40_v2.nc" \
  --domain ../01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc \
  --map "diagnostics/maps/annual_v2/MCD12Q1_LC_Type2_${year}_domain_coverage_v2.png" \
  --report "manifests/verification/MCD12Q1_LC_Type2_${year}_domain_coverage_v2.json"
