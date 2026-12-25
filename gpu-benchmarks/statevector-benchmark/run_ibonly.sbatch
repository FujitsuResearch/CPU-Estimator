#!/usr/bin/env bash
# run_ibonly.sbatch COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

#SBATCH --job-name=sv-ibonly
#SBATCH --partition=YOUR_PARTITION
#SBATCH --nodes=32
#SBATCH --ntasks-per-node=1
#SBATCH --gpus=128
#SBATCH --cpus-per-task=32
#SBATCH --time=02:00:00
#SBATCH --exclusive

set -u
export BENCH_PLACEMENT=ibonly
source "${SLURM_SUBMIT_DIR:?}/run_common.sh"
