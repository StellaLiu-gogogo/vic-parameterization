#!/bin/bash
#SBATCH --job-name=root-b-zeng
#SBATCH --partition=main
#SBATCH --time=06:00:00
#SBATCH --mem=128G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/root_b/root_b_%j.out
#SBATCH --error=logs/root_b/root_b_%j.err

set -eo pipefail

PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
SOIL=${PROJECT}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc
OUTPUT=${PROJECT}/outputs/natural/root/root_zeng2001_igbp_soil_v10_v1.nc

cd "${PROJECT}"
mkdir -p logs/root_b "$(dirname "${OUTPUT}")"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/build_root_b_zeng.py \
  --soil "${SOIL}" \
  --contract configs/root_zeng2001_igbp_v1.yaml \
  --output "${OUTPUT}"
