#!/bin/bash
#SBATCH --job-name=albedo-hdf-sum
#SBATCH --time=00:30:00
#SBATCH --mem=2G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_raw_hdf_summary_%j.out
#SBATCH --error=logs/albedo_raw_hdf_summary_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
output="manifests/verification/global_albedo_2003_2022/raw_hdf_audit/MCD43A3_${ALBEDO_YEAR}_raw_hdf_readability_sha256_audit.json"
[[ ! -e "$output" ]] || { echo "Refusing to overwrite $output" >&2; exit 1; }
conda run --no-capture-output -n vic_global python tools/summarize_albedo_raw_hdf_audit.py \
  --year "$ALBEDO_YEAR" --tile-list manifests/production/global_2003/tiles.txt \
  --audit-dir manifests/verification/global_albedo_2003_2022/raw_hdf_audit --output "$output"
