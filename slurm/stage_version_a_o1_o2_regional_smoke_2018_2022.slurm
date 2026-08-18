#!/usr/bin/env bash
#SBATCH --job-name=stage_o2_5yr
#SBATCH --partition=main
#SBATCH --array=2018-2022%5
#SBATCH --time=01:30:00
#SBATCH --mem=10G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/human_impact/stage_o2_5yr_%A_%a.out
#SBATCH --error=logs/human_impact/stage_o2_5yr_%A_%a.err

set -euo pipefail

year="${SLURM_ARRAY_TASK_ID}"
case_root="work/human_impact/option2_regional_smoke_2018_2022"
ncks="/home/WUR/liu297/miniconda3/envs/nco_env/bin/ncks"
subset=( -O -d lat,973,976 -d lon,3189,3192 )
mkdir -p "${case_root}"/{met,o1,o2,results_union/o1,results_union/o2}

if [[ "${year}" == 2018 ]]; then
  cp work/human_impact/option2_bounded_smoke_2020/domain.nc "${case_root}/domain.nc"
  "${ncks}" "${subset[@]}" \
    outputs/human_impact/version_a/option2/v1/vic_global_5min_HumanImpact_VersionA_Option2_16class_soil-v10_root-b_v1.nc \
    "${case_root}/params_option2_union_v1.nc"
  sed -e 's/option2_bounded_smoke_2020/option2_regional_smoke_2018_2022/g' \
      -e 's/STARTYEAR               2020/STARTYEAR               2018/' \
      -e 's/ENDYEAR                 2020/ENDYEAR                 2022/' \
    work/human_impact/option2_bounded_smoke_2020/global_o1.txt > "${case_root}/global_o1.txt"
  sed -e 's/option2_bounded_smoke_2020/option2_regional_smoke_2018_2022/g' \
      -e 's/STARTYEAR               2020/STARTYEAR               2018/' \
      -e 's/ENDYEAR                 2020/ENDYEAR                 2022/' \
    work/human_impact/option2_bounded_smoke_2020/global_o2.txt > "${case_root}/global_o2.txt"
fi

"${ncks}" "${subset[@]}" \
  "work/human_impact/landuse_forcing_v5/coverage_VersionA_v5_${year}.nc" \
  "${case_root}/o1/annual_${year}.nc"
"${ncks}" "${subset[@]}" \
  "outputs/human_impact/version_a/option2/monthly_landuse/v1/coverage_VersionA_Option2_${year}.nc" \
  "${case_root}/o2/cv_${year}.nc"
"${ncks}" "${subset[@]}" \
  "outputs/human_impact/version_a/option2/monthly_veghist/v1/HumanImpact_VersionA_Option2_16class_monthly_veghist_${year}.nc" \
  "${case_root}/veghist_${year}.nc"

for variable in tas pr ps rlds rsds vp sfcwind; do
  "${ncks}" "${subset[@]}" \
    "/lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp126_humanimpacted/forcing/climate/${variable}/${variable}-${year}.nc" \
    "${case_root}/met/${variable}-${year}.nc"
done

export PYTHONPATH="${PWD}/src"
conda run -n vic_global python tools/repeat_annual_cv_monthly.py \
  --annual "${case_root}/o1/annual_${year}.nc" --year "${year}" \
  --output "${case_root}/o1/cv_${year}.nc"
