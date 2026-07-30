#!/usr/bin/env bash
#SBATCH --job-name=qa_route30s
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --output=logs/qa_routing_mainstem_30s_%j.out
#SBATCH --error=logs/qa_routing_mainstem_30s_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
strict=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/routing_param/vic_global_5min_routing_param_strict_domain_nogl_python.nc
mainstem="${project}/work/routing/routing_hydrosheds30s_mainstem_5min_topology_nogl.nc"
topology_report="${project}/diagnostics/tables/routing_hydrosheds30s_mainstem_5min_topology.json"
comparison_report="${project}/diagnostics/tables/routing_strict_vs_hydrosheds30s_mainstem_5min.json"
comparison_figure="${project}/figures/routing/routing_strict_vs_hydrosheds30s_mainstem_5min.png"

cd "${project}"
mkdir -p logs diagnostics/tables figures/routing
source /home/WUR/liu297/miniconda3/etc/profile.d/conda.sh
conda activate vic_global
export PYTHONPATH="${project}:${project}/src"
export MPLCONFIGDIR="${project}/work/matplotlib"
mkdir -p "${MPLCONFIGDIR}"

python tools/audit_river_routing_topology.py \
  "${mainstem}" \
  "${topology_report}"

python tools/compare_routing_candidates.py \
  --route-a "${strict}" \
  --route-b "${mainstem}" \
  --label-a "strict 5min DEM-D8" \
  --label-b "HydroSHEDS 30arcsec mainstem" \
  --output-json "${comparison_report}" \
  --output-figure "${comparison_figure}"
