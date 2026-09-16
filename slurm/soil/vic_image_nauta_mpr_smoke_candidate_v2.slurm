#!/usr/bin/env bash
#SBATCH --job-name=nauta_mpr_smoke_v2
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --ntasks=16
#SBATCH --cpus-per-task=1
#SBATCH --mem=320G
#SBATCH --output=logs/soil/nauta_mpr_smoke_v2/%x_%j.out
#SBATCH --error=logs/soil/nauta_mpr_smoke_v2/%x_%j.err

set -euo pipefail

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
coupled=/lustre/nobackup/WUR/ESG/liu297/vic_coupled
vic_exe=${coupled}/runtime/indus/validation/human_foc_river_leakage_diagnostic_v1/gfdl-esm4_historical_legacy-adjusted_member-tbd/validation_197901_197903/execution_001/bin/vic_image.exe
vic_exe_sha256=5dc4524a8d01739133b788adfa4ccb30067e0422435929f57a7e7909642ebded
template=${coupled}/Data/VIC/templates/global/vic_global_5min_natural_template.txt
parameters=${project}/candidates/soil/nauta_mpr_reproduced_5m_image_driver_candidate_v2/vic_global_5min_nauta_mpr_reproduced_image_driver_candidate_v2.nc
audit=${project}/manifests/soil/nauta_mpr_reproduced_v1/global_audit_v3.json
run_root=${project}/diagnostics/soil/nauta_mpr_reproduced_v1/vic_smoke/jobs/${SLURM_JOB_ID}
config=${run_root}/vic_image_nauta_mpr_smoke_candidate_v2.txt
result_directory=${run_root}/results
result_checksums=${run_root}/result_files.sha256

cd "${project}"
mkdir -p logs/soil/nauta_mpr_smoke_v2 "${run_root}" "${result_directory}"
test -x "${vic_exe}"
test "$(sha256sum "${vic_exe}" | cut -d ' ' -f 1)" = "${vic_exe_sha256}"
test -s "${template}"
test -s "${parameters}"
test -s "${parameters}.sha256"
sha256sum -c "${parameters}.sha256"
test -s "${audit}"
test -s "${audit}.sha256"
sha256sum -c "${audit}.sha256"
grep -q '"ok": true' "${audit}"
test ! -e "${config}"
test ! -e "${result_checksums}"

/home/WUR/liu297/miniconda3/envs/vic_global/bin/python \
  tools/build_nauta_mpr_vic_smoke_config.py \
  "${template}" "${parameters}" "${result_directory}" "${config}"
sha256sum "${config}" "${parameters}" "${vic_exe}" > "${config}.inputs.sha256"
grep -q '^INIT_STATE[[:space:]]\+FALSE$' "${config}"
grep -q '^BASEFLOW[[:space:]]\+NIJSSEN2001$' "${config}"
grep -q '^GWM[[:space:]]\+FALSE$' "${config}"
grep -q '^ROUTING[[:space:]]\+FALSE$' "${config}"
grep -q '^ROUTING_FORCE[[:space:]]\+FALSE$' "${config}"
grep -q '^AGGFREQ[[:space:]]\+NDAYS[[:space:]]\+1$' "${config}"
grep -Fq "PARAMETERS              ${parameters}" "${config}"
if grep -Eq '^(SAVE_STATE|STATENAME|STATEYEAR|STATEMONTH|STATEDAY|STATESEC|STATE_FORMAT)[[:space:]]' "${config}"; then
  echo "State-output keyword unexpectedly remains active in ${config}" >&2
  exit 1
fi

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
export OMP_NUM_THREADS=1
if ldd "${vic_exe}" | grep -q 'not found'; then
  ldd "${vic_exe}" >&2
  exit 1
fi
mpirun --version

mpirun -np "${SLURM_NTASKS}" "${vic_exe}" -g "${config}"
find "${result_directory}" -maxdepth 1 -type f -size +0c -print0 \
  | sort -z | xargs -0 -r sha256sum > "${result_checksums}"
test -s "${result_checksums}"
touch "${run_root}/SMOKE_SUCCESS"
