#!/bin/bash
#SBATCH --job-name=albedo-accept-fig
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_multiyear_acceptance_%j.out
#SBATCH --error=logs/albedo_multiyear_acceptance_%j.err

set -euo pipefail
export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_acceptance_${SLURM_JOB_ID}"

conda run --no-capture-output -n vic_global python tools/plot_albedo_multiyear_acceptance.py \
  --qa-root work/modis_regrid/global_albedo_2003_2022/qa \
  --report-root manifests/verification/global_albedo_2003_2022/mosaic \
  --figure-dir figures/modis_global_albedo/acceptance_2003_2012_intermediate_LCType2_raw0_15_v2 \
  --inventory manifests/verification/global_albedo_2003_2022/figures/MCD43A3_albedo_wsa_intermediate_LCType2_raw0_15_2003_2012_figure_inventory_v2.json \
  --start-year 2003 \
  --end-year 2012 \
  --stride 4
