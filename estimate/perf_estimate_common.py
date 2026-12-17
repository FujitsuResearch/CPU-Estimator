# perf_estimate_common.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import sys

# 標準エラー出力に出力する関数
def stderr_msg(log_level, message):
    print(f'[{log_level}] {message}', file=sys.stderr)

# ERRORメッセージ出力用の関数
def err_msg(error_message):
    stderr_msg('ERROR', error_message)

# WARNINGメッセージ出力用の関数
def warn_msg(warn_message):
    stderr_msg('WARNING', warn_message)
