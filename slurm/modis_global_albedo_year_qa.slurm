#!/bin/bash
#SBATCH --job-name=albedo-year-qa
#SBATCH --time=04:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_year_qa_%j.out
#SBATCH --error=logs/albedo_year_qa_%j.err

set -euo pipefail
: "${ALBEDO_YEAR:?Submit with --export=ALL,ALBEDO_YEAR=YYYY}"

input="work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_monthly.nc"
diagnostic="work/modis_regrid/global_albedo_2003_2022/qa/MCD43A3_${ALBEDO_YEAR}_global_qa.nc"
report="manifests/verification/global_albedo_2003_2022/mosaic/MCD43A3_${ALBEDO_YEAR}_global_qa.json"
figure_dir="figures/modis_global_albedo/${ALBEDO_YEAR}"

test -s "$input"
if [[ -s "$diagnostic" && -s "$report" ]]; then
  echo "QA output exists; skipping MCD43A3 ${ALBEDO_YEAR}"
  exit 0
fi
if [[ -e "$diagnostic" || -e "$report" ]]; then
  echo "Incomplete QA pair; refusing to overwrite" >&2
  exit 1
fi

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_qa_${ALBEDO_YEAR}_${SLURM_JOB_ID}"
mkdir -p "$MPLCONFIGDIR"
conda run --no-capture-output -n vic_global python \
  tools/qa_global_continuous_mosaic.py \
  --input "$input" \
  --diagnostic-output "$diagnostic" \
  --report "$report" \
  --figure-dir "$figure_dir"
