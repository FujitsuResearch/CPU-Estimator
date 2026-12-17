#!/bin/bash
# run_wrapper.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
set -e
echo "exec. ${BASH_SOURCE:-$0}"

SCRIPTDIR=$(dirname $(readlink -f ${BASH_SOURCE:-$0}))
source ${SCRIPTDIR}/perf_common.sh
CONTROL_FIFO_ID=
trap cleanup_control_fifo EXIT

create_env_err_msg() {
    local ENV
    local ENVS=""
    local seq=""

    for ENV in "$@"
    do
        ENVS+="${seq}${ENV}"
        seq=", "
    done

    echo "failed to obtain environment variables ("${ENVS}") from MPI rank 0."
}

get_env_value() {
    local ENV_INFO="$1"
    local ENV_NAME="$2"
    local value

    value=$(printf "%s\n" "${ENV_INFO}" | grep "^${ENV_NAME}=" 2>/dev/null) || return 1

    echo "${value}" | cut -d'=' -f2-
}

get_num_procs() {
    local ENV_INFO="$1"
    local ENV_NAMES=("OMPI_COMM_WORLD_SIZE" "PMI_SIZE")
    local value

    for ENV_NAME in "${ENV_NAMES[@]}"
    do
        value=$(get_env_value "${ENV_INFO}" "${ENV_NAME}") && {
            echo "${value}"
            return 0
        }
    done

    err_msg "$(create_env_err_msg "${ENV_NAMES[@]}")"
    return 1
}

get_num_nodes() {
    local ENV_INFO="$1"
    local TOTAL_PROCS="$2"
    local ENV_NAMES=("OMPI_COMM_WORLD_LOCAL_SIZE" "MPI_LOCALNRANKS")
    local value

    for ENV_NAME in "${ENV_NAMES[@]}"
    do
        value=$(get_env_value "${ENV_INFO}" "${ENV_NAME}") && {
            # ノード数は、総プロセス数と1ノードあたりのプロセス数から算出する
            # 切り上げの計算を行う
            echo "$(( (TOTAL_PROCS + value -1) / value ))"
            return 0
        }
    done

    err_msg "$(create_env_err_msg "${ENV_NAMES[@]}")"
    return 1
}

MODE=$1
EVENT_COUNT=$2
shift 2
EVENTS_OPTIONS=("${@:1:EVENT_COUNT}")
shift "${EVENT_COUNT}"
shift
EXEC_ARGS=("$@")

# MPIプログラムの場合、プログラムがmpirunにラップされている
# という意味で、MPIプログラム実行時も本スクリプトで情報採取する

echo ""
echo "Run ${MODE} perf."
echo "    OMP_NUM_THREADS = ${OMP_NUM_THREADS}"
echo "    Exec file       = ${EXEC_FILE}"
echo "    Binary file     = ${BINARY_NAME}"
echo "    REGION_MODE     = ${CE_REGION_MODE}"
echo ""

if [ "${CE_REGION_MODE}" == "TRUE" ]; then
    export CE_PERF_FLAG="TRUE"
fi

# イベント数により、複数回実行
# 親から4つずつ連結したオプションが引数で渡ってくる
loop_num=0
# ノード数やプロセス数の情報を取得したか否か
DONE_CHECK_PROC_INFO="FALSE"

