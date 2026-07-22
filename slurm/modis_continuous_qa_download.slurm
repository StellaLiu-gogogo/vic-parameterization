#!/bin/bash
#SBATCH --job-name=modis-cont-qa-dl
#SBATCH --time=01:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/modis_continuous_qa_download_%j.out
#SBATCH --error=logs/modis_continuous_qa_download_%j.err

set -euo pipefail

cookie_jar="${TMPDIR:-/tmp}/earthdata_modis_cont_qa_${SLURM_JOB_ID}.cookies"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli download-year \
  --inventory manifests/qa_continuous_summer_biomes_2003.json \
  --year 2003 \
  --output-root cache/qa_continuous_matrix \
  --cookie-jar "$cookie_jar" \
  --minimum-free-gib 20
