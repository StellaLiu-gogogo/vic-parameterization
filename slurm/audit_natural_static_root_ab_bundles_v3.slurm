#!/bin/bash
#SBATCH --job-name=audit-nats-v3
#SBATCH --partition=main
#SBATCH --array=0-1%2
#SBATCH --time=12:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/natural_bundle/audit_v3_%A_%a.out
#SBATCH --error=logs/natural_bundle/audit_v3_%A_%a.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
DYNCV=${PROJECT}/outputs/natural/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001_barren_fallback_v1.nc
DOMAIN=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
BUNDLE_DIR=${PROJECT}/outputs/natural/bundles
MANIFEST_DIR=${PROJECT}/manifests/verification/natural_bundle
PREFLIGHT=/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC_monthly_veghist/tests/preflight/check_parameter_bundle.py

if [[ "${SLURM_ARRAY_TASK_ID}" == 0 ]]; then
  VARIANT=root-a
  V2=${BUNDLE_DIR}/v2/vic_global_5min_natural_static_soil-v10_root-a_v2.nc
  V3=${BUNDLE_DIR}/v3/vic_global_5min_natural_static_soil-v10_root-a_v3.nc
else
  VARIANT=root-b
  V2=${BUNDLE_DIR}/v2/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v2.nc
  V3=${BUNDLE_DIR}/v3/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc
fi

cd "${PROJECT}"
mkdir -p logs/natural_bundle "${MANIFEST_DIR}"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/audit_natural_static_bundle_v3_union.py \
  --v3 "${V3}" --v2 "${V2}" \
  --dynamic-cv "${DYNCV}" --domain "${DOMAIN}" \
  --sidecar "${BUNDLE_DIR}/v3/union_tile_additions_${VARIANT}_v3.nc" \
  --json "${MANIFEST_DIR}/natural_static_v3_union_audit_${VARIANT}.json" \
  --epsilon 1e-6 --fcanopy-floor 1.001e-4 --nbare 1

python "${PREFLIGHT}" "${V3}" "${DOMAIN}" --nbare 1 \
  --json "${MANIFEST_DIR}/natural_static_v3_preflight_${VARIANT}.json"
