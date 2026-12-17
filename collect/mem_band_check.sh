#!/bin/bash
# mem_band_check.sh COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0
set -e
echo "exec. ${BASH_SOURCE:-$0}"

SCRIPTDIR=$(dirname $(readlink -f ${BASH_SOURCE:-$0}))
source ${SCRIPTDIR}/perf_common.sh

echo ""
echo "Memory Band Width Check"
echo "    OMP_NUM_THREADS = ${OMP_NUM_THREADS}"
echo "    Exec file       = ${EXEC_FILE}"
echo ""

SYSTEM_NAME=$1
shift 2

# perf stat -eにより、メモリのread/writeイベントを収集し、
# 結果をファイルへ出力させる。perf出力は標準エラーに出力される。
TMP_FNAME=${PERF_STAT_NAME}.txt

# システムのメモリーバンド幅諸元
MEMBAND_SPEC=0

case "${SYSTEM_NAME}" in
    "GH200")
        MEMBAND_SPEC=384
        TARGET_EVENTS='nvidia_scf_pmu_0/cmem_rd_data/,nvidia_scf_pmu_0/cmem_wr_total_bytes/'
        perf stat -e ${TARGET_EVENTS} "$@" 2>${TMP_FNAME}
        # ファイルに出力されたイベント値からメモリ転送量を計算する
        # 計算にはawkコマンドのみ使用。
        RD_VAL=$(awk '/cmem_rd_data/ { gsub(/,/, "", $1); print $1 }' ${TMP_FNAME})
        WR_VAL=$(awk '/cmem_wr_total_bytes/ { gsub(/,/, "", $1); print $1 }' ${TMP_FNAME})
        EXEC_TIME=$(awk '/seconds time elapsed/ { gsub(/,/, "", $1); print $1 }' ${TMP_FNAME})
        MEMBAND=$(awk "BEGIN { printf \"%.2f\n\", ((${RD_VAL}*32) + ${WR_VAL}) / (${EXEC_TIME} * 10^9) }")
        ;;
    *)
        # 未登録システムの場合、メモリバンド幅チェックをスキップ
        warn_msg "Memory bandwidth check is skipped on this system."
        exit 0
        ;;
esac

# 算出したメモリ転送量と、諸元のバンド幅を比較し、
# 比率が0.70以上はメモリバンド幅ネックと判定する
# 0.70という閾値は外部から環境変数設定で変更可能
THRESHOLD_BW_RATIO=${THRESHOLD_BW_RATIO:-0.70}

BW_RATIO=$(awk "BEGIN { printf \"%.2f\n\", ${MEMBAND} / ${MEMBAND_SPEC} }")

# 算出したものと閾値を比較するが、bash if の比較は
# 整数しか扱えないため、整数化して比較する
BW_RATIO_INT=$(echo "${BW_RATIO}" | awk '{printf "%.0f\n", $1 * 100}')
THRESHOLD_BW_RATIO_INT=$(echo "${THRESHOLD_BW_RATIO}" | awk '{printf "%.0f\n", $1 * 100}')

if [ ${BW_RATIO_INT} -ge ${THRESHOLD_BW_RATIO_INT} ]; then
  echo "(BW_RATIO)          : ${BW_RATIO}"
  echo "(THRESHOLD_BW_RATIO): ${THRESHOLD_BW_RATIO}"
  exit 100
fi
