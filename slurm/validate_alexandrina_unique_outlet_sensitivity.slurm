#!/usr/bin/env bash
#SBATCH --job-name=alex_unique_qa
#SBATCH --time=02:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=48G
#SBATCH --output=logs/validate_alexandrina_unique_outlet_sensitivity_%j.out
#SBATCH --error=logs/validate_alexandrina_unique_outlet_sensitivity_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
strict=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/routing_param/vic_global_5min_routing_param_strict_domain_nogl_python.nc
stations=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10Analysis/01paper/03Plot_discharge_grdc/codex/grdc_stations_mapped_daily_ge10yrs.csv
output="${project}/diagnostics/routing_scientific_assessment_20260804/alexandrina_unique_grdc_${SLURM_JOB_ID}"

cd "${project}"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python tools/validate_routing_grdc.py \
  --candidate "hybrid_keep_lake_terminals=${project}/work/routing/mainstem30s_center_sink_fallback_dateline6_topology_candidate_20260803.nc" \
  --candidate "hybrid_six_cell_mainstem=${project}/work/routing/mainstem30s_center_sink_fallback_dateline6_alexandrina_strictpath_sensitivity_20260804.nc" \
  --candidate "hybrid_unique_lake_outlet=${project}/work/routing/mainstem30s_center_sink_fallback_dateline6_alexandrina_unique_outlet_candidate_20260804.nc" \
  --area-reference "${strict}" \
  --stations "${stations}" \
  --output-dir "${output}" \
  --thresholds 100,500,1000 \
  --search-radius-km 25
