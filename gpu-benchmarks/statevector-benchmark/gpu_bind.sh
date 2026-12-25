#!/usr/bin/env bash
# gpu_bind.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

set -eu
case "${BENCH_PLACEMENT:?}" in
  ibonly) export CUDA_VISIBLE_DEVICES=0 ;;
  nvl4) export CUDA_VISIBLE_DEVICES="${OMPI_COMM_WORLD_LOCAL_RANK:?}" ;;
  *) echo "ERROR: invalid BENCH_PLACEMENT: $BENCH_PLACEMENT" >&2; exit 1 ;;
esac
exec "$@"
