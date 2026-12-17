#!/bin/bash
# perf_common.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

# メッセージ出力
stderr_msg() {
    echo "[$1] $2" >&2
}

err_msg() {
    stderr_msg "ERROR" "$1"
}

warn_msg() {
    stderr_msg "WARNING" "$1"
}

stdout_msg() {
    echo "[$1] $2"
}

info_msg() {
    stdout_msg "INFO" "$1"
}

start_application() {
    local group attempt
    setsid "$@" &
    APPLICATION_PID=$!
    for ((attempt=0; attempt<100; attempt++)); do
        group=$(ps -o pgid= -p "${APPLICATION_PID}") || {
            if kill -0 "${APPLICATION_PID}" 2>/dev/null; then
                err_msg "Failed to inspect application process ${APPLICATION_PID}."
                if ! kill -KILL "${APPLICATION_PID}" 2>/dev/null && kill -0 "${APPLICATION_PID}" 2>/dev/null; then
                    err_msg "Failed to kill application process ${APPLICATION_PID}."
                    return 1
                fi
            fi
            wait "${APPLICATION_PID}" || :
            err_msg "Application exited before its process group was ready."
            return 1
        }
        group=${group//[[:space:]]/}
        if [[ "${group}" == "${APPLICATION_PID}" ]]; then
            return 0
        fi
        sleep 0.01
    done
    err_msg "Application process group was not established."
    if ! kill -KILL "${APPLICATION_PID}" 2>/dev/null && kill -0 "${APPLICATION_PID}" 2>/dev/null; then
        err_msg "Failed to kill application process ${APPLICATION_PID}."
        return 1
    fi
    wait "${APPLICATION_PID}" 2>/dev/null || :
    return 1
}

terminate_application() {
    local leader=$1
    local members pid attempt
    local failed=0

    members=$(ps -eo pid=,pgid=,stat=) || {
        err_msg "Failed to inspect application processes."
        return 1
    }
    while read -r pid; do
        [ -n "${pid}" ] || continue
        if ! kill -TERM "${pid}" 2>/dev/null && kill -0 "${pid}" 2>/dev/null; then
            err_msg "Failed to terminate application process ${pid}."
            failed=1
        fi
    done < <(awk -v group="${leader}" '$2 == group && $3 !~ /^Z/ {print $1}' <<< "${members}")

    for ((attempt=0; attempt<10; attempt++)); do
        members=$(ps -eo pid=,pgid=,stat=) || {
            err_msg "Failed to inspect application processes."
            return 1
        }
        if ! awk -v group="${leader}" '$2 == group && $3 !~ /^Z/ {found=1} END {exit !found}' <<< "${members}"; then
            break
        fi
        sleep 0.1
    done
    while read -r pid; do
        [ -n "${pid}" ] || continue
        if ! kill -KILL "${pid}" 2>/dev/null && kill -0 "${pid}" 2>/dev/null; then
            err_msg "Failed to kill application process ${pid}."
            failed=1
        fi
    done < <(awk -v group="${leader}" '$2 == group && $3 !~ /^Z/ {print $1}' <<< "${members}")

    if [ "${failed}" -ne 0 ]; then
        return 1
    fi
    wait "${leader}" 2>/dev/null || :
    return "${failed}"
}

create_control_fifo() {
    if ! mkfifo -- "${CE_PERF_CTL_FILE}"; then
        if [[ -e "${CE_PERF_CTL_FILE}" || -L "${CE_PERF_CTL_FILE}" ]]; then
            err_msg "Control file already exists: ${CE_PERF_CTL_FILE}. Please specify a different path."
        else
            err_msg "Failed to create perf control FIFO: ${CE_PERF_CTL_FILE}"
        fi
        return 1
    fi
    if ! CONTROL_FIFO_ID=$(stat -c '%d:%i' -- "${CE_PERF_CTL_FILE}"); then
        err_msg "Failed to identify the created control FIFO: ${CE_PERF_CTL_FILE}"
        return 1
    fi
}

remove_control_fifo() {
    local current_id
    [[ -n "${CONTROL_FIFO_ID}" ]] || return 0
    if [[ ! -e "${CE_PERF_CTL_FILE}" && ! -L "${CE_PERF_CTL_FILE}" ]]; then
        CONTROL_FIFO_ID=
        return 0
    fi
    if [[ ! -p "${CE_PERF_CTL_FILE}" || -L "${CE_PERF_CTL_FILE}" ]] ||
       ! current_id=$(stat -c '%d:%i' -- "${CE_PERF_CTL_FILE}") ||
       [[ "${current_id}" != "${CONTROL_FIFO_ID}" ]]; then
        err_msg "Control FIFO was replaced; refusing to remove: ${CE_PERF_CTL_FILE}"
        return 1
    fi
    if ! rm -- "${CE_PERF_CTL_FILE}"; then
        err_msg "Failed to remove control FIFO: ${CE_PERF_CTL_FILE}"
        return 1
    fi
    CONTROL_FIFO_ID=
}

cleanup_control_fifo() {
    local status=$?
    trap - EXIT
    if ! remove_control_fifo; then
        status=1
    fi
    exit "${status}"
}

# 一時ファイルを削除する関数
delete_tmp() {
    if [[ ${KEEP_TMP} == "TRUE" || ${KEEP_TMP} == "true" ]]; then
        return
    fi
    rm -f \
        ${PERF_RECORD_NAME}* \
        ${PERF_REPORT_NAME}* \
        ${PERF_STAT_NAME}* \
        ${PS_NAME}* \
        ${MPI_INFO_NAME}*
}

# エラーが発生した場合のエラー出力関数
error_and_exit() {
    local fname=$1
    err_msg "$(date '+%Y%m%d-%H%M%S') : $fname failed"
    delete_tmp
    exit 1
}
