#!/usr/bin/env bash
#SBATCH --job-name=mirca_v2_o2
#SBATCH --partition=main
#SBATCH --array=0-3%4
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/mirca_v2_option2_%A_%a.out
#SBATCH --error=logs/human_impact/mirca_v2_option2_%A_%a.err

set -euo pipefail

years=(2000 2005 2010 2015)
year="${years[$SLURM_ARRAY_TASK_ID]}"
annual_year="${year}"
if [[ "${year}" == 2000 ]]; then
  annual_year=2003
fi
root="raw/human_impact/mirca_os_v2/monthly_growing_area"
monthly="work/human_impact/mirca/management_v2/MIRCA-OS_v2_management_diagnostics_${year}_5min_domain_exact.nc"
annual="work/human_impact/version_a_cv16_barren_baseline_v5/HumanImpact_VersionA_Cv16_barren_baseline_v5_${annual_year}_5min_domain_nogl.nc"
domain="/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/domain/global/vic_global_5min_domain_nogl.nc"
report="manifests/human_impact/mirca_v2_monthly_option2_snapshot_${year}_QA.json"

export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/build_mirca_management_year.py \
  --mirca-root "${root}" --year "${year}" --output "${monthly}"
conda run -n vic_global python tools/audit_mirca_v2_monthly_option2_snapshot.py \
  --monthly "${monthly}" --annual-cv "${annual}" --domain "${domain}" \
  --year "${year}" --output "${report}"
