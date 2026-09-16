#!/bin/bash
#SBATCH --job-name=cpl_foc
#SBATCH --account=lwsei16647
#SBATCH --partition=fat_genoa
#SBATCH --nodes=1
#SBATCH --ntasks=64
#SBATCH --cpus-per-task=1
#SBATCH --time=24:00:00
#SBATCH --output=/projects/0/prjs2087/vic/coupled/Simulation/log/global/cpl_foc_%j.out
#SBATCH --error=/projects/0/prjs2087/vic/coupled/Simulation/log/global/cpl_foc_%j.err
#
# VIC-WUR <-> MODFLOW 6 coupled run, global, mode nat, coupling foc.
# Owner route 2026-09-13: capillary parameters -> FOC test -> production.
#
# FOC differs from the POC launcher (mf_coupled_nat_poc_snellius.slurm) in
# exactly two places: `--coupling foc`, and VIC_MF_CAPILLARY_FILE, the file
# get_cpr_param reads for the MODFLOW EVT package (cpsurface/cprate/
# cpdistinct) and update_statefile reads for the saturation cap (max_moist)
# when it writes the month's capillary rise into STATE_SOIL_MOISTURE.
#
# The driver is the one deployed with VIC at 39e21ff5
# (code/VIC-39e21ff5/vic/plugins/modflow/vic_global_online_full.py) -- the
# coupling layer is Python and ships inside the VIC repository, so ADR-0003 is
# already satisfied by the production checkout. Nothing is rsynced but data.
#
# Everything that differs from the plugin's built-in defaults is injected
# through the environment, so no file in the VIC checkout is edited:
#   VIC_MF_LANDMASK_FILE / VIC_MF_IBOUND_FILE   the no-Greenland domain, so
#       MODFLOW solves the cells VIC drives (owner decision 2026-09-07)
#   VIC_MF_QBANK_FILE                           the 41-year DAILY bankfull, the
#       same product the steady state used to build its channels
#   VIC_MF_INITIALHEAD_FILE                     the gv2p41 steady-state head
#   VIC_MF_INITIAL_STATE_FILE                   the accepted spin-up end state
#
# The allocation is ntasks, not cpus-per-task: the driver launches VIC with
# `mpirun -np <ranks>` from Python, and PRRTE counts slots from the task count.
# With --ntasks=1 --cpus-per-task=64 it sees one slot and refuses to start 64
# ranks ("There are not enough slots available in the system").
# Keep CPL_RANKS equal to the task count.
#
# Site facts from vic_infra/sites/snellius.yaml: account lwsei16647; budget
# products cbuild, fat_genoa, fat_rome, staging; 1.5 SBU per allocated
# core-hour with a 24-core floor. 64 cores => 96 SBU/h.
#
# Usage (the task count in the header is the default; override it for a bigger
# run, and keep CPL_RANKS equal to it):
#   sbatch --ntasks=192 --time=04:00:00 \
#          --export=ALL,CPL_START=1979-01-01,CPL_END=1979-01-01,CPL_RANKS=192,CPL_SIM=$PWD/Simulation_focsmoke \
#          mf_coupled_nat_foc_snellius.slurm      # one-month smoke, own tree
#   sbatch --ntasks=192 --time=5-00:00:00 \
#          --export=ALL,CPL_START=1979-01-01,CPL_END=1988-12-01,CPL_RANKS=192 ...
#   sbatch --export=ALL,CPL_START=1979-01-01,CPL_END=1988-12-01 ...   # ten years
#   add CPL_RESTART=1 to continue from persisted state instead of starting cold.

set -uo pipefail

CPL_ROOT=${CPL_ROOT:-/projects/0/prjs2087/vic/coupled}
# Separate Simulation tree, so a restart test can run the same months again
# without the driver skipping them ("VIC output file already exists") or the
# two runs overwriting each other's states. Data/ is shared either way.
CPL_SIM=${CPL_SIM:-${CPL_ROOT}/Simulation}
# 39e21ff5 = e083c9f3 + the FOC capillary-rise fixes: every present tile in
# every snow band gets the full capillary rise, the cap only touches cells
# that received it, get_cpr_param scales the EVT rate to the uniform DIS
# square (so the capillary file carries the physical rate), float budget.
# Python only; the binary is the e083c9f3 build, see VIC-39e21ff5.fingerprint.txt.
VIC_CODE=${VIC_CODE:-/projects/0/prjs2087/vic/code/VIC-39e21ff5}
PLUGIN=${VIC_CODE}/vic/plugins/modflow
STATIC=${CPL_ROOT}/Data/MODFLOW/static/global
PY=/gpfs/home2/sliu/miniforge3/envs/vic_global/bin/python

