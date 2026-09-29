#!/bin/bash
# Submit a multi-year coupled FOC production as an afterok chain of segments.
#
# Each segment is one sbatch of mf_coupled_nat_foc_snellius.slurm; the first
# starts cold from the spin-up state, every later one restarts from the
# persisted coupled state (CPL_RESTART=1). Measured 1 h 38 per month at 192
# ranks (three rounds, 2026-09-13..15), so a 36-month segment takes ~59 h
# inside the 72 h wall clock. Nothing is deleted or overwritten: a segment
# whose months already exist is skipped by the driver, so re-running the
# chain after a failure continues where it stopped.
#
# Usage:
#   ./submit_foc_chain.sh <start YYYY> <end YYYY> <years per segment> <sim dir> [extra sbatch args]
#   ./submit_foc_chain.sh 1979 2019 3 /projects/0/prjs2087/vic/coupled/Simulation_foc_41yr
# Environment passed through to the launcher: CPL_CAPILLARY, VIC_CODE, CPL_PRUNE.
# CPL_FIRST_RESTART=1 makes the first segment a restart too (continuing an
# existing tree from its last state, e.g. 1989 after a 1979-1988 run).
set -euo pipefail
START_Y=$1; END_Y=$2; SEG=$3; SIM=$4; shift 4
LAUNCHER=${LAUNCHER:-/projects/0/prjs2087/vic/coupled/mf_coupled_nat_foc_snellius.slurm}
RANKS=${CPL_RANKS:-192}
WALL=${CPL_WALL:-72:00:00}
cd "$(dirname "$LAUNCHER")"
dep=""; restart=${CPL_FIRST_RESTART:-0}; y=$START_Y; n=0
echo "chain: $START_Y..$END_Y, $SEG-year segments, ranks=$RANKS, wall=$WALL, sim=$SIM"
while [ "$y" -le "$END_Y" ]; do
    y2=$(( y + SEG - 1 )); [ "$y2" -gt "$END_Y" ] && y2=$END_Y
    exp="ALL,CPL_START=${y}-01-01,CPL_END=${y2}-12-01,CPL_RANKS=${RANKS},CPL_RESTART=${restart},CPL_SIM=${SIM}"
    if [ -n "$dep" ]; then
        jid=$(sbatch --parsable --dependency=afterok:$dep --ntasks="$RANKS" --time="$WALL" --export="$exp" "$@" "$LAUNCHER")
    else
        jid=$(sbatch --parsable --ntasks="$RANKS" --time="$WALL" --export="$exp" "$@" "$LAUNCHER")
    fi
    n=$(( n + 1 ))
    echo "segment $n: ${y}-01..${y2}-12 restart=$restart job=$jid${dep:+ afterok:$dep}"
    dep=$jid; restart=1; y=$(( y2 + 1 ))
done
echo "submitted $n segments; last job $dep"
