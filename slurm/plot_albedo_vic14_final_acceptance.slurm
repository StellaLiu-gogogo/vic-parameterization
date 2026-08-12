#!/bin/bash
#SBATCH --job-name=albedo-final-plots
#SBATCH --time=1-00:00:00
#SBATCH --mem=96G
#SBATCH --cpus-per-task=2
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_final_plots_%j.out
#SBATCH --error=logs/albedo_vic14_final_plots_%j.err

set -euo pipefail
inventory=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_MODIS_barren_acceptance_figure_inventory.json
if [[ -s "$inventory" ]]; then exit 0; fi
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_final_${SLURM_JOB_ID}"
export XDG_CACHE_HOME="${TMPDIR:-/tmp}/xdg_albedo_final_${SLURM_JOB_ID}"
conda run --no-capture-output -n vic_global python tools/plot_albedo_vic14_final_acceptance.py \
  --dynamic outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_dynamic_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --static outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --dynamic-cv work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_dynamic_annual_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --static-cv work/modis_regrid/cv/MCD12Q1_LC_Type2_Cv_VIC14_static_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --barren-diagnostic work/modis_regrid/global_albedo_2003_2022/qa/albedo_wsa_VIC14_barren_MODIS_vs_fixed_0p2_2003_2022.nc \
  --figure-root figures/modis_global_albedo/final_acceptance_MODIS_barren_candidate_2003_2022 \
  --inventory "$inventory" --stride 4
