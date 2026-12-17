# test_collect_arguments.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


COLLECT = Path(__file__).resolve().parent.parent / 'collect'


class CollectArgumentsTest(unittest.TestCase):
    def test_arguments_reach_application_in_all_execution_modes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / 'python-target'
            binary.symlink_to(sys.executable)
            app = root / 'app.py'
            app.write_text(
                'import json, os, sys, time\n'
                'with open(os.environ["ARGS_LOG"], "a") as f:\n'
                '    f.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                'time.sleep(0.3)\n'
            )
            perf = root / 'perf'
            perf.write_text(
                '#!/bin/bash\n'
                'case "$1" in\n'
                '  record) sleep 0.05 ;;\n'
                '  report) echo report ;;\n'
                '  stat) shift 3; "$@"; result=$?; '
                'printf "1 cmem_rd_data\\n2 cmem_wr_total_bytes\\n1 seconds time elapsed\\n" >&2; '
                'exit "$result" ;;\n'
                'esac\n'
            )
            perf.chmod(0o755)
            args = ['argument with spaces', '', '*.txt', '--', 'quote"here']
            env = os.environ.copy()
            env.update({
                'PATH': directory + os.pathsep + env['PATH'],
                'ARGS_LOG': str(root / 'args'),
                'EXEC_FILE': 'display only',
                'OMP_NUM_THREADS': '2',
                'CE_REGION_MODE': 'FALSE',
                'CE_MPI_MODE': 'FALSE',
                'BINARY_NAME': str(binary),
                'PERF_RECORD_NAME': str(root / 'record'),
                'PERF_REPORT_NAME': str(root / 'report'),
                'PERF_STAT_NAME': str(root / 'stat'),
                'PS_NAME': str(root / 'ps'),
                'MPI_INFO_NAME': str(root / 'mpi'),
                'SAMPLING_FREQ': '100',
                'THRESHOLD_SECONDS': '-1',
                'OMPI_COMM_WORLD_SIZE': '4',
                'OMPI_COMM_WORLD_LOCAL_SIZE': '2',
            })
            app_args = [str(binary), str(app), *args]
            cases = [
                ('run_appli.sh', app_args, 'FALSE', 1),
                ('mem_band_check.sh', ['GH200', '--', *app_args], 'FALSE', 1),
                ('run_perf.sh', ['NOMPI', '2', 'cycles', 'instructions', '--', *app_args], 'FALSE', 2),
                ('run_wrapper.sh', ['NOMPI', '1', 'cycles', '--', *app_args], 'FALSE', 1),
                ('run_wrapper.sh', ['MPI', '1', 'cycles', '--', *app_args], 'TRUE', 1),
            ]
            for script, arguments, mpi_mode, count in cases:
                with self.subTest(script=script, mpi_mode=mpi_mode):
                    log = root / 'args'
                    log.unlink(missing_ok=True)
                    env['CE_MPI_MODE'] = mpi_mode
                    result = subprocess.run(
                        [str(COLLECT / script), *arguments], env=env,
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual([json.loads(line) for line in log.read_text().splitlines()],
                                     [args] * count)

            collect_copy = root / 'collect'
            shutil.copytree(COLLECT, collect_copy, symlinks=True)
            (collect_copy / 'run_appli.sh').write_text('#!/bin/bash\n"$@"\nexit 1\n')
            for script in ('performance_collect.sh', 'mpi_performance_collect.sh'):
                with self.subTest(entrypoint=script):
                    log = root / 'args'
                    log.unlink(missing_ok=True)
                    result = subprocess.run(
                        [str(collect_copy / script), *app_args], env=env,
                        capture_output=True, text=True, timeout=10,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual([json.loads(line) for line in log.read_text().splitlines()],
                                     [args])


if __name__ == '__main__':
    unittest.main()
