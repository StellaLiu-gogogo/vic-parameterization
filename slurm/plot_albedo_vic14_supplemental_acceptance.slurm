#!/bin/bash
#SBATCH --job-name=albedo-supp-plots
#SBATCH --time=02:00:00
#SBATCH --mem=24G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/albedo_vic14_supp_plots_%j.out
#SBATCH --error=logs/albedo_vic14_supp_plots_%j.err
set -euo pipefail
inventory=manifests/verification/global_albedo_2003_2022/vic14/albedo_wsa_VIC14_MODIS_barren_supplemental_figure_inventory.json
[[ ! -e "$inventory" ]] || exit 0
export MPLCONFIGDIR="${TMPDIR:-/tmp}/mpl_albedo_supp_${SLURM_JOB_ID}"
conda run --no-capture-output -n vic_global python tools/plot_albedo_vic14_supplemental_acceptance.py \
  --static outputs/vegetation/albedo_candidates/albedo_wsa_VIC14_static_gapfilled_MODIS_barren_2003_2022_domain_nogl_cv_gt_0p001.nc \
  --diagnostic work/modis_regrid/global_albedo_2003_2022/qa/albedo_wsa_VIC14_barren_MODIS_vs_fixed_0p2_2003_2022.nc \
  --output-dir figures/modis_global_albedo/final_acceptance_MODIS_barren_candidate_2003_2022/supplemental \
  --inventory "$inventory"
