#!/bin/bash
#SBATCH --job-name=veg-lib-audit
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --output=logs/vegetation_library/audit_%j.out
#SBATCH --error=logs/vegetation_library/audit_%j.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
PARAMETER=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
cd "${PROJECT}"
mkdir -p logs/vegetation_library manifests/source_audit
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"
python -u tools/audit_legacy_vegetation_library.py \
  --parameter "${PARAMETER}" \
  --output manifests/source_audit/legacy_5min_vegetation_library.json \
  --row-stride 8
