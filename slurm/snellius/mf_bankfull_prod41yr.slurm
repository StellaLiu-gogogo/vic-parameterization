#!/bin/bash
#SBATCH --job-name=mfbank41
#SBATCH --account=lwsei16647
#SBATCH --partition=fat_rome
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=32
#SBATCH --time=08:00:00
#SBATCH --output=/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/logs/mfbank41_%j.out
#SBATCH --error=/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/logs/mfbank41_%j.err
#
# Bankfull discharge (daily AMS + empirical Weibull, RP = 1.5) for the
# MODFLOW 6 steady state, from the 41-year NAT-PCV production (GWM=TRUE arm).
#
# Site facts below are taken from vic_infra/sites/snellius.yaml (last_verified
# 2026-08-11) -- do not edit them here, edit the site profile:
#   scheduler.account          = lwsei16647
#   budget.allowed_products    = cbuild, fat_genoa, fat_rome, staging
#                                (thin `rome`/`genoa` are NOT on the budget)
#   budget.sbu_per_core_hour   = 1.5   min_billable_cores = 24
#   fat_rome: 128 cores / 960 GB per node, ExclusiveUser=NO, DefMemPerCPU=7680M
# fat_genoa (the default partition) was DOWN in its entirety on 2026-09-06,
# so this job goes to fat_rome. 32 cores => 48 SBU/h.
#
# Submit from the deployed checkout (ADR-0003), e.g.
#   cd /projects/0/prjs2087/vic/code/vic-parameterization-<sha8>
#   sbatch slurm/snellius/mf_bankfull_prod41yr.slurm
set -uo pipefail

PY=/gpfs/home2/sliu/miniforge3/envs/vic_global/bin/python
REPO="${MFSS_REPO:-$SLURM_SUBMIT_DIR}"
PROD="${MFSS_PROD:-/scratch-shared/sliu/prod}"
OUT="${MFSS_OUT:-/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs}"
mkdir -p "$OUT/logs"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "repo=$REPO  commit=$(git -C "$REPO" rev-parse HEAD 2>&1)"
echo "repo dirty: $(git -C "$REPO" status --porcelain 2>&1 | wc -l) file(s)"
echo "prod=$PROD  out=$OUT"

# The four daily segments: p1 1979-1990, p2 1991-2002, p3 2003-2010,
# p4 2011-2019 -- 14975 days, verified contiguous with no duplicates.
GLOB="$PROD/result_p*/prod_p*_daily.*.nc"
ls -l $GLOB

$PY -u "$REPO/scripts/modflow_steadystate/bankfull_preprocessing.py" \
    --discharge-glob "$GLOB" \
    --var OUT_DISCHARGE \
    --year-start 1979 --year-end 2019 \
    --min-years 10 \
    --workers 32 --memory-limit 6GB \
    --output "$OUT/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc" \
    --qa-report "$OUT/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc.qa.json"
rc=$?
echo "mfbank41 exit=$rc $(date -Is)"
exit $rc