CPL_START=${CPL_START:-1979-01-01}
CPL_END=${CPL_END:-1979-01-01}
CPL_RANKS=${CPL_RANKS:-64}
CPL_RESTART=${CPL_RESTART:-0}

export VIC_COUPLED_PROJECT_ROOT=${CPL_ROOT}
export VIC_REPO_ROOT=${VIC_CODE}
export VIC_MODFLOW_PLUGIN_DIR=${PLUGIN}
export VIC_MF_DATA_ROOT=${CPL_ROOT}/Data
export VIC_MF_SIMULATION_ROOT=${CPL_SIM}
export VIC_MF_CONFIG_DIR=${CPL_SIM}/configuration/global
export VIC_MF_LOG_DIR=${CPL_SIM}/log/global
export VIC_MF_RESULT_DIR=${CPL_SIM}/result/global
export VIC_MF_STATE_DIR=${CPL_SIM}/state/global
export VIC_MF_TMP_DIR=${CPL_SIM}/tmp/global
export VIC_MF_MODFLOW_STATIC_DIR=${STATIC}
export VIC_MF_VIC_DOMAIN_FILE=/projects/0/prjs2087/vic/data/domain/vic_global_5min_domain_nogl.nc
# Pathconfig.load_data() opens a VIC parameter file eagerly, independently of
# the PARAMETERS line in the template. Only Cv is read from it, and only by the
# FOC state update, but it must exist and must be the same bundle VIC runs on.
export VIC_MF_VIC_PARAMETER_FILE=/projects/0/prjs2087/vic/bundles/natural_v1/vic_global_5min_natural_static_soil-v10_root-b-zeng2001_v3.nc
export VIC_MF_VIC_ROUTING_FILE=/projects/0/prjs2087/vic/data/routing/vic_global_5min_routing_v1.0.0_20260804.nc
export VIC_MF_TEMPLATE_FILE=${CPL_ROOT}/Data/VIC/templates/global/vic_global_5min_nat_poc_snellius_template.txt
export VIC_EXE=${VIC_CODE}/vic/drivers/image/vic_image.exe
export MF6_EXE=/projects/0/prjs2087/vic/code/mf6-6.4.1-anunna/mf6

# --- the four swapped inputs (see the header) ---
# GDAL in the Snellius environment has no HDF5 plugin and returns None for the
# NetCDF clone map, from which the plugin reads only the pixel sizes. The
# GeoTIFF carries the identical geotransform (build_coupled_clonemap.py).
export VIC_MF_CLONEMAP_FILE=${STATIC}/Clone_05min_oc.tif
export VIC_MF_LANDMASK_FILE=${STATIC}/landmask_oc_nogl.nc
export VIC_MF_IBOUND_FILE=${STATIC}/ibound_oc_nogl.nc
# get_drn_param reduces Z0_floodplain per subcatchment id from the ldd. 1,422
# of the 21,807 ids live only in Greenland, so under the no-Greenland mask they
# reduce an empty array and the run dies an hour in. The masked ldd drops them.
export VIC_MF_LDD_FILE=${STATIC}/ldd_oc_nogl.nc
export VIC_MF_QBANK_FILE=${STATIC}/qbank_daily_1979_2019_natpcv_gwm_v1.nc
# The v2 floodplain surfaces, clamped to the VIC DEM exactly as the steady
# state clamps them. The legacy PCR-GLOBWB pair the plugin defaults to differs
# by a median of 8-9 m and up to 2,965 m over the domain, and it sets the
# drain-style RIV head, the DRN elevation and the river bed - so on the legacy
# pair the channel receiving the initial head is not the channel that produced
# it. Clamp counts match gv2p41's report: 152 cells for z0, 0 for min_dem.
export VIC_MF_Z0_FLOODPLAIN_FILE=${STATIC}/Z0_floodplain_oc_v2clamped.nc
export VIC_MF_MIN_DEM_FILE=${STATIC}/min_dem_oc_v2clamped.nc
export VIC_MF_INITIALHEAD_FILE=${STATIC}/initial_head_gv2p41_5min_nogl.nc
export VIC_MF_INITIAL_STATE_FILE=/projects/0/prjs2087/vic/archive/spinup_dualtrack_10yr_v2/cycle3g_state.19890101_00000.nc
# FOC only. The plugin default capillary_rise_oc.nc carries max_moist from the
# 2025 parameter file (layer 2 a median 1,800 mm above the soil-v10 bundle) and
# the owner's capillary_rise_benchmark.nc zeroes max_moist on 230,608 domain
# cells, which update_statefile reads as "saturated" and empties upward every
# month. v2 keeps the owner's cprate/cpdistinct and rebuilds cpsurface and
# max_moist from the bundle VIC runs on (build_coupled_capillary.py; the QA
# json beside the file must say all_checks_passed). v2 carries the PHYSICAL
# rate: since 39e21ff5 (VIC_CODE above) get_cpr_param scales it to the uniform
# 9,250 m DIS square itself. v3 (rate pre-scaled in the file) was the
# workaround for 64ea9129 and earlier; using it with the fixed plugin would
# scale twice. Override with CPL_CAPILLARY=<file name in STATIC>.
CPL_CAPILLARY=${CPL_CAPILLARY:-capillary_rise_oc_v2.nc}
export VIC_MF_CAPILLARY_FILE=${STATIC}/${CPL_CAPILLARY}

