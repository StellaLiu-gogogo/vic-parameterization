#!/bin/bash
#SBATCH --job-name=mf_bankfull
#SBATCH --output=logs/mf_bankfull_%j.out
#SBATCH --error=logs/mf_bankfull_%j.err
#SBATCH --time=12:00:00
#SBATCH --cpus-per-task=16
#SBATCH --mem=100G
#SBATCH --partition=main

# Bankfull discharge preprocessing (daily AMS + Weibull RP1.5).
#
# THE PRODUCT THE STEADY STATE NOW READS WAS NOT MADE HERE. The 41-year
# NAT-PCV daily discharge (14,975 days, 76 GB in four files) lives only on
# Snellius scratch, so the product
#   outputs/modflow_steadystate/inputs_prod41yr_gwm_v1/
#       bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc
# was produced there by slurm/snellius/mf_bankfull_prod41yr.slurm
# (job 26429633, repo c6b110e3) and rsynced back md5-verified. See
# docs/MODFLOW_SteadyState_输入更新_prod41yr_20260906.md.
#
# This job stays for daily discharge that is on Anunna. It defaults to the
# 2025 test run (1979-2018, 40 files) that produced the placeholder; override
# BANKFULL_GLOB / BANKFULL_OUT / BANKFULL_YEARS for anything else.

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
mkdir -p logs

ROOT=/lustre/nobackup/WUR/ESG/liu297/vic_global
GLOB="${BANKFULL_GLOB:-$ROOT/00pre_analysis/downscaling5min/07TestRun/results/nat_g_r_daily/*.nc}"
OUT_DIR="${BANKFULL_OUT_DIR:-$ROOT/01oc_natural/10mf_ss_rebuild}"
OUT="${BANKFULL_OUT:-$OUT_DIR/bankfull_discharge_daily_v2.nc}"
YEARS="${BANKFULL_YEARS:-}"
mkdir -p "$OUT_DIR"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "commit=$(git rev-parse HEAD)  dirty=$(git status --porcelain | wc -l) file(s)"
echo "glob=$GLOB out=$OUT years=${YEARS:-all}"

python scripts/modflow_steadystate/bankfull_preprocessing.py \
    --discharge-glob "$GLOB" \
    --var OUT_DISCHARGE \
    --min-years 10 \
    ${YEARS:+--year-start ${YEARS%%-*} --year-end ${YEARS##*-}} \
    --output "$OUT" \
    --workers 16 --memory-limit 6GB
echo "mf_bankfull done $(date -Is)"
