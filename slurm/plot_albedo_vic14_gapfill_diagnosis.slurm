#!/bin/bash
#SBATCH --job-name=albedo-gap-plots
#SBATCH --time=02:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_gap_plots_%j.out
#SBATCH --error=logs/albedo_vic14_gap_plots_%j.err

set -euo pipefail
report=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfill_diagnosis_2003_2022.json
map=work/modis_regrid/global_albedo_2003_2022/qa/albedo_wsa_VIC14_gapfill_diagnosis_2003_2022.nc
inventory=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_gapfill_diagnosis_figure_inventory.json
if [[ -s "$inventory" ]]; then exit 0; fi
[[ -s "$report" && -s "$map" ]] || { echo "missing plot input" >&2; exit 1; }
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_gap_${SLURM_JOB_ID}"
conda run --no-capture-output -n vic_global python tools/plot_albedo_vic14_gapfill_diagnosis.py \
  --report "$report" --map "$map" --figure-dir figures/modis_global_albedo/vic14_gapfill_diagnosis_2003_2022 \
  --inventory "$inventory" --stride 4
