#!/bin/bash
# run_appli.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
set -e
echo "exec. ${BASH_SOURCE:-$0}"

SCRIPTDIR=$(dirname $(readlink -f ${BASH_SOURCE:-$0}))
source ${SCRIPTDIR}/perf_common.sh

# プログラムを一度perfをかまさずにそのまま実行する
# 純粋な実行時間を測定する

# 実行時間が閾値より小さい場合、対象外アプリとし、
# ツール全体を中止させる
THRESHOLD_SECONDS=${THRESHOLD_SECONDS:-5}

# アプリの実行時間はbash組み込み変数SECONDSを活用
# 秒単位の整数値であるが、判断には十分な精度であるため
SECONDS=0

echo ""
echo "Run Application."
echo "    OMP_NUM_THREADS = ${OMP_NUM_THREADS}"
echo "    Exec file       = ${EXEC_FILE}"
echo ""
time -p "$@"
EXEC_SECONDS=${SECONDS}

if [ ${EXEC_SECONDS} -le ${THRESHOLD_SECONDS} ]; then
    err_msg "performance collect terminated."
    err_msg "because, ApplicationTime less than ${THRESHOLD_SECONDS}(sec)"
    exit 1
fi
