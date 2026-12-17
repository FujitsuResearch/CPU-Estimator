# perf_estimate.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

def compute_estimate(high_core_time, low_core_time, high_core, low_core,
        estimate_core, verbose_mode=False):

    def print_verbose(verbose_line, indent=4):
        space = ' ' * indent
        for i in verbose_line:
            print(space + i)

    # 並列化率の調整が行われたかどうかを判断する変数
    adjust_flag = False

    # コアが大きい方の実行時間が0である場合、推定値0を返却する
    # 推定計算を行うことができないため
    if high_core_time == 0:
        return 0, adjust_flag

    # HIGHコア実行時の並列時間を格納する変数
    parallel_time = (low_core_time - high_core_time) / ((high_core / low_core) - 1)
    
    # HIGHコア実行の並列化率を格納する変数
    parallelization_rate = parallel_time / high_core_time

    # 並列化率が[0, 1]の範囲外の場合に調整を行う
    if parallelization_rate > 1:
        parallelization_rate = 1.0
        adjust_flag = True
    elif parallelization_rate < 0:
        parallelization_rate = 0.0
        adjust_flag = True

    # アムダール式の分母
    denominator = ((1 - parallelization_rate) + 
            (parallelization_rate / (estimate_core / high_core)))

    # アムダールの法則から算出した推定コア数時の速度向上率を格納する変数
    speed_improvement_estimate = 1 / denominator
    
    # 算出した推定コア数の実行時間を格納する変数
    estimate_core_time = high_core_time / speed_improvement_estimate
    
    # verbose_mode=Trueの時デバッグモードとして計算過程を詳しく出力する
    # TODO verbose_lineをタプルからリストに変更したら並列化率の調整メッセージの出力処理がやりやすいかも
    if verbose_mode:
        verbose_line = (
            'HIGH : {} (s)'.format(high_core_time),
            'LOW  : {} (s)'.format(low_core_time),
            'Parallel time for HIGH core execution',
            '    ({} - {}) / (({} / {}) - 1 ) = {}'.format(
                low_core_time,
                high_core_time,
                high_core,
                low_core,
                parallel_time
            ),
            'Parallelization rate of HIGH core execution',
            '    {} / {} = {}'.format(
                parallel_time,
                high_core_time,
                parallelization_rate
            ),
            'Speed improvement rate of estimate core execution',
            '    1 / ((1 - {}) + ({} / ({} / {}))) = {}'.format(
                parallelization_rate,
                parallelization_rate,
                estimate_core,
                high_core,
                speed_improvement_estimate
            ),
            'Estimate core time',
            '    {} / {} = {}'.format(
                high_core_time,
                speed_improvement_estimate,
                estimate_core_time
            )
        )
        print_verbose(verbose_line)
    
    return estimate_core_time, adjust_flag
