#!/usr/bin/env bash
#SBATCH --job-name=route_raster30s
#SBATCH --time=12:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=32G
#SBATCH --output=logs/rasterize_routing_constraints_30s_%j.out
#SBATCH --error=logs/rasterize_routing_constraints_30s_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
# Set this to the successful extraction directory after its manifest passes.
: "${ROUTING_CONSTRAINT_EXTRACTED:?export ROUTING_CONSTRAINT_EXTRACTED first}"
: "${ROUTING_LAKE_SEMANTICS:?set center or all_touched explicitly}"
: "${ROUTING_BASIN_OVERLAP_POLICY:?set fail or mask_ambiguous explicitly}"
direction="${project}/cache/routing/hydrosheds_v1_1/flow_direction/hyd_glo_dir_30s.tif"
accumulation="${project}/cache/routing/hydrosheds_v1_1/flow_accumulation/hyd_glo_acc_30s.tif"
domain=/lustre/nobackup/WUR/ESG/liu297/vic_global/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc
output="${project}/cache/routing/constraints/rasterized_${SLURM_JOB_ID}"
manifest="${project}/manifests/verification/routing/constraints_rasterized_${SLURM_JOB_ID}.json"

cd "${project}"
mkdir -p logs
export PYTHONPATH="${project}/src:${project}"

conda run -n vic_global python tools/rasterize_routing_constraints_30s.py \
  --extracted "${ROUTING_CONSTRAINT_EXTRACTED}" \
  --direction "${direction}" \
  --accumulation "${accumulation}" \
  --domain "${domain}" \
  --output-dir "${output}" \
  --manifest "${manifest}" \
  --lake-semantics "${ROUTING_LAKE_SEMANTICS}" \
  --basin-overlap-policy "${ROUTING_BASIN_OVERLAP_POLICY}"
