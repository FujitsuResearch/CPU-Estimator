#!/bin/bash
# submit_sweep.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "${ROOT}"
mkdir -p results
previous=""
for gpus in 1 2 4 8 16 32; do
    if (( gpus < 4 )); then
        nodes=1
        ranks_per_node=${gpus}
    else
        nodes=$((gpus / 4))
        ranks_per_node=4
    fi
    for mode in ib_only nvl4_ib; do
        dependency=()
        if [[ -n ${previous} ]]; then
            dependency=("--dependency=afterany:${previous}")
        fi
        job=$(sbatch --parsable "$@" "${dependency[@]}" \
            --nodes="${nodes}" --ntasks="${gpus}" --ntasks-per-node="${ranks_per_node}" \
            --gpus="${gpus}" --export="ALL,MODE=${mode}" run.sbatch)
        previous=${job%%;*}
        printf 'job=%s mode=%s gpus=%s nodes=%s\n' "${job}" "${mode}" "${gpus}" "${nodes}"
    done
done
