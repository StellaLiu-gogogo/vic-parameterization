#!/bin/bash
#SBATCH --job-name=veg-lib-build-qa
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/vegetation_library/build_qa_%j.out
#SBATCH --error=logs/vegetation_library/build_qa_%j.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
REFERENCE=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
PRODUCT=${PROJECT}/outputs/natural/vegetation_library/vegetation_library_vic14_legacy5min_v1.nc
cd "${PROJECT}"
mkdir -p logs/vegetation_library "$(dirname "${PRODUCT}")" figures/natural/vegetation_library_vic14_legacy5min_v1 manifests/verification/vegetation_library
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"
python tools/build_vegetation_library.py --template "${REFERENCE}" --output "${PRODUCT}"
python tools/qa_plot_vegetation_library.py \
  --library "${PRODUCT}" --parameter "${REFERENCE}" \
  --output-dir figures/natural/vegetation_library_vic14_legacy5min_v1 \
  --manifest manifests/verification/vegetation_library/vegetation_library_vic14_legacy5min_v1.json
