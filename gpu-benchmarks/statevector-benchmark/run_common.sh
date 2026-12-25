#!/usr/bin/env bash
# run_common.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

WORKDIR="${SLURM_SUBMIT_DIR:?}"
cd "$WORKDIR" || exit 1
set +u
source "$WORKDIR/env.sh" || exit 1
set -u

export OMPI_MCA_pml=ucx
NNODES="${SLURM_NNODES:?}"
BENCH="${BENCH:-layered}"
LAYERS="${LAYERS:-8}"
STRONG_Q="${STRONG_Q:-32}"
STRONG_PSET="${STRONG_PSET:-1 2 4 8 16 32}"
IB_UCX_NET_DEVICES="${IB_UCX_NET_DEVICES:-mlx5_1:1}"
SINGLE_NODE_UCX_NET_DEVICES="${SINGLE_NODE_UCX_NET_DEVICES:-mlx5_1:1}"
MULTI_NODE_UCX_NET_DEVICES="${MULTI_NODE_UCX_NET_DEVICES:-mlx5_0:1,mlx5_1:1,mlx5_2:1,mlx5_3:1}"
MULTI_NODE_UCX_MAX_RNDV_RAILS="${MULTI_NODE_UCX_MAX_RNDV_RAILS:-4}"

mapfile -t ALLOC_NODES < <(scontrol show hostnames "${SLURM_JOB_NODELIST:?}")
if [ "${#ALLOC_NODES[@]}" -ne "$NNODES" ]; then
  echo "ERROR: expected $NNODES allocated nodes, found ${#ALLOC_NODES[@]}" >&2
  exit 1
fi

MPI_XENV=(-x PATH -x LD_LIBRARY_PATH -x OPAL_PREFIX -x CUDAQ_MPI_COMM_LIB
  -x OMPI_MCA_opal_cuda_support -x OMPI_MCA_btl -x OMPI_MCA_coll_hcoll_enable
  -x OMPI_MCA_pml -x UCX_NET_DEVICES -x BENCH_PLACEMENT)
echo "placement=$BENCH_PLACEMENT nodes=$SLURM_JOB_NODELIST nqubits=$STRONG_Q bench=$BENCH layers=$LAYERS"
echo "ranks=[$STRONG_PSET]"
mpirun --version | head -1

failures=0
for p in $STRONG_PSET; do
  case "$p" in
    1|2|4|8|16|32) ;;
    *) echo "ERROR: unsupported rank count: $p" >&2; exit 1 ;;
  esac

  if [ "$BENCH_PLACEMENT" = ibonly ]; then
    required_nodes="$p"
    tpn=1
    export UCX_NET_DEVICES="$IB_UCX_NET_DEVICES"
    export UCX_TLS=rc,cuda_copy,self
    unset UCX_PROTO_ENABLE CUDAQ_GPU_FABRIC
    run_xenv=("${MPI_XENV[@]}" -x UCX_TLS)
  else
    required_nodes=$(( (p + 3) / 4 ))
    tpn=4
    unset CUDAQ_GPU_FABRIC
    if [ "$required_nodes" -eq 1 ]; then
      export UCX_PROTO_ENABLE=y UCX_NET_DEVICES="$SINGLE_NODE_UCX_NET_DEVICES"
      run_xenv=("${MPI_XENV[@]}" -x UCX_PROTO_ENABLE)
    else
      export UCX_PROTO_ENABLE=n UCX_NET_DEVICES="$MULTI_NODE_UCX_NET_DEVICES"
      export CUDAQ_GPU_FABRIC=NVL UCX_MAX_RNDV_RAILS="$MULTI_NODE_UCX_MAX_RNDV_RAILS"
      run_xenv=("${MPI_XENV[@]}" -x UCX_PROTO_ENABLE -x CUDAQ_GPU_FABRIC -x UCX_MAX_RNDV_RAILS)
    fi
  fi
  if [ "$required_nodes" -gt "$NNODES" ]; then
    echo "ERROR: $p ranks require $required_nodes nodes; allocated $NNODES" >&2
    exit 1
  fi

  host_entries=()
  for node in "${ALLOC_NODES[@]:0:required_nodes}"; do
    host_entries+=("$node:$tpn")
  done
  hosts=$(IFS=,; printf '%s' "${host_entries[*]}")
  echo "CASE placement=$BENCH_PLACEMENT ranks=$p nodes=$required_nodes hosts=$hosts UCX_NET_DEVICES=$UCX_NET_DEVICES UCX_PROTO_ENABLE=${UCX_PROTO_ENABLE:-default} UCX_TLS=${UCX_TLS:-default} CUDAQ_GPU_FABRIC=${CUDAQ_GPU_FABRIC:-default}"
  if ! mpirun -np "$p" --host "$hosts" --map-by "ppr:${tpn}:node" --bind-to none \
      "${run_xenv[@]}" bash "$WORKDIR/gpu_bind.sh" python3 "$WORKDIR/benchmark.py" \
      --nqubits "$STRONG_Q" --bench "$BENCH" --layers "$LAYERS" --fp64; then
    echo "RESULT_FAIL,$BENCH_PLACEMENT,P=$p,nq=$STRONG_Q" >&2
    failures=$((failures + 1))
  fi
done
[ "$failures" -eq 0 ] || exit 1
