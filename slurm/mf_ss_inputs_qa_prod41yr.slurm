#!/bin/bash
#SBATCH --job-name=mf_ss_qa
#SBATCH --output=logs/mf_ss_qa_%j.out
#SBATCH --error=logs/mf_ss_qa_%j.err
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=60G
#SBATCH --partition=main

# QA of the three MODFLOW steady-state hydrological inputs: the new 41-year
# NAT-PCV (GWM=TRUE) products against the placeholder products they replace,
# plus the August 2026 rebuild bankfull (bankfull_discharge_daily_v2.nc) that
# audit section 2.4 measured its figures on. That product is read-only here
# and is NOT the one the steady state uses.

# conda's gdal-activate.sh references unset variables, so enable strict mode
# only after activation
source ~/.bashrc
conda activate vic_global
set -euo pipefail

cd /lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
mkdir -p logs

ROOT=/lustre/nobackup/WUR/ESG/liu297/vic_global
NEW="${QA_NEW_DIR:-$ROOT/vic_parameter/outputs/modflow_steadystate/inputs_prod41yr_gwm_v1}"
OUT="${QA_OUT_DIR:-$NEW/qa}"
NEW_MEAN="${QA_NEW_MEAN:-$NEW/mean41yr_1979_2019_natpcv_gwm_v1.nc}"
NEW_BANK="${QA_NEW_BANK:-$NEW/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc}"
TAG="${QA_TAG:-prod41_gwm_v1}"

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "commit=$(git rev-parse HEAD)  dirty=$(git status --porcelain | wc -l) file(s)"
echo "tag=$TAG new_mean=$NEW_MEAN new_bank=$NEW_BANK out=$OUT"

python scripts/modflow_steadystate/qa_mf_ss_inputs.py \
    --new-mean     "$NEW_MEAN" \
    --new-bankfull "$NEW_BANK" \
    --ref-mean     "$ROOT/01oc_natural/99input_processing/inputmaps_vicwurmf/mean30year_1979_2010_vicwur5min.nc" \
    --ref-bankfull "$ROOT/01oc_natural/99input_processing/bankfull_discharge_daily_1979_2018.nc" \
    --audit-bankfull "$ROOT/01oc_natural/10mf_ss_rebuild/bankfull_discharge_daily_v2.nc" \
    --domain       "$ROOT/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc" \
    --outdir       "$OUT" \
    --tag          "$TAG"
echo "mf_ss_qa done $(date -Is)"
