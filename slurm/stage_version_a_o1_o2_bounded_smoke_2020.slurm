#!/usr/bin/env bash
#SBATCH --job-name=stage_o1_o2
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --mem=8G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/stage_o1_o2_%j.out
#SBATCH --error=logs/human_impact/stage_o1_o2_%j.err

set -euo pipefail

case_root="work/human_impact/option2_bounded_smoke_2020"
ncks="/home/WUR/liu297/miniconda3/envs/nco_env/bin/ncks"
subset=( -O -d lat,973,976 -d lon,3189,3192 )

"${ncks}" "${subset[@]}" outputs/human_impact/version_a/v1/vic_global_5min_HumanImpact_VersionA_16class_soil-v10_root-b_v2.nc "${case_root}/params_v2.nc"
"${ncks}" "${subset[@]}" work/human_impact/landuse_forcing_v5/coverage_VersionA_v5_2020.nc "${case_root}/o1/annual_2020.nc"

for variable in tas pr ps rlds rsds vp sfcwind; do
  "${ncks}" "${subset[@]}" "/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp126_humanimpacted/forcing/climate/${variable}/${variable}-2020.nc" "${case_root}/met/${variable}-2020_v2.nc"
done

export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/repeat_annual_cv_monthly.py \
  --annual "${case_root}/o1/annual_2020.nc" --year 2020 --output "${case_root}/o1/cv_2020.nc"
