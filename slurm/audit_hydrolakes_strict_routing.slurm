#!/usr/bin/env bash
#SBATCH --job-name=lake_route_audit
#SBATCH --time=06:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=64G
#SBATCH --output=logs/audit_hydrolakes_strict_routing_%j.out
#SBATCH --error=logs/audit_hydrolakes_strict_routing_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
: "${ROUTING_CONSTRAINT_EXTRACTED:?export successful extraction directory}"
: "${ROUTING_CONSTRAINT_CENTER_RASTERS:?export reviewed center-raster directory}"
: "${ROUTING_CONSTRAINT_CENTER_MANIFEST:?export reviewed center-raster manifest}"
routing=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/routing_param/vic_global_5min_routing_param_strict_domain_nogl_python.nc
output_json="${project}/manifests/verification/routing/hydrolakes_strict_${SLURM_JOB_ID}.json"
output_csv="${project}/diagnostics/tables/hydrolakes_strict_${SLURM_JOB_ID}.csv"

cd "${project}"
mkdir -p logs diagnostics/tables
export PYTHONPATH="${project}/src:${project}"

conda run -n vic_global python tools/audit_hydrolakes_strict_routing.py \
  --lake-raster "${ROUTING_CONSTRAINT_CENTER_RASTERS}/hydrolakes_id_30s.tif" \
  --basin-raster "${ROUTING_CONSTRAINT_CENTER_RASTERS}/hydrobasins_level12_id_30s.tif" \
  --raster-manifest "${ROUTING_CONSTRAINT_CENTER_MANIFEST}" \
  --extracted "${ROUTING_CONSTRAINT_EXTRACTED}" \
  --routing "${routing}" \
  --output-json "${output_json}" \
  --output-csv "${output_csv}"
