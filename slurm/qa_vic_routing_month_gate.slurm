#!/usr/bin/env bash
#SBATCH --job-name=qa_route_month
#SBATCH --time=01:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=48G
#SBATCH --output=logs/qa_vic_routing_month_gate_%j.out
#SBATCH --error=logs/qa_vic_routing_month_gate_%j.err

set -euo pipefail
: "${ROUTING_MONTH_RESULT:?monthly VIC result is required}"
: "${ROUTING_MONTH_PARAMETER:?routing parameter file is required}"
: "${ROUTING_MONTH_REPORT:?new QA report path is required}"

project=/lustre/nobackup/WUR/ESG/liu297/vic_global/vic_parameter
cd "${project}"
test -s "${ROUTING_MONTH_RESULT}"
test -s "${ROUTING_MONTH_PARAMETER}"
test ! -e "${ROUTING_MONTH_REPORT}"
export PYTHONPATH="${project}/src:${project}"
conda run -n vic_global python tools/qa_vic_routing_month_gate.py \
  --result "${ROUTING_MONTH_RESULT}" \
  --routing "${ROUTING_MONTH_PARAMETER}" \
  --output-json "${ROUTING_MONTH_REPORT}" \
  --expected-days 31 \
  --routing-error-max-abs-mm 1e-4 \
  --water-error-volume-fraction 1e-4
