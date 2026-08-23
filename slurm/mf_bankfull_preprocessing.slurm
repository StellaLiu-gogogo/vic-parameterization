#!/bin/bash
#SBATCH --job-name=mf_bankfull
#SBATCH --output=logs/mf_bankfull_%j.out
#SBATCH --error=logs/mf_bankfull_%j.err
#SBATCH --time=12:00:00
#SBATCH --cpus-per-task=16
#SBATCH --mem=100G
#SBATCH --partition=main

# Bankfull discharge preprocessing (daily AMS + Weibull RP1.5).
# Update --discharge-glob to the final 30-year VIC-WUR daily discharge
# product before the production run.

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter

OUT=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10mf_ss_rebuild
mkdir -p "$OUT"

python scripts/modflow_steadystate/bankfull_preprocessing.py \
    --discharge-glob '/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/07TestRun/results/nat_g_r_daily/*.nc' \
    --var OUT_DISCHARGE \
    --output "$OUT/bankfull_discharge_daily_v2.nc" \
    --workers 16 --memory-limit 6GB
