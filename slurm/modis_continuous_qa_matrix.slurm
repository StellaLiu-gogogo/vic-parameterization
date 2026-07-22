#!/bin/bash
#SBATCH --job-name=modis-cont-matrix
#SBATCH --time=01:00:00
#SBATCH --mem=6G
#SBATCH --cpus-per-task=1
#SBATCH --array=0-11%4
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/modis_continuous_matrix_%A_%a.out
#SBATCH --error=logs/modis_continuous_matrix_%A_%a.err

set -euo pipefail
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.qa_matrix_cli \
  --inventory manifests/qa_continuous_summer_biomes_2003.json \
  --index "$SLURM_ARRAY_TASK_ID" \
  --input-root cache/qa_continuous_matrix \
  --mcd12-root cache/raw \
  --output-root work/modis_regrid/qa_continuous_matrix \
  --map-root diagnostics/maps/qa_continuous_matrix \
  --report-root manifests/verification/qa_continuous_matrix \
  --oversample 20
