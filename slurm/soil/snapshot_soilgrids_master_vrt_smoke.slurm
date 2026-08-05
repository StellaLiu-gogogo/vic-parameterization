#!/usr/bin/env bash
#SBATCH --job-name=sg_vrt_snap
#SBATCH --time=00:20:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=1G
#SBATCH --output=logs/soil/soilgrids_vrt_snapshot_%j.out
#SBATCH --error=logs/soil/soilgrids_vrt_snapshot_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
url=https://files.isric.org/soilgrids/latest/data/sand/sand_5-15cm_mean.vrt
outdir="${project}/intermediate/soil/vic_soil_soilgrids2_cosby_5m_v1/master_vrt_snapshot_smoke_v1"
output="${outdir}/sand_5-15cm_mean.remote.vrt"
temporary="${outdir}/.sand_5-15cm_mean.remote.partial.${SLURM_JOB_ID}.vrt"

cd "${project}"
mkdir -p logs/soil "${outdir}"
test ! -e "${output}"
trap 'rm -f "${temporary}"' EXIT

curl --fail --location \
  --retry 10 --retry-all-errors --retry-delay 10 \
  --connect-timeout 30 --max-time 900 \
  --output "${temporary}" "${url}"
test "$(wc -c < "${temporary}")" -gt 5000000
mv "${temporary}" "${output}"
trap - EXIT
sha256sum "${output}"