for events_option in "${EVENTS_OPTIONS[@]}"
do
    # 区間指定機能の制御ファイルを作成する
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        create_control_fifo || exit 1
    fi

    DATA_NAME=${PERF_RECORD_NAME}.${MODE}_${OMP_NUM_THREADS}c.${loop_num}.data
    PS_DATA_NAME=${PS_NAME}.${MODE}_${OMP_NUM_THREADS}c.${loop_num}.txt
    # バイナリで指定されたアプリのマスタースレッドのみを採取するため、
    # アプリはバックグランド実行した後、psコマンドでバイナリで指定したアプリの
    # マスタースレッドのTIDをperf -tで指定する
    
    start_application "${EXEC_ARGS[@]}"
    TID=${APPLICATION_PID}

    # psコマンドの結果を保持する
    # -u で実行ユーザーのプロセスに限定し、-Lfでスレッドを含むフルフォーマット形式で出力する
    # (grepでの絞り込みは、ユーザー名が長いとpsのUID列が切り詰められ一致しないため使用しない)
    ps -u "$(id -un)" -Lf > ${PS_DATA_NAME}

    # 指定実行バイナリの名前がない場合、出てくるまでループする
    # ラッパースクリプトが終了しても見つからない場合、
    # ツールの実行を止める
    until awk -v binary_name="${BINARY_NAME}" \
	    '$10 == binary_name { found=1 } END { exit !found }' ${PS_DATA_NAME}
    do
	if awk -v tid="${TID}" '$2 == tid { found=1 } END { exit !found }' ${PS_DATA_NAME}; then
	    # TIDが見つかっている間は何もしない
	    :
	else
	    exit 100
	fi
	ps -u "$(id -un)" -Lf > ${PS_DATA_NAME}
    done	

    if [ ${CE_MPI_MODE} == "TRUE" ]; then
        # MPI実行の場合、プロセスIDが一番小さいプロセスをrank0とみなす
        # 見つけたrank0のプロセスIDはそのままマスタースレッドIDとなる
        MASTER_TID=$(awk -v binary_name="${BINARY_NAME}" '$10 == binary_name { print $2 }' ${PS_DATA_NAME} | sort -n | uniq | head -n1)

        # MPIノード数などの情報を環境変数から取得する
        # 1度のみの取得でよい
        if [[ "${DONE_CHECK_PROC_INFO}" == "FALSE" ]]; then
            DONE_CHECK_PROC_INFO="TRUE"
            PROC_ENV="$(tr '\0' '\n' < /proc/${MASTER_TID}/environ)"
            # 総プロセス数
            CE_MPI_PROCS=$(get_num_procs "${PROC_ENV}") || {
                terminate_application "${TID}" || err_msg "Application cleanup failed."
                error_and_exit "${BASH_SOURCE:-$0}"
            }
            # ノード数
            CE_MPI_NODES=$(get_num_nodes "${PROC_ENV}" "${CE_MPI_PROCS}") || {
                terminate_application "${TID}" || err_msg "Application cleanup failed."
                error_and_exit "${BASH_SOURCE:-$0}"
            }
            # スレッド数
            CE_THREADS_PER_PROC=$(get_env_value "${PROC_ENV}" "OMP_NUM_THREADS") || {
                # MPIのとき、OMP_NUM_THREADSが取得できない場合は、"1"を設定する
                # フラットMPIとみなすため
                CE_THREADS_PER_PROC=1
            }
        fi
    else 
        # PIDとTIDが一致するものを見つけて、そのTIDを代入する
        MASTER_TID=$(awk -v binary_name="${BINARY_NAME}" '$10 == binary_name && $2 == $4 { print $4 }' ${PS_DATA_NAME})
    fi

    # 計測方法を"全体" もしくは "区間指定"で perfを実行する
    if [ "${CE_REGION_MODE}" == "TRUE" ]; then
        perf_args=(-D -1 --control=fifo:"${CE_PERF_CTL_FILE}")
    else
        perf_args=()
    fi
    if perf record "${perf_args[@]}" -F "${SAMPLING_FREQ}" -e "${events_option}" -o "${DATA_NAME}" -t "${MASTER_TID}"; then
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

    # psコマンドの結果を保持している一時ファイルに、今回指定したマスタースレッドのTIDを記述する

    sed -i -e "1i\\Target thread ID = ${MASTER_TID}" -e "1i\\ " ${PS_DATA_NAME}

    loop_num=$((++loop_num))
done

if [[ ${CE_MPI_MODE} == "TRUE" ]]; then
    # MPIプログラムの場合、親スクリプトにノード数などを伝えるため、ファイルに出力する
    {
        # 総プロセス数
        echo "CE_MPI_PROCS=${CE_MPI_PROCS}"
        # ノード数
        echo "CE_MPI_NODES=${CE_MPI_NODES}"
        # スレッド数
        echo "CE_THREADS_PER_PROC=${CE_THREADS_PER_PROC}"
    } > ${MPI_INFO_NAME}.txt
fi
