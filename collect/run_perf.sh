#!/bin/bash
# run_perf.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
set -e
echo "exec. ${BASH_SOURCE:-$0}"

SCRIPTDIR=$(dirname $(readlink -f ${BASH_SOURCE:-$0}))
source "${SCRIPTDIR}/perf_common.sh"
CONTROL_FIFO_ID=
trap cleanup_control_fifo EXIT

MODE=$1
EVENT_COUNT=$2
shift 2
EVENTS_OPTIONS=("${@:1:EVENT_COUNT}")
shift "${EVENT_COUNT}"
shift
EXEC_ARGS=("$@")

echo ""
echo "Run ${MODE} perf."
echo "    OMP_NUM_THREADS = ${OMP_NUM_THREADS}"
echo "    Exec file       = ${EXEC_FILE}"
echo "    REGION_MODE     = ${CE_REGION_MODE}"
echo ""

if [ "${CE_REGION_MODE}" == "TRUE" ]; then
    export CE_PERF_FLAG="TRUE"
fi

# イベント数により、複数回実行
# 親から4つずつ連結したオプションが引数で渡ってくる
loop_num=0
for events_option in "${EVENTS_OPTIONS[@]}"
do
    # 区間指定機能の制御ファイルを作成する
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        create_control_fifo || exit 1
    fi

    DATA_NAME=${PERF_RECORD_NAME}.${MODE}_${OMP_NUM_THREADS}c.${loop_num}.data
    # マスタースレッドのみをperf -tで採取するため、アプリはバックグランド
    # 実行して、そのPID(TID)をperf -tで指定する
    start_application "${EXEC_ARGS[@]}"
    TID=${APPLICATION_PID}

    # 計測方法を"全体" もしくは "区間指定"で perfを実行する
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        perf_args=(-D -1 --control=fifo:"${CE_PERF_CTL_FILE}")
    else
        perf_args=()
    fi
    if perf record "${perf_args[@]}" -F "${SAMPLING_FREQ}" -e "${events_option}" -o "${DATA_NAME}" -t "${TID}"; then
        :
    else
        perf_status=$?
        err_msg "perf record failed with status ${perf_status}; terminating the application."
        terminate_application "${TID}" || err_msg "Application cleanup failed."
        exit "${perf_status}"
    fi

    # バックグランド実行したアプリケーションの終了を待つ
    wait ${TID}

    # 区間指定機能の制御ファイルの削除
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        remove_control_fifo
    fi

    perf report --no-demangle -F overhead,sample,period,comm,dso,symbol -i ${DATA_NAME} > ${PERF_REPORT_NAME}.${MODE}_${OMP_NUM_THREADS}c.${loop_num}.txt

    loop_num=$((++loop_num))
done
