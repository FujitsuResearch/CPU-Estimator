#!/bin/bash
# performance_collect.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

export LANG=C

# ログファイルを生成する場合は、このexecを有効にしてください
# 有効にした場合、本ツールの出力するエラーはすべて標準出力に出力される
#exec > >(tee -a log_$(date '+%Y%m%d-%H%M%S').txt) 2>&1

# 自分自身が存在するディレクトリを把握
# 他のスクリプトを呼ぶ際は、そのディレクトリを付加し絶対パスで呼ぶ
SCRIPTDIR=$(dirname $(readlink -f ${BASH_SOURCE:-$0}))
source ${SCRIPTDIR}/perf_common.sh

# 各スクリプトファイルのための一時ファイル名
TMP_DATE=$(date '+%Y%m%d%H%M%S')
TMP_UUID=$(uuidgen)
UNIQUE_FILENAME_NUMBER="${TMP_DATE}_${TMP_UUID}"
export PERF_RECORD_NAME="perf_record.${UNIQUE_FILENAME_NUMBER}"
export PERF_REPORT_NAME="perf_report.${UNIQUE_FILENAME_NUMBER}"
export PERF_STAT_NAME="perf_stat.${UNIQUE_FILENAME_NUMBER}"
export PS_NAME="ps.${UNIQUE_FILENAME_NUMBER}"
export MPI_INFO_NAME="mpi_info.${UNIQUE_FILENAME_NUMBER}"
# 一時ファイルの削除を制御
KEEP_TMP=${KEEP_TMP:-"FALSE"}
# 空実行の複数実行を制御
RUN_ASIS_AGAIN=${RUN_ASIS_AGAIN:-"TRUE"}
# メモリーバンド幅ネックと判定したワーニングをエラーとして扱うか
MBW_WARN_AS_ERR=${MBW_WARN_AS_ERR:-"FALSE"}
# MPI : ノード数
export CE_MPI_NODES=0
# MPI : 総プロセス数
export CE_MPI_PROCS=0
# スレッド数
export CE_THREADS_PER_PROC=0
# コア数を自動で設定し、設定されたコア数とその半数のコア数の連続実行を行うか
CE_AUTO_MODE=${CE_AUTO_MODE:-"FALSE"}
# perfの採取実行か否かを判定するフラグ（区間指定のAPI側で判断するための環境変数）
export CE_PERF_FLAG="FALSE"

# サポートシステム設定
SYSTEM_NAME=${SYSTEM_NAME:-"GENERIC"}

# スクリプト呼び出し関数(汎用)
# コマンド実行と、その結果が異常であればエラー出力関数を呼ぶ
command_run() {
    "$@" || error_and_exit "$*"
}

# スクリプト呼び出し関数(ラップされたスクリプト用)
# コマンド実行と、その結果の異常値別に処理を行う関数
command_run_with_wrapper() {
    "$@"
    local exit_status=$?

    case ${exit_status} in
        0)
            return 0
            ;;
        100)
	    # psコマンドの結果から指定されたバイナリファイル名が見つからないときの分岐
	    err_msg ""
	    err_msg "\"BINARY_NAME=${BINARY_NAME}\" not found"
	    err_msg "Please check again"
            error_and_exit "$*"
            ;;
        *)
            error_and_exit "$*"
            ;;
    esac
}

# スクリプト呼び出し関数(メモリーバンド幅チェック用)
# コマンド実行と、その結果の異常値別に処理を行う関数
command_run_with_mbw() {
    "$@"
    local exit_status=$?
    local MBW_NECK_MSG="memory bandwidth bottleneck."

    case ${exit_status} in
        0)
            return 0
            ;;
        100)
            if [[ ${CE_MPI_MODE} == "TRUE" || ${CE_AUTO_MODE} != "TRUE" ]]; then
                # 任意コア数実行の場合とMPIの場合、デフォルトは警告メッセージを出力し、処理を続行。
                # 環境変数の設定次第ではエラーにするように。
                if [ ${MBW_WARN_AS_ERR} == "TRUE" ]; then
                    err_msg "Environment variable MBW_WARN_AS_ERR is set, and the measurement indicates that the workload is memory-bandwidth-bound."
                    err_msg "Please reduce the number of threads to avoid the memory bandwidth bottleneck."
                    err_msg "Execution will be terminated."
                    error_and_exit "$*"
                fi
                warn_msg "The measured pattern is memory-bandwidth-bound. Please interpret the results with caution."
                return 0
            else
                info_msg "${MBW_NECK_MSG}"
                info_msg "process procedure repeated."
                # コア数の調整して再実行
                source ${SCRIPTDIR}/${SCRIPTS["ENV_SET"]}
                ENV_SET_COUNT=$((++ENV_SET_COUNT))
                return 100
            fi
            ;;
        *)
            error_and_exit "$*"
            ;;
    esac
}

