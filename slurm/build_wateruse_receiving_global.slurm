#!/bin/bash
#SBATCH --job-name=wu-receiving-global
#SBATCH --time=06:00:00
#SBATCH --mem=32G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_receiving_global_%j.out
#SBATCH --error=logs/wateruse_receiving_global_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u \
  tools/build_wateruse_receiving_network.py \
  configs/water_use/receiving_network_v1.yaml
