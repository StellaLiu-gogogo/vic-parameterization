#!/usr/bin/env bash
#SBATCH --job-name=route_grdc_qa
#SBATCH --time=04:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=48G
#SBATCH --output=logs/validate_routing_grdc_%j.out
#SBATCH --error=logs/validate_routing_grdc_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
strict=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/routing_param/vic_global_5min_routing_param_strict_domain_nogl_python.nc
stations=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/10Analysis/01paper/03Plot_discharge_grdc/codex/grdc_stations_mapped_daily_ge10yrs.csv
output="${project}/diagnostics/routing_scientific_assessment_20260803/grdc_${SLURM_JOB_ID}"
: "${ROUTING_GRDC_RADIUS_KM:=100}"

cd "${project}"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python tools/validate_routing_grdc.py \
  --candidate "strict=${strict}" \
  --candidate "mainstem30s=${project}/work/routing/routing_hydrosheds30s_mainstem_5min_topology_nogl.nc" \
  --candidate "basin_center=${project}/work/routing/basin_constrained_topology_41819187.nc" \
  --candidate "basin_all_touched=${project}/work/routing/basin_constrained_topology_41819188.nc" \
  --candidate "mainstem30s_sink_fallback=${project}/work/routing/mainstem30s_center_sink_fallback_topology_candidate_20260803.nc" \
  --area-reference "${strict}" \
  --stations "${stations}" \
  --output-dir "${output}" \
  --thresholds 100,500,1000 \
  --search-radius-km "${ROUTING_GRDC_RADIUS_KM}"
