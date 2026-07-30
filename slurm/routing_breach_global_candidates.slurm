#!/bin/bash
#SBATCH --job-name=routing-breach-global
#SBATCH --array=0-2
#SBATCH --time=08:00:00
#SBATCH --mem=64G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/routing_breach_global_%A_%a.out
#SBATCH --error=logs/routing_breach_global_%A_%a.err

set -euo pipefail

PROJECT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
CASES="${PROJECT}/manifests/experiments/routing_breach_global_candidates.csv"
SOURCE_DEM=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/save/flowdir/hydrosheds_dem_30s_average_5min_domain_nogl.tif
WBT=/lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/strict_generation/tools/WhiteboxTools_linux_amd64/WBT/whitebox_tools

mapfile -t case_rows < <(tail -n +2 "${CASES}")
IFS=, read -r case_id dist max_cost flat_increment fill min_dist \
  <<< "${case_rows[$SLURM_ARRAY_TASK_ID]}"

output_dir="${PROJECT}/work/routing_breach_sensitivity/global/${case_id}"
breached_dem="${output_dir}/breached_dem.tif"
flowdir="${output_dir}/flowdir.tif"
for target in "${breached_dem}" "${flowdir}"; do
  if [[ -e "${target}" ]]; then
    echo "Refusing to overwrite existing target: ${target}" >&2
    exit 3
  fi
done
mkdir -p "${output_dir}" logs

breach_args=(
  -r=BreachDepressionsLeastCost
  --max_procs=1
  -v
  "--dem=${SOURCE_DEM}"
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