# 実行ファイルがラッパー形式の時もしくは、MPIの時、
# バイナリ名をこの環境変数に設定する
export BINARY_NAME=${BINARY_NAME:-}
# MPI対応モードで動作するか、自分自身のファイル名で判断する
# MPI対応版のファイル名をシンボリックで作成するため、
# readlink -fなどではなくbasenameで取得する
COLLECT_SCRIPT_NAME="performance_collect.sh"
if [ "$(basename "$0")" == "mpi_${COLLECT_SCRIPT_NAME}" ]; then
    export CE_MPI_MODE="TRUE"
    # 実行するMPIプログラム名の指定は必須
    # プロセス情報(psコマンド)からrank0を探すため
    if [ -z "${BINARY_NAME}" ]; then
        err_msg "BINARY_NAME not define."
        error_and_exit "$0"
    fi
    # MPI実行時に結果が保証されない旨のメッセージを出力
    warn_msg "MPI performance metrics might be inaccurate. Interpret with caution."
else
    export CE_MPI_MODE="FALSE"
fi

# 実行するスクリプトファイル
declare -A SCRIPTS=(
    ["ENV_SET"]="enviroment_set.sh"
    ["RUN_APPLI"]="run_appli.sh"
    ["RUN_PERF"]="run_perf.sh"
    ["RUN_WRAPPER"]="run_wrapper.sh"
    ["MEM_BAND_CHK"]="mem_band_check.sh"
    ["PERF_AGGRE"]="perf_aggregate.py"
)

