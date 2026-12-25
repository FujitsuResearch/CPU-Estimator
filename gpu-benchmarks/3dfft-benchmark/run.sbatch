#!/bin/bash
# run.sbatch COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

#SBATCH --job-name=cufftmp
#SBATCH --cpus-per-task=8
#SBATCH --time=00:10:00
#SBATCH --output=results/slurm_%j.out

set -euo pipefail
ROOT=${SLURM_SUBMIT_DIR:?Submit from the project directory}
CONFIG_FILE=${CONFIG_FILE:-"${ROOT}/config.sh"}
if [[ ! -f "${CONFIG_FILE}" ]]; then
    echo "ERROR: configuration not found: ${CONFIG_FILE}" >&2
    exit 1
fi
source "${CONFIG_FILE}"

DIM=${DIM:-3}
NX=${NX:-1536}
NY=${NY:-1536}
NZ=${NZ:-1536}
WARMUP=${WARMUP:-5}
ITERS=${ITERS:-20}
MODE=${MODE:-nvl4_ib}
WEAK_AXIS=${WEAK_AXIS:-none}
WEAK_PER_RANK=${WEAK_PER_RANK:-1536}
RANKS_PER_NODE=${RANKS_PER_NODE:-${SLURM_NTASKS_PER_NODE:?Set RANKS_PER_NODE}}
RANKS=${SLURM_NTASKS:?Request --ntasks}
NODES=${SLURM_JOB_NUM_NODES:?}
for value in "${NX}" "${NY}" "${NZ}" "${ITERS}" "${WEAK_PER_RANK}" "${RANKS}" "${RANKS_PER_NODE}" "${NODES}"; do
    if [[ ! ${value} =~ ^[1-9][0-9]*$ ]]; then
        echo "ERROR: dimensions, iterations, ranks and node counts must be positive integers: ${value}" >&2
        exit 1
    fi
done
if [[ ! ${WARMUP} =~ ^[0-9]+$ ]]; then
    echo "ERROR: WARMUP must be a non-negative integer" >&2
    exit 1
fi
if [[ ${DIM} != 2 && ${DIM} != 3 ]]; then
    echo "ERROR: DIM must be 2 or 3" >&2
    exit 1
fi
if (( RANKS != NODES * RANKS_PER_NODE )); then
    echo "ERROR: RANKS must equal NODES * RANKS_PER_NODE" >&2
    exit 1
fi
if [[ ${DIM} == 2 ]]; then
    if [[ ${WEAK_AXIS} != none ]]; then
        echo "ERROR: weak scaling is supported only for DIM=3" >&2
        exit 1
    fi
    NZ=1
else
    case "${WEAK_AXIS}" in
        none) ;;
        x) NX=$((WEAK_PER_RANK * RANKS)) ;;
        y) NY=$((WEAK_PER_RANK * RANKS)) ;;
        z) NZ=$((WEAK_PER_RANK * RANKS)) ;;
        *) echo "ERROR: WEAK_AXIS must be none, x, y or z" >&2; exit 1 ;;
    esac
fi
if (( NX % RANKS != 0 )); then
    echo "ERROR: NX must be divisible by the number of ranks" >&2
    exit 1
fi
case "${MODE}" in
    ib_only)
        export NVSHMEM_DISABLE_P2P=1 NVSHMEM_DISABLE_NVLS=1 NVSHMEM_DISABLE_MNNVL=1
        ;;
    nvl4_ib)
        export NVSHMEM_DISABLE_P2P=0 NVSHMEM_DISABLE_NVLS=0 NVSHMEM_DISABLE_MNNVL=0
        ;;
    *) echo "ERROR: MODE must be ib_only or nvl4_ib" >&2; exit 1 ;;
esac
export NVSHMEM_REMOTE_TRANSPORT=ibrc
export NVSHMEM_BOOTSTRAP=${NVSHMEM_BOOTSTRAP:-MPI}
export NVSHMEM_SYMMETRIC_SIZE=${NVSHMEM_SYMMETRIC_SIZE:-16G}
export NVSHMEM_DEBUG=${NVSHMEM_DEBUG:-WARN}
BIN="${ROOT}/build/cufftmp_bench"
if [[ ! -x ${BIN} ]]; then
    echo "ERROR: benchmark binary not found: ${BIN}; run bash build.sh first" >&2
    exit 1
fi
mkdir -p "${ROOT}/results"
LOG="${ROOT}/results/${SLURM_JOB_ID}_${MODE}_${DIM}d_${NX}x${NY}x${NZ}.log"
printf 'mode=%s nodes=%s ranks=%s ranks_per_node=%s dim=%s size=%sx%sx%s warmup=%s iters=%s weak_axis=%s\n' \
    "${MODE}" "${NODES}" "${RANKS}" "${RANKS_PER_NODE}" "${DIM}" "${NX}" "${NY}" "${NZ}" "${WARMUP}" "${ITERS}" "${WEAK_AXIS}"
printf 'NVSHMEM_DISABLE_P2P=%s NVSHMEM_DISABLE_NVLS=%s NVSHMEM_DISABLE_MNNVL=%s NVSHMEM_REMOTE_TRANSPORT=%s\n' \
    "${NVSHMEM_DISABLE_P2P}" "${NVSHMEM_DISABLE_NVLS}" "${NVSHMEM_DISABLE_MNNVL}" "${NVSHMEM_REMOTE_TRANSPORT}"
mpirun -np "${RANKS}" --map-by "ppr:${RANKS_PER_NODE}:node" --bind-to none \
    -x PATH -x LD_LIBRARY_PATH -x OPAL_PREFIX -x PMIX_MCA_gds \
    -x NVSHMEM_BOOTSTRAP -x NVSHMEM_SYMMETRIC_SIZE -x NVSHMEM_DISABLE_P2P \
    -x NVSHMEM_DISABLE_NVLS -x NVSHMEM_DISABLE_MNNVL -x NVSHMEM_REMOTE_TRANSPORT -x NVSHMEM_DEBUG \
    "${BIN}" --dim "${DIM}" --nx "${NX}" --ny "${NY}" --nz "${NZ}" \
    --warmup "${WARMUP}" --iters "${ITERS}" 2>&1 | tee "${LOG}"
if ! grep -q '^time_per_fft_sec,' "${LOG}"; then
    echo "ERROR: benchmark completed without a timing result: ${LOG}" >&2
    exit 1
fi
echo "Result log: ${LOG}"