mkdir -p ${CPL_SIM}/{configuration,log,result,state,tmp}/global \
         ${CPL_SIM}/state/global/vic \
         ${CPL_SIM}/tmp/global/vic_forcing

echo "host=$(hostname) job=${SLURM_JOB_ID} start=$(date -Is)"
echo "period ${CPL_START} .. ${CPL_END}   ranks=${CPL_RANKS}   restart=${CPL_RESTART}"
echo "slurm ntasks=${SLURM_NTASKS}   sim tree=${CPL_SIM}"
[ "${CPL_RANKS}" -le "${SLURM_NTASKS}" ] || { echo "PREFLIGHT: CPL_RANKS ${CPL_RANKS} > SLURM_NTASKS ${SLURM_NTASKS}; mpirun has no slots" >&2; exit 1; }
echo "vic code: $(git -C ${VIC_CODE} rev-parse HEAD)  dirty=$(git -C ${VIC_CODE} status --porcelain | wc -l)"

# ---------------------------- preflight ----------------------------------
fail=0
for f in "${VIC_MF_TEMPLATE_FILE}" "${VIC_EXE}" "${MF6_EXE}" \
         "${VIC_MF_VIC_PARAMETER_FILE}" "${VIC_MF_VIC_ROUTING_FILE}" \
         "${VIC_MF_CLONEMAP_FILE}" \
         "${VIC_MF_LANDMASK_FILE}" "${VIC_MF_IBOUND_FILE}" "${VIC_MF_QBANK_FILE}" \
         "${VIC_MF_LDD_FILE}" "${VIC_MF_Z0_FLOODPLAIN_FILE}" "${VIC_MF_MIN_DEM_FILE}" \
         "${VIC_MF_INITIALHEAD_FILE}" "${VIC_MF_INITIAL_STATE_FILE}" \
         "${VIC_MF_VIC_DOMAIN_FILE}" "${VIC_MF_CAPILLARY_FILE}" "${VIC_MF_CAPILLARY_FILE}.qa.json"; do
    [ -e "$f" ] || { echo "PREFLIGHT: missing $f" >&2; fail=1; }
done

# prepare_vic rewrites whole lines by substring match, comments included, so a
# field that appears twice - or is merely named in a comment - corrupts the
# generated config. Refuse to start if that is true of the template.
for field in STARTYEAR STARTMONTH STARTDAY ENDYEAR ENDMONTH ENDDAY \
             STATENAME STATEYEAR STATEMONTH STATEDAY INIT_STATE RESULT_DIR OUTFILE; do
    n=$(grep -c -- "${field}" "${VIC_MF_TEMPLATE_FILE}")
    [ "$n" = "1" ] || { echo "PREFLIGHT: template has ${field} on ${n} lines, need exactly 1" >&2; fail=1; }
done
n=$(grep -c -- 'PLUGIN_FORCE_TYPE     DISCHARGE' "${VIC_MF_TEMPLATE_FILE}")
[ "$n" = "1" ] || { echo "PREFLIGHT: discharge plugin-forcing line appears ${n} times, need 1" >&2; fail=1; }
grep -qE '^STATE_COMPRESS +[1-9]' "${VIC_MF_TEMPLATE_FILE}" || \
    { echo "PREFLIGHT: template has no STATE_COMPRESS; states would be ~98 GB each" >&2; fail=1; }
