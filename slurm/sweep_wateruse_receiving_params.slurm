#!/bin/bash
#SBATCH --job-name=wu-sweep
#SBATCH --time=02:00:00
#SBATCH --mem=48G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_sweep_%j.out
#SBATCH --error=logs/wateruse_sweep_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u tools/sweep_wateruse_receiving_params.py
