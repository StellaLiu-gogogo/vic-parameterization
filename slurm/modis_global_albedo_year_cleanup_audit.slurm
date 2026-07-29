#!/bin/bash
#SBATCH --job-name=albedo-cleanup-audit
#SBATCH --time=02:00:00
#SBATCH --mem=4G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_cleanup_audit_%j.out
#SBATCH --error=logs/albedo_cleanup_audit_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
export PYTHONPATH=src
conda run --no-capture-output -n vic_global python tools/audit_albedo_year_cleanup.py \
  --year "$ALBEDO_YEAR" \
  --report "manifests/verification/global_albedo_2003_2022/cleanup/MCD43A3_${ALBEDO_YEAR}_cleanup_eligibility.json"
