#!/bin/bash
#SBATCH --job-name=cont-year-dl
#SBATCH --array=0-2
#SBATCH --time=08:00:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/continuous_year_download_%A_%a.out
#SBATCH --error=logs/continuous_year_download_%A_%a.err

set -euo pipefail
products=(MCD15A2H MOD13A1 MCD43A3)
product="${products[$SLURM_ARRAY_TASK_ID]}"
inventory="manifests/pilot_2003_h18v03/${product}_2003_h18v03_inventory.json"
cookie_jar="${TMPDIR:-/tmp}/earthdata_${product}_${SLURM_JOB_ID}.cookies"
touch "$cookie_jar"
chmod 600 "$cookie_jar"
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python -m vic_parameter.modis.cli download-year \
  --inventory "$inventory" --year 2003 \
  --output-root cache/pilot_2003_h18v03 \
  --cookie-jar "$cookie_jar" --minimum-free-gib 20