# 実行アプリの入力チェック
EXEC_ARGS=("$@")
if [ ${#EXEC_ARGS[@]} -eq 0 ] || [ -z "${EXEC_ARGS[0]}" ]; then
    err_msg "no exec file."
    error_and_exit "$0"
fi
printf -v EXEC_FILE '%q ' "${EXEC_ARGS[@]}"
export EXEC_FILE

if [[ ${CE_MPI_MODE} != "TRUE" && ${CE_AUTO_MODE} != "TRUE" && -z ${OMP_NUM_THREADS} ]]; then
    err_msg "OMP_NUM_THREADS must be set for non-MPI manual mode."
    error_and_exit "$0"
fi

# 実行するスクリプトファイルの存在チェック
ERROR_FLAG=0
for SCRIPT in "${SCRIPTS[@]}"
do
    if [ ! -f ${SCRIPTDIR}/${SCRIPT} ]; then
        err_msg "${SCRIPTDIR}/${SCRIPT} not exist."
        ERROR_FLAG=1
    fi
done
if [ ${ERROR_FLAG} -ne 0 ]; then
    error_and_exit "$0"
fi

print_config_line() {
    printf '    %-20s: %s\n' "$1" "$2"
}

# 設定サマリの表示
print_config() {
    local PROGRAM_TYPE
    local THREAD_LABEL

    if [[ "${CE_MPI_MODE}" == "TRUE" ]]; then
        PROGRAM_TYPE="MPI"
        THREAD_LABEL="Threads per Process"
    else
        PROGRAM_TYPE="NO MPI"
        THREAD_LABEL="Threads"
    fi

    echo
    echo "--- CPU-Estimator Configuration Summary ---"
    echo "  [Executed Command]"
    print_config_line "Command Line" "${EXEC_FILE}"
    echo
    echo "  [Program Type]"
    print_config_line "Type" "${PROGRAM_TYPE}"
    echo
    echo "  [Node Resource]"
    print_config_line "Total Cores per Node" "${CORES_PER_NODE}"
    echo
    echo "  [Input Environment Variables]"
    print_config_line "BINARY_NAME" "${BINARY_NAME:-"None"}"
    echo
    echo "  [Configured Parameters]"
    if [[ "${CE_MPI_MODE}" == "TRUE" ]]; then
        print_config_line "Nodes" "${CE_MPI_NODES}"
        print_config_line "Processes" "${CE_MPI_PROCS}"
        print_config_line "${THREAD_LABEL}" "${CE_THREADS_PER_PROC}"
    else
        print_config_line "${THREAD_LABEL}" "${OMP_NUM_THREADS}"
    fi
    echo "-----------------------------"
    echo
}

# perfなど使用せず、アプリそのままの実行
run_asis() {
    command_run "${SCRIPTDIR}/${SCRIPTS["RUN_APPLI"]}" "${EXEC_ARGS[@]}"
}

# modeに従ってperf record/reportを実行する
execute_run_perf() {
    # バイナリファイル名が指定されているかどうかで処理を分岐する
    if [ -z "${BINARY_NAME}" ]; then
	# バイナリファイル名が指定されていない
        command_run "${SCRIPTDIR}/${SCRIPTS["RUN_PERF"]}" "${RUN_MODE}" "${#EVENTS_OPTIONS[@]}" "${EVENTS_OPTIONS[@]}" -- "${EXEC_ARGS[@]}"
    else
	# バイナリファイル名が指定されている
        command_run_with_wrapper "${SCRIPTDIR}/${SCRIPTS["RUN_WRAPPER"]}" "${RUN_MODE}" "${#EVENTS_OPTIONS[@]}" "${EVENTS_OPTIONS[@]}" -- "${EXEC_ARGS[@]}"
        # MPIの場合、ノード数などの情報がファイルに出力されるため、
        # その情報をsourceで読み込む
        [[ ${CE_MPI_MODE} == "TRUE" ]] && source ${MPI_INFO_NAME}.txt
    fi

    # 実行条件のサマリを出力
    print_config
}

# perf reportの結果を集計する
execute_perf_aggregate() {
    if [ ${CE_MPI_MODE} == "TRUE" ]; then
        # MPIの場合、使用スレッド数として、以下の計算結果を設定する
        #     "総プロセス数" * "1プロセスあたりのスレッド数"
        local CORES=$((CE_MPI_PROCS * CE_THREADS_PER_PROC))
    else
        local CORES=${OMP_NUM_THREADS}
    fi

    local python_opts=(
        --mode ${RUN_MODE}
        --cores ${CORES}
        --report-files ${PERF_REPORT_NAME}.${RUN_MODE}_${OMP_NUM_THREADS}c*.txt
        --tmp-date-uuid "${UNIQUE_FILENAME_NUMBER}"
        --sampling-freq ${SAMPLING_FREQ}
    )
    if [[ ${CE_MPI_MODE} == "TRUE" ]]; then
        python_opts+=(
            --nodes "${CE_MPI_NODES}"
            --procs "${CE_MPI_PROCS}"
            --threads-per-proc "${CE_THREADS_PER_PROC}"
            --host-name "$(hostname)"
            --rank-id "0"
        )
    fi

    command_run python3 ${SCRIPTDIR}/${SCRIPTS["PERF_AGGRE"]} "${python_opts[@]}"
}

# 以降、main処理

# 各スクリプトを順に呼びだす
export ENV_SET_COUNT=0
if [ ${CE_MPI_MODE} == "TRUE" ]; then
    RUN_MODE="MPI"
else
    RUN_MODE="NOMPI"
fi

# 測定環境設定
source ${SCRIPTDIR}/${SCRIPTS["ENV_SET"]}
ENV_SET_COUNT=$((++ENV_SET_COUNT))

RUN_ASIS_DONE="FALSE"
while true
do
    # プログラムの実行と実行時間採取
    # 必ず1回は実行する。もしその後、メモリバンド幅ネックと判断され、
    # 再度実行される場合は環境変数 RUN_ASIS_AGAIN で制御する
    if [ ${RUN_ASIS_DONE} == "FALSE" ]; then
        run_asis
        RUN_ASIS_DONE="TRUE"
    elif [ ${RUN_ASIS_AGAIN} == "TRUE" ]; then
        run_asis
    fi

    # メモリバンド幅ネックになっていないかチェック
    command_run_with_mbw "${SCRIPTDIR}/${SCRIPTS["MEM_BAND_CHK"]}" "${SYSTEM_NAME}" -- "${EXEC_ARGS[@]}" || {
        # 異常ステータスが返されるのは100のみであるため、特にステータスの値を
        # 判定することはせずにcontinueする
        continue
    }

    break
done

# ハイコアでの性能取得
execute_run_perf

# 取得した性能を集計しJSONで出力
execute_perf_aggregate

# 任意コア数実行の場合とMPI実行の場合、スレッド数の自動調整は実施しないため、
# 一度性能が採取できたら終了とする
if [[ ${CE_MPI_MODE} == "TRUE" || ${CE_AUTO_MODE} != "TRUE" ]]; then
    delete_tmp
    exit 0
fi

# 以降の処理は自動実行のみ実施

# 測定環境設定
source ${SCRIPTDIR}/${SCRIPTS["ENV_SET"]}

# ローコアでの性能取得
execute_run_perf

# 取得した性能を集計しJSONで出力
execute_perf_aggregate

delete_tmp