grep -q '"all_checks_passed": true' "${VIC_MF_CAPILLARY_FILE}.qa.json" 2>/dev/null || \
    { echo "PREFLIGHT: capillary file QA did not pass (${VIC_MF_CAPILLARY_FILE}.qa.json)" >&2; fail=1; }
echo "capillary file: ${VIC_MF_CAPILLARY_FILE} md5=$(md5sum "${VIC_MF_CAPILLARY_FILE}" | cut -c1-32)"
[ $fail -eq 0 ] || { echo "PREFLIGHT FAILED"; exit 1; }
echo "preflight ok"

# ------------------------- environment ------------------------------------
# conda first, modules second: module load prepends to PATH, so the MPI that
# built vic_image.exe wins over any mpirun inside the conda environment.
source /gpfs/home2/sliu/miniforge3/etc/profile.d/conda.sh
conda activate vic_global
module load 2024
module load foss/2024a netCDF/4.9.2-gompi-2024a netCDF-Fortran/4.6.1-gompi-2024a
echo "mpirun: $(which mpirun)"
case "$(which mpirun)" in
    *miniforge*|*conda*) echo "PREFLIGHT: mpirun resolves into the conda env, not the module" >&2; exit 1;;
esac
mpirun --version 2>&1 | head -1

RESTART_FLAG=""
[ "${CPL_RESTART}" = "1" ] && RESTART_FLAG="--restart"

# Optional rolling cleanup (owner decision 2026-09-16). Every 30 minutes a
# background loop deletes:
#   * MODFLOW workspace cbb (753 MB) and hds (116 MB) files except the newest 3
#     of each -- the driver reads only the previous month's head;
#   * VIC state files (2.4 GB each) except the newest 3 (a restart needs the
#     start month's state) and one checkpoint per ten simulated years, the
#     state dated 1 January of every (CPL_PRUNE_EPOCH + 10k)-th year, which is
#     the state at the END of each decade (1989-01-01 for a 1979 start).
# Monthly VIC output, heads (gwl) and the capillary export are never touched.
# ~1 GB/month is kept instead of ~3.3 GB. Default off.
CPL_PRUNE=${CPL_PRUNE:-0}
CPL_PRUNE_EPOCH=${CPL_PRUNE_EPOCH:-1979}
if [ "${CPL_PRUNE}" = "1" ]; then
    (
        ws="${CPL_SIM}/tmp/global/modflow_workspace/mf_nat_foc"
        st="${CPL_SIM}/state/global/vic"
        while true; do
            sleep 1800
            for ext in cbb hds; do
                ls -t "${ws}"/mf_nat_foc_*.${ext} 2>/dev/null | tail -n +4 | xargs -r rm -f
            done
            for f in $(ls -t "${st}"/nat_foc_state_file_.*_00000.nc 2>/dev/null | tail -n +4); do
                d=$(basename "$f" | sed -E 's/.*_\.([0-9]{8})_00000\.nc/\1/')
                y=${d:0:4}; md=${d:4:4}
                if [ "$md" = "0101" ] && [ $(( (10#$y - CPL_PRUNE_EPOCH) % 10 )) -eq 0 ] && [ "$y" -gt "$CPL_PRUNE_EPOCH" ]; then
                    continue      # decade checkpoint, keep
                fi
                rm -f "$f"
            done
        done
    ) &
    PRUNE_PID=$!
    echo "prune loop pid=${PRUNE_PID}: keeps newest 3 cbb/hds/states + decade states (epoch ${CPL_PRUNE_EPOCH})"
fi

cd "${CPL_ROOT}"
${PY} -u "${PLUGIN}/vic_global_online_full.py" \
    --start-date "${CPL_START}" \
    --end-date "${CPL_END}" \
    --case global \
    --mode nat \
    --coupling foc \
    --vic-out-suffix 5min_nogl \
    --vic-processes "${CPL_RANKS}" \
    ${RESTART_FLAG}
rc=$?
[ -n "${PRUNE_PID:-}" ] && kill "${PRUNE_PID}" 2>/dev/null
echo "cpl_foc exit=$rc $(date -Is)"
exit $rc
