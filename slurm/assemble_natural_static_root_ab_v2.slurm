#!/bin/bash
#SBATCH --job-name=assemble-nats-v2
#SBATCH --partition=main
#SBATCH --array=0-1%2
#SBATCH --time=12:00:00
#SBATCH --mem=128G
#SBATCH --cpus-per-task=4
#SBATCH --output=logs/natural_bundle/assemble_v2_%A_%a.out
#SBATCH --error=logs/natural_bundle/assemble_v2_%A_%a.err

set -eo pipefail
PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
SOIL=${PROJECT}/candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc
SNOW=${PROJECT}/outputs/snowbands/snowbands_hydrosheds_5min_nogl.nc
VEG=${PROJECT}/outputs/natural/components/natural_static_vegetation_barren_fallback_soil-v10-grid_v2.nc
LIBRARY=${PROJECT}/outputs/natural/vegetation_library/vegetation_library_vic14_legacy5min_v1.nc
OUTPUT_DIR=${PROJECT}/outputs/natural/bundles/v2

if [[ "${SLURM_ARRAY_TASK_ID}" == 0 ]]; then
  ROOT=${PROJECT}/outputs/natural/root/root_vic14_legacy5min_v1.nc
  ROOT_LABEL=Root-A
  OUTPUT=${OUTPUT_DIR}/vic_global_5min_natural_static_soil-v10_root-a_v2.nc
else
  ROOT=${PROJECT}/outputs/natural/root/root_zeng2001_igbp_soil_v10_v1.nc
  ROOT_LABEL=Root-B
  OUTPUT=${OUTPUT_DIR}/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v2.nc
fi

cd "${PROJECT}"
mkdir -p logs/natural_bundle "${OUTPUT_DIR}"
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vic_global
set -u
export PYTHONPATH="${PROJECT}/src${PYTHONPATH:+:${PYTHONPATH}}"

python tools/assemble_natural_static_bundle.py \
  --soil-template "${SOIL}" --snowbands "${SNOW}" --vegetation "${VEG}" \
  --root "${ROOT}" --vegetation-library "${LIBRARY}" \
  --output "${OUTPUT}" --root-label "${ROOT_LABEL}"
