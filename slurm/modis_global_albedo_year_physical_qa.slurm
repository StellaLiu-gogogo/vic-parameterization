#!/bin/bash
#SBATCH --job-name=albedo-physical-qa
#SBATCH --time=08:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_physical_qa_%j.out
#SBATCH --error=logs/albedo_year_physical_qa_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"
[[ "$ALBEDO_YEAR" =~ ^20(0[3-9]|1[0-9]|2[0-2])$ ]]

input="work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_monthly.nc"
diagnostic="work/modis_regrid/global_albedo_2003_2022/qa/MCD43A3_${ALBEDO_YEAR}_global_physical_qa.nc"
report="manifests/verification/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_physical_qa.json"
figure_dir="figures/modis_global_albedo/${ALBEDO_YEAR}/physical"

test -s "$input"
if [[ -s "$diagnostic" && -s "$report" ]]; then
  echo "Physical QA output exists; skipping MCD43A3 ${ALBEDO_YEAR}"
  exit 0
fi
if [[ -e "$diagnostic" || -e "$report" ]]; then
  echo "Incomplete physical QA output pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_physical_${ALBEDO_YEAR}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python \
  tools/qa_albedo_physical_global.py \
  --input "$input" \
  --diagnostic-output "$diagnostic" \
  --report "$report" \
  --figure-dir "$figure_dir" \
  --months 1 4 7 10 \
  --lat-block 24 \
  --plot-stride 4
