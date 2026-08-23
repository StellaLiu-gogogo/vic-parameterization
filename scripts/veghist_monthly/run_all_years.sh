#!/bin/bash
# Generate all monthly veg-history files 1979-2019 within the 16 GiB per-user cap.
# Build the climatology + first backfill year serially, then run the rest in two
# concurrent workers (~5 GiB each, ~10 GiB total).
set -u
PY=/home/WUR/liu297/miniconda3/envs/vic_global/bin/python
GEN=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/scripts/veghist_monthly/generate_monthly_veghist.py
LOG=/tmp/claude-17595343/-lustre-nobackup-WUR-ESG-liu297-vic-coupled/62bac1cb-c9b1-448d-ba42-22da401f6a00/scratchpad
export PYTHONFAULTHANDLER=1

# 1) climatology + 1979 (serial; builds the climatology file once)
$PY -u $GEN 1979 > $LOG/gen_1979.out 2>&1 || { echo "1979 failed"; exit 1; }

# remaining years
ALL=$(seq 1980 2019)
A=""; B=""; i=0
for y in $ALL; do
  if [ $((i%2)) -eq 0 ]; then A="$A $y"; else B="$B $y"; fi
  i=$((i+1))
done

$PY -u $GEN $A > $LOG/gen_workerA.out 2>&1 &
PA=$!
$PY -u $GEN $B > $LOG/gen_workerB.out 2>&1 &
PB=$!
echo "workerA PID $PA years:$A"
echo "workerB PID $PB years:$B"
wait $PA; RA=$?
wait $PB; RB=$?
echo "workerA exit $RA ; workerB exit $RB"
echo "BATCH_DONE"
