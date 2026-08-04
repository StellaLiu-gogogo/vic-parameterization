#!/usr/bin/env bash
#SBATCH --job-name=route_basin_topo
#SBATCH --time=24:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=128G
#SBATCH --output=logs/build_basin_constrained_topology_30s_%j.out
#SBATCH --error=logs/build_basin_constrained_topology_30s_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
: "${ROUTING_CONSTRAINT_EXTRACTED:?export successful extraction directory}"
: "${ROUTING_CONSTRAINT_RASTERS:?export successful center or all_touched + mask_ambiguous directory}"
: "${ROUTING_CONSTRAINT_MANIFEST:?export successful raster manifest}"
direction="${project}/cache/routing/hydrosheds_v1_1/flow_direction/hyd_glo_dir_30s.tif"
accumulation="${project}/cache/routing/hydrosheds_v1_1/flow_accumulation/hyd_glo_acc_30s.tif"
strict=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/routing_param/vic_global_5min_routing_param_strict_domain_nogl_python.nc
output="${project}/work/routing/basin_constrained_topology_${SLURM_JOB_ID}.nc"
report="${project}/manifests/verification/routing/basin_constrained_topology_${SLURM_JOB_ID}.json"

cd "${project}"
mkdir -p logs work/routing
export PYTHONPATH="${project}/src:${project}"

conda run -n vic_global python tools/build_basin_constrained_topology_30s.py \
  --direction "${direction}" \
  --accumulation "${accumulation}" \
  --basin-raster "${ROUTING_CONSTRAINT_RASTERS}/hydrobasins_level12_id_30s.tif" \
  --lake-raster "${ROUTING_CONSTRAINT_RASTERS}/hydrolakes_id_30s.tif" \
  --constraint-manifest "${ROUTING_CONSTRAINT_MANIFEST}" \
  --extracted "${ROUTING_CONSTRAINT_EXTRACTED}" \
  --strict-routing "${strict}" \
  --output "${output}" \
  --report "${report}" \
  --coarse-block-rows 4 \
  --max-steps 400
