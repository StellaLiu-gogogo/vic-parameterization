#!/bin/bash
#SBATCH --job-name=alb-jul03-dl2
#SBATCH --time=00:30:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_july2003_download_v2_%j.out
#SBATCH --error=logs/albedo_july2003_download_v2_%j.err

set -euo pipefail
cookie_jar="${TMPDIR:-/tmp}/earthdata_albedo_july_v2_${SLURM_JOB_ID}.cookies"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli download-year \
  --inventory manifests/qa_albedo_july2003_h17v00_h21v06_v2.json \
  --year 2003 --output-root cache/qa_albedo_july2003 \
  --cookie-jar "$cookie_jar" --minimum-free-gib 20
