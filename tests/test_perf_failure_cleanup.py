# test_perf_failure_cleanup.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


COLLECT = Path(__file__).resolve().parent.parent / 'collect'


def is_running(pid):
    try:
        status = Path(f'/proc/{pid}/status').read_text()
    except FileNotFoundError:
        return False
    return not any(line.startswith('State:') and 'Z' in line.split()[1]
                   for line in status.splitlines())


class PerfFailureCleanupTest(unittest.TestCase):
    def test_immediate_perf_failure_does_not_hang(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            perf = root / 'perf'
            perf.write_text(
                '#!/bin/bash\n'
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "-t" ]; then shift; echo "$1" > "$TARGET_PID"; break; fi\n'
                '  shift\n'
                'done\n'
                'exit 23\n'
            )
            perf.chmod(0o755)
            env = os.environ.copy()
            env.update({
                'PATH': directory + os.pathsep + env['PATH'],
                'EXEC_FILE': 'display only',
                'CE_REGION_MODE': 'FALSE',
                'PERF_RECORD_NAME': str(root / 'record'),
                'PERF_REPORT_NAME': str(root / 'report'),
                'OMP_NUM_THREADS': '1',
                'SAMPLING_FREQ': '100',
                'TARGET_PID': str(root / 'target.pid'),
            })
            try:
                result = subprocess.run(
                    [str(COLLECT / 'run_perf.sh'), 'NOMPI', '1', 'cycles', '--',
                     '/bin/sleep', '30'],
                    env=env, capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 23, result.stderr)
                self.assertFalse(is_running(int((root / 'target.pid').read_text())))
            finally:
                path = root / 'target.pid'
                if path.exists():
                    pid = int(path.read_text())
                    if is_running(pid):
                        os.kill(pid, signal.SIGKILL)

    def test_perf_failure_terminates_application_and_child(self):
        for script, mode in (('run_perf.sh', 'NOMPI'),
                             ('run_wrapper.sh', 'NOMPI'),
                             ('run_wrapper.sh', 'MPI')):
            with self.subTest(script=script, mode=mode), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                binary = root / 'python-target'
                binary.symlink_to(sys.executable)
                app = root / 'app.py'
                app.write_text(
                    'import os, signal, time\n'
                    'child = os.fork()\n'
                    'if child == 0:\n'
                    '    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n'
                    '    open(os.environ["CHILD_PID"], "w").write(str(os.getpid()))\n'
                    '    while True: time.sleep(1)\n'
                    'while not os.path.exists(os.environ["CHILD_PID"]): time.sleep(0.01)\n'
                    'open(os.environ["PARENT_PID"], "w").write(str(os.getpid()))\n'
                    'os.open(os.environ["CE_PERF_CTL_FILE"], os.O_WRONLY)\n'
                )
                perf = root / 'perf'
                perf.write_text(
                    '#!/bin/bash\n'
                    'for ((i=0;i<500;i++)); do\n'
                    '  [ -s "$PARENT_PID" ] && [ -s "$CHILD_PID" ] && exit 23\n'
                    '  sleep 0.01\n'
                    'done\n'
                    'exit 24\n'
                )
                perf.chmod(0o755)
                env = os.environ.copy()
                env.update({
                    'PATH': directory + os.pathsep + env['PATH'],
                    'PARENT_PID': str(root / 'parent.pid'),
                    'CHILD_PID': str(root / 'child.pid'),
                    'EXEC_FILE': 'display only',
                    'CE_REGION_MODE': 'TRUE',
                    'CE_PERF_CTL_FILE': str(root / 'fifo'),
                    'CE_MPI_MODE': 'TRUE' if mode == 'MPI' else 'FALSE',
                    'BINARY_NAME': str(binary),
                    'OMP_NUM_THREADS': '2',
                    'OMPI_COMM_WORLD_SIZE': '4',
                    'OMPI_COMM_WORLD_LOCAL_SIZE': '2',
                    'PERF_RECORD_NAME': str(root / 'record'),
                    'PERF_REPORT_NAME': str(root / 'report'),
                    'PS_NAME': str(root / 'ps'),
                    'MPI_INFO_NAME': str(root / 'mpi'),
                    'SAMPLING_FREQ': '100',
                })
                try:
                    result = subprocess.run(
                        [str(COLLECT / script), mode, '1', 'cycles', '--',
                         str(binary), str(app)],
                        env=env, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 23, result.stderr)
                    self.assertIn('perf record failed with status 23', result.stderr)
                    self.assertFalse((root / 'fifo').exists())
                    for path in (root / 'parent.pid', root / 'child.pid'):
                        pid = int(path.read_text())
                        for _ in range(50):
                            if not is_running(pid):
                                break
                            time.sleep(0.02)
                        self.assertFalse(is_running(pid), f'process {pid} is still running')
                finally:
                    for path in (root / 'parent.pid', root / 'child.pid'):
                        if path.exists():
                            pid = int(path.read_text())
                            if is_running(pid):
                                os.kill(pid, signal.SIGKILL)


if __name__ == '__main__':
    unittest.main()
