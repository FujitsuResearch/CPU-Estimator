# test_collect_config.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import os
import subprocess
import unittest
from pathlib import Path


COLLECT_DIR = Path(__file__).resolve().parent.parent / 'collect'
ERROR = 'OMP_NUM_THREADS must be set for non-MPI manual mode.'


class CollectConfigTest(unittest.TestCase):
    def run_collect(self, script, overrides):
        env = os.environ.copy()
        for name in ('OMP_NUM_THREADS', 'BINARY_NAME', 'CE_AUTO_MODE'):
            env.pop(name, None)
        env.update(overrides)
        return subprocess.run([str(COLLECT_DIR / script), '/bin/false'],
                              env=env, capture_output=True, text=True)

    def test_manual_non_mpi_requires_threads_before_running_application(self):
        for overrides in ({}, {'OMP_NUM_THREADS': ''}):
            with self.subTest(overrides=overrides):
                result = self.run_collect('performance_collect.sh', overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(ERROR, result.stderr)
                self.assertNotIn('Run Application.', result.stdout)

    def test_explicit_threads_auto_and_mpi_are_not_rejected(self):
        for script, overrides in (
            ('performance_collect.sh', {'OMP_NUM_THREADS': '2'}),
            ('performance_collect.sh', {'CE_AUTO_MODE': 'TRUE'}),
            ('mpi_performance_collect.sh', {'BINARY_NAME': '/bin/false'}),
        ):
            with self.subTest(script=script, overrides=overrides):
                result = self.run_collect(script, overrides)
                self.assertNotIn(ERROR, result.stderr)
                self.assertIn('Run Application.', result.stdout)


if __name__ == '__main__':
    unittest.main()
