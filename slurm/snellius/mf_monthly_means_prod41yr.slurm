#!/bin/bash
#SBATCH --job-name=mfmean41
#SBATCH --account=lwsei16647
#SBATCH --partition=fat_rome
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --time=03:00:00
#SBATCH --output=/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/logs/mfmean41_%j.out
#SBATCH --error=/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs/logs/mfmean41_%j.err
#
# Long-term mean OUT_GWRECHARGE (mm/year) and OUT_DISCHARGE (m3/s) for the
# MODFLOW 6 steady state, from the 41-year NAT-PCV production (GWM=TRUE arm).
#
# Site facts from vic_infra/sites/snellius.yaml (last_verified 2026-08-11):
#   scheduler.account = lwsei16647; budget products = cbuild, fat_genoa,
#   fat_rome, staging; 1.5 SBU/core-hour with a 24-core billing floor.
# 24 cores is the billing floor, so asking for fewer would cost the same.
# => 36 SBU/h.
#
# ORDERING CONSTRAINT: the monthly files of result_p{2,3,4} are rewritten
# IN PLACE by job maskgwm (26429174) + resyncgwm (26429175). Both must have
# finished before this job reads them -- concurrent HDF5 write/read on the
# same file gives torn reads. maskgwm only touches OUT_ENERGY_ERROR,
# OUT_WATER_ERROR and OUT_EVAP at 6 cell-months, never recharge or discharge,
# so the values this job produces are unaffected either way.
#
# Submit from the deployed checkout (ADR-0003):
#   cd /projects/0/prjs2087/vic/code/vic-parameterization-<sha8>
#   sbatch slurm/snellius/mf_monthly_means_prod41yr.slurm
set -uo pipefail

PY=/gpfs/home2/sliu/miniforge3/envs/vic_global/bin/python
REPO="${MFSS_REPO:-$SLURM_SUBMIT_DIR}"
PROD="${MFSS_PROD:-/scratch-shared/sliu/prod}"
OUT="${MFSS_OUT:-/projects/0/prjs2087/vic/archive/prod_natpcv_41yr_gwm_v1/mf_ss_inputs}"
DOMAIN="${MFSS_DOMAIN:-/projects/0/prjs2087/vic/data/domain/vic_global_5min_domain_nogl.nc}"
VIC_COMMIT="${MFSS_VIC_COMMIT:-e083c9f3}"
mkdir -p "$OUT/logs"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "repo=$REPO  commit=$(git -C "$REPO" rev-parse HEAD 2>&1)"
echo "repo dirty: $(git -C "$REPO" status --porcelain 2>&1 | wc -l) file(s)"
echo "prod=$PROD  out=$OUT  domain=$DOMAIN"

GLOB="$PROD/result_p*/prod_p*_monthly.*.nc"
ls -l $GLOB

$PY -u "$REPO/scripts/modflow_steadystate/monthly_mean_recharge_discharge.py" \
    --monthly-glob "$GLOB" \
    --recharge-var OUT_GWRECHARGE \
    --discharge-var OUT_DISCHARGE \
    --year-start 1979 --year-end 2019 \
    --domain "$DOMAIN" \
    --source-commit "wur-wsg/VIC $VIC_COMMIT" \
    --gwm-arm TRUE \
    --experiment "NAT-PCV 41-year production, GWM=TRUE arm (result_p1..p4)" \
    --output "$OUT/mean41yr_1979_2019_natpcv_gwm_v1.nc" \
    --qa-report "$OUT/mean41yr_1979_2019_natpcv_gwm_v1.nc.qa.json"
rc=$?
echo "mfmean41 exit=$rc $(date -Is)"
exit $rc
