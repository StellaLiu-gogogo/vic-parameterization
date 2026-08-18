#!/bin/bash
#SBATCH --job-name=root-a-build-qa
#SBATCH --partition=main
#SBATCH --time=04:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/root_a/root_a_%j.out
#SBATCH --error=logs/root_a/root_a_%j.err

set -eo pipefail

PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
REFERENCE=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_params_nogl.nc
OUTPUT=${PROJECT}/outputs/natural/root/root_vic14_legacy5min_v1.nc
FIGURES=${PROJECT}/figures/natural/root_vic14_legacy5min_v1
MANIFEST=${PROJECT}/manifests/verification/root/root_vic14_legacy5min_v1.json

cd "${PROJECT}"
mkdir -p logs/root_a "$(dirname "${OUTPUT}")" "${FIGURES}" "$(dirname "${MANIFEST}")"

source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/build_root_a.py \
  --template "${REFERENCE}" \
  --contract configs/root_vic14_legacy5min_v1.yaml \
  --output "${OUTPUT}"

python tools/qa_plot_root_a.py \
  --root "${OUTPUT}" \
  --parameter "${REFERENCE}" \
  --output-dir "${FIGURES}" \
  --manifest "${MANIFEST}"
