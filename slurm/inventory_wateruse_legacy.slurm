#!/bin/bash
#SBATCH --job-name=wu-inventory
#SBATCH --time=12:00:00
#SBATCH --mem=16G
#SBATCH --cpus-per-task=1
#SBATCH --chdir=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
#SBATCH --output=logs/wateruse_inventory_%j.out
#SBATCH --error=logs/wateruse_inventory_%j.err
set -euo pipefail
export PYTHONPATH=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter/src
conda run --no-capture-output -n vic_global python -u tools/inventory_wateruse_legacy.py \
  --roots /lustre/backup/WUR/ESG/marin052/waterUseForcing \
          /lustre/backup/WUR/ESG/marin052/waterUseParameters \
          /lustre/backup/WUR/ESG/marin052/pumpingCapacity \
          /lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp370_humanimpacted/forcing/wateruse \
          /lustre/backup/WUR/ESG/marin052/vic_global/historic_ssp126_humanimpacted/forcing/wateruse \
          /lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/03Routing/ForWaterUse \
          /lustre/nobackup/WUR/ESG/liu297/vic_global/00pre_analysis/downscaling5min/08HumanImpact/03WaterUse \
  --out manifests/water_use/legacy_inventory.jsonl \
  --checksum-max-mb 64
