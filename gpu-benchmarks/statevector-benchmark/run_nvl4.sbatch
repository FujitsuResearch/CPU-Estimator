#!/usr/bin/env bash
# run_nvl4.sbatch COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

#SBATCH --job-name=sv-nvl4
#SBATCH --partition=YOUR_PARTITION
#SBATCH --nodes=8
#SBATCH --ntasks-per-node=4
#SBATCH --gpus=32
#SBATCH --cpus-per-task=32
#SBATCH --time=02:00:00
#SBATCH --exclusive

set -u
export BENCH_PLACEMENT=nvl4
source "${SLURM_SUBMIT_DIR:?}/run_common.sh"
