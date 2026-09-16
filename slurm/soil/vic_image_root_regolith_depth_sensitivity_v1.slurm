#!/usr/bin/env bash
#SBATCH --job-name=root_reg_smoke_v1
#SBATCH --partition=main
#SBATCH --time=01:00:00
#SBATCH --ntasks=16
#SBATCH --cpus-per-task=1
#SBATCH --mem=320G
#SBATCH --output=logs/soil/root_regolith_depth_v1/%x_%j.out
#SBATCH --error=logs/soil/root_regolith_depth_v1/%x_%j.err

set -euo pipefail
project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
coupled=/lustre/nobackup/WUR/ESG/liu297/vic_coupled
vic_exe=${coupled}/runtime/indus/validation/human_foc_river_leakage_diagnostic_v1/gfdl-esm4_historical_legacy-adjusted_member-tbd/validation_197901_197903/execution_001/bin/vic_image.exe
vic_exe_sha256=5dc4524a8d01739133b788adfa4ccb30067e0422435929f57a7e7909642ebded
template=${coupled}/Data/VIC/templates/global/vic_global_5min_natural_template.txt
parameters=${project}/candidates/soil/nauta_mpr_root_regolith_depth_sensitivity_5m_v1/vic_global_5min_nauta_mpr_root_regolith_depth_sensitivity_v1.nc
audit=${project}/manifests/soil/root_regolith_depth_sensitivity_5m_v1/global_audit_v1.json
run_root=${project}/diagnostics/soil/root_regolith_depth_sensitivity_5m_v1/vic_smoke/jobs/${SLURM_JOB_ID}
config=${run_root}/vic_image_root_regolith_depth_sensitivity_v1.txt
results=${run_root}/results

cd "${project}"
mkdir -p logs/soil/root_regolith_depth_v1 "${run_root}" "${results}"
test "$(sha256sum "${vic_exe}" | cut -d ' ' -f 1)" = "${vic_exe_sha256}"
sha256sum -c "${parameters}.sha256"
sha256sum -c "${audit}.sha256"
grep -q '"ok": true' "${audit}"
/home/WUR/liu297/miniconda3/envs/vic_global/bin/python tools/build_nauta_mpr_vic_smoke_config.py \
  "${template}" "${parameters}" "${results}" "${config}"
sha256sum "${config}" "${parameters}" "${vic_exe}" > "${config}.inputs.sha256"

module purge
module load legacy
module load slurm shared
module load mpich/gcc/64/3.1.3
module load netcdf/gcc/64/4.6.1
export OMP_NUM_THREADS=1
mpirun -np "${SLURM_NTASKS}" "${vic_exe}" -g "${config}"
find "${results}" -maxdepth 1 -type f -size +0c -print0 | sort -z | xargs -0 -r sha256sum > "${run_root}/result_files.sha256"
test -s "${run_root}/result_files.sha256"
touch "${run_root}/SMOKE_SUCCESS"
