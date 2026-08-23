#!/bin/bash
# Post-generation QA + manifest.  Run after all 41 files exist.
set -uo pipefail
PY=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
DIR=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/scripts/veghist_monthly
OUT=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/outputs/natural/veghist_monthly_barren_fallback_v1
LOG=/tmp/claude-17595343/-lustre-nobackup-WUR-ESG-liu297-vic-coupled/62bac1cb-c9b1-448d-ba42-22da401f6a00/scratchpad

echo "### count"; ls $OUT/natural_veghist_monthly_barren_fallback_v1_*.nc | wc -l
echo "### total size"; du -sh $OUT

echo "### full contract + active-tile verification (41 years)"
$PY -u $DIR/verify_monthly_veghist.py --years 1979-2019 --json $OUT/verify_all.json | tee $LOG/verify_all.out

echo "### daily-candidate data equivalence (sample years 1979,1990,2003,2011,2019)"
for y in 1979 1990 2003 2011 2019; do
  $PY -u $DIR/compare_to_daily_candidate.py $y
done | tee $LOG/compare_daily.out

echo "### md5 manifest"
bash $DIR/stage_to_snellius.sh manifest

echo "FINALIZE_DONE"
