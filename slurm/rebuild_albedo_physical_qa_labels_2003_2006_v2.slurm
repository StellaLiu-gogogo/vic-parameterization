#!/bin/bash
#SBATCH --job-name=albedo-qa-label-v3
#SBATCH --array=2003-2006%4
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_physical_qa_labels_v3_%A_%a.out
#SBATCH --error=logs/albedo_physical_qa_labels_v3_%A_%a.err

set -euo pipefail
year="${SLURM_ARRAY_TASK_ID}"
input="work/modis_regrid/global_albedo_2003_2022/mosaic/MCD43A3_${year}_global_monthly.nc"
diagnostic="work/modis_regrid/global_albedo_2003_2022/qa_v3_lctype2_labels/MCD43A3_${year}_global_physical_qa_LCType2_labels_v3.nc"
report="manifests/verification/global_albedo_2003_2022/mosaic_v3_lctype2_labels/MCD43A3_${year}_global_physical_qa_LCType2_labels_v3.json"
figure_dir="figures/modis_global_albedo/${year}/physical_v3_lctype2_labels"

for path in "$diagnostic" "$report"; do
  if [[ -e "$path" ]]; then
    echo "Refusing to overwrite $path" >&2
    exit 1
  fi
done

export PYTHONPATH=src
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_physical_labels_v3_${year}_${SLURM_JOB_ID}"
conda run --no-capture-output -n vic_global python tools/qa_albedo_physical_global.py \
  --input "$input" \
  --diagnostic-output "$diagnostic" \
  --report "$report" \
  --figure-dir "$figure_dir" \
  --months 1 4 7 10
