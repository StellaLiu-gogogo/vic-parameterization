#!/bin/bash
#SBATCH --job-name=routing-breach-combo
#SBATCH --array=0-47%8
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/routing_breach_combo_%A_%a.out
#SBATCH --error=logs/routing_breach_combo_%A_%a.err

set -euo pipefail

PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
CASES="${PROJECT}/manifests/experiments/routing_breach_sensitivity_combinations.csv"
REGIONS="${PROJECT}/manifests/experiments/routing_breach_pilot_regions.csv"
SOURCE_DEM=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/flowdir/hydrosheds_dem_30s_average_5min_domain_nogl.tif
WBT=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/tools/WhiteboxTools_linux_amd64/WBT/whitebox_tools

mapfile -t case_rows < <(tail -n +2 "${CASES}")
mapfile -t region_rows < <(tail -n +2 "${REGIONS}")
nregions=${#region_rows[@]}
case_index=$((SLURM_ARRAY_TASK_ID / nregions))
region_index=$((SLURM_ARRAY_TASK_ID % nregions))

IFS=, read -r case_id dist max_cost flat_increment fill min_dist changed_factor \
  <<< "${case_rows[$case_index]}"
IFS=, read -r region core_west core_east core_south core_north \
  buffer_west buffer_east buffer_south buffer_north \
  <<< "${region_rows[$region_index]}"

output_dir="${PROJECT}/work/routing_breach_sensitivity/combinations/${case_id}/${region}"
report="${PROJECT}/diagnostics/routing_breach_sensitivity/combinations/${case_id}/${region}.json"
input_dem="${output_dir}/input_dem_buffered.tif"
breached_dem="${output_dir}/breached_dem.tif"
flowdir="${output_dir}/flowdir.tif"

for target in "${input_dem}" "${breached_dem}" "${flowdir}" "${report}"; do
  if [[ -e "${target}" ]]; then
    echo "Refusing to overwrite existing target: ${target}" >&2
    exit 3
  fi
done
mkdir -p "${output_dir}" "$(dirname "${report}")" logs

gdal_translate \
  -projwin "${buffer_west}" "${buffer_north}" "${buffer_east}" "${buffer_south}" \
  -of GTiff -co COMPRESS=DEFLATE -co TILED=YES \
  "${SOURCE_DEM}" "${input_dem}"

breach_args=(
  -r=BreachDepressionsLeastCost
  --max_procs=1
  -v
  "--dem=${input_dem}"
  "--output=${breached_dem}"
  "--dist=${dist}"
  "--max_cost=${max_cost}"
  "--flat_increment=${flat_increment}"
)
if [[ "${fill}" == "true" ]]; then
  breach_args+=(--fill)
fi
if [[ "${min_dist}" == "true" ]]; then
  breach_args+=(--min_dist)
fi
"${WBT}" "${breach_args[@]}"
"${WBT}" -r=D8Pointer --max_procs=1 -v \
  "--dem=${breached_dem}" "--output=${flowdir}"

export PYTHONPATH=src
conda run --no-capture-output -n vic_global python \
  tools/qa_breach_sensitivity_case.py \
  --input-dem "${input_dem}" \
  --breached-dem "${breached_dem}" \
  --flowdir "${flowdir}" \
  --core-west "${core_west}" \
  --core-east "${core_east}" \
  --core-south "${core_south}" \
  --core-north "${core_north}" \
  --case-id "${case_id}" \
  --region "${region}" \
  --output "${report}"
