#!/bin/bash
# enviroment_set.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
echo "exec. ${BASH_SOURCE:-$0}"
# 測定環境にあわせた環境変数などを設定する
# 親のスクリプトからsourceで読み込まれる
# (非MPIプログラム + 自動実行モード)の場合、複数回呼ばれる

# 一度だけ設定すればよい設定
if [ ${ENV_SET_COUNT} -eq 0 ]; then
    # 実コア数チェック lscpuの情報から採取
    # socketあたりのコア数
    CORES_PER_SOCKET=$(lscpu | grep 'Core(s) per socket:' | awk '{ print $4 }')
    # socket数
    SOCKETS=$(lscpu | grep 'Socket(s):' | awk '{ print $2 }')
    # コア数合計
    export CORES_PER_NODE=$((CORES_PER_SOCKET*SOCKETS))

    # perf recordで採取するイベント
    # イベント数によるperf record/reportの回数は自動調整される
    RECORD_EVENTS=("cycles" "instructions" "branches" "cache-misses")
    # 採取イベントを4つカンマ区切りで連結 perf record用
    EVENTS_OPTIONS=()
    for ((i=0; i<${#RECORD_EVENTS[@]}; i+=4))
    do
        subset=("${RECORD_EVENTS[@]:i:4}")
        j=$(IFS=,; echo "${subset[*]}")
        EVENTS_OPTIONS+=($j)
    done

    # perf recordのときのサンプリング周波数
    # perf record -Fに渡す数値
    export SAMPLING_FREQ=${SAMPLING_FREQ:-100}

    # 区間指定機能の設定
    export CE_REGION_MODE=${CE_REGION_MODE:-"FALSE"}
    export CE_PERF_CTL_FILE=${CE_PERF_CTL_FILE:-}
    
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        if [ -z "${CE_PERF_CTL_FILE}" ]; then
            export CE_PERF_CTL_FILE="$(pwd)/perf_ctl"
        fi
    fi
fi

# 任意コア数実行の場合とMPI実行の場合、スレッド並列数(OMP_NUM_THREADS)は
# ユーザーへ一任するため、ツールでの設定は実施しない
if [[ ${CE_MPI_MODE} == "TRUE" || ${CE_AUTO_MODE} != "TRUE" ]]; then
    return
fi

# 本スクリプトが呼ばれる度にコア数は
# 1ノードが持つ最大コア数 → 半分 → 半分 ...
# と設定する
# 呼ばれた回数は親のスクリプトから引数で渡ってくる

SET_CORES=$((CORES_PER_NODE/(2**ENV_SET_COUNT)))
if [ ${SET_CORES} -le 0 ]; then
     # 何回か呼ばれ、0以下となった場合、異常とする
     err_msg "SET_CORES <= 0"
     error_and_exit ${SCRIPTS["ENV_SET"]}
fi
export OMP_NUM_THREADS=${SET_CORES}
