#!/usr/bin/env bash
#SBATCH --job-name=sg_vrt_snap24
#SBATCH --array=0-23%4
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --output=logs/soil/soilgrids_vrt_snapshot24_%A_%a.out
#SBATCH --error=logs/soil/soilgrids_vrt_snapshot24_%A_%a.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
root=https://files.isric.org/soilgrids/latest/data
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/master_vrt_snapshot_v1"
properties=(sand silt clay bdod)
depths=(0-5cm 5-15cm 15-30cm 30-60cm 60-100cm 100-200cm)
property=${properties[$((SLURM_ARRAY_TASK_ID / 6))]}
depth=${depths[$((SLURM_ARRAY_TASK_ID % 6))]}
stem="${property}_${depth}_mean"
url="${root}/${property}/${stem}.vrt"
remote="${outdir}/${stem}.remote.vrt"
local="${outdir}/${stem}.local_remote_tiles.vrt"
temporary="${outdir}/.${stem}.remote.partial.${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}.vrt"

cd "${project}"
mkdir -p logs/soil "${outdir}"
trap 'rm -f "${temporary}"' EXIT

if [[ ! -e "${remote}" ]]; then
  curl --fail --location \
    --retry 10 --retry-all-errors --retry-delay 10 \
    --connect-timeout 30 --max-time 3600 \
    --output "${temporary}" "${url}"
  test "$(wc -c < "${temporary}")" -gt 1000000
  mv "${temporary}" "${remote}"
fi
trap - EXIT

export PYTHONPATH=src
if [[ ! -e "${local}" ]]; then
  conda run -n vic_global python -m vic_parameter.soil.cli \
    rewrite-soilgrids-vrt "${remote}" "${local}" --property "${property}"
fi
sha256sum "${remote}" "${local}"
