# test_region_cleanup.py COPYRIGHT FUJITSU LIMITED 2026
# SPDX-License-Identifier: Apache-2.0

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class RegionCleanupTest(unittest.TestCase):
    def test_parent_error_cleanup_does_not_remove_existing_fifo(self):
        for keep in ('TRUE', 'true', 'FALSE'):
            with self.subTest(keep=keep), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                fifo = root / 'perf_ctl'
                report = root / 'perf_report.test'
                os.mkfifo(fifo)
                report.touch()
                env = os.environ.copy()
                env.update({
                    'CE_REGION_MODE': 'TRUE',
                    'CE_PERF_CTL_FILE': str(fifo),
                    'KEEP_TMP': keep,
                    'PERF_RECORD_NAME': str(root / 'perf_record.'),
                    'PERF_REPORT_NAME': str(root / 'perf_report.'),
                    'PERF_STAT_NAME': str(root / 'perf_stat.'),
                    'PS_NAME': str(root / 'ps.'),
                    'MPI_INFO_NAME': str(root / 'mpi_info.'),
                })
                result = subprocess.run(
                    ['bash', '-c', 'source "$1"; error_and_exit test', 'bash',
                     str(ROOT / 'collect' / 'perf_common.sh')],
                    env=env, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn('test failed', result.stderr)
                self.assertTrue(fifo.is_fifo())
                self.assertEqual(report.exists(), keep != 'FALSE')

    def test_existing_paths_are_preserved_on_validation_and_creation_errors(self):
        for kind in ('file', 'fifo', 'directory', 'symlink', 'broken_symlink'):
            for script in ('run_perf.sh', 'run_wrapper.sh'):
                with self.subTest(kind=kind, script=script), tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    target = root / 'control'
                    if kind == 'file':
                        target.write_text('keep')
                    elif kind == 'fifo':
                        os.mkfifo(target)
                    elif kind == 'directory':
                        target.mkdir()
                    else:
                        destination = root / 'destination'
                        if kind == 'symlink':
                            destination.write_text('keep destination')
                        target.symlink_to(destination)
                    env = os.environ.copy()
                    env.pop('OMP_NUM_THREADS', None)
                    env.update({
                        'CE_REGION_MODE': 'TRUE',
                        'CE_PERF_CTL_FILE': str(target),
                        'CE_MPI_MODE': 'FALSE',
                        'KEEP_TMP': 'FALSE',
                        'EXEC_FILE': 'display',
                    })
                    result = subprocess.run(
                        [str(ROOT / 'collect' / 'performance_collect.sh'), '/bin/true'],
                        cwd=root, env=env, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('OMP_NUM_THREADS must be set', result.stderr)
                    self.assertTrue(target.exists() or target.is_symlink())
                    result = subprocess.run(
                        [str(ROOT / 'collect' / script), 'NOMPI', '1',
                         'cycles', '--', '/bin/true'],
                        cwd=root, env=env, capture_output=True, text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('Control file already exists', result.stderr)
                    self.assertTrue(target.exists() or target.is_symlink())
                    if kind == 'file':
                        self.assertEqual(target.read_text(), 'keep')
                    if kind == 'symlink':
                        self.assertEqual(destination.read_text(), 'keep destination')

    def test_fifo_creation_failure_is_not_reported_as_existing_path(self):
        with tempfile.TemporaryDirectory() as directory:
            env = os.environ.copy()
            env.update({
                'CE_REGION_MODE': 'TRUE',
                'CE_PERF_CTL_FILE': str(Path(directory) / 'missing' / 'fifo'),
            })
            result = subprocess.run(
                [str(ROOT / 'collect' / 'run_perf.sh'), 'NOMPI', '1',
                 'cycles', '--', '/bin/true'],
                env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Failed to create perf control FIFO', result.stderr)
            self.assertNotIn('Control file already exists', result.stderr)

    def test_replaced_fifo_is_not_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'fifo'
            env = os.environ.copy()
            env['CE_PERF_CTL_FILE'] = str(target)
            result = subprocess.run(
                ['bash', '-c',
                 'source "$1"; CONTROL_FIFO_ID=; trap cleanup_control_fifo EXIT; '
                 'create_control_fifo; mv "$CE_PERF_CTL_FILE" "$CE_PERF_CTL_FILE.old"; '
                 'printf keep > "$CE_PERF_CTL_FILE"',
                 'bash', str(ROOT / 'collect' / 'perf_common.sh')],
                env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Control FIFO was replaced', result.stderr)
            self.assertEqual(target.read_text(), 'keep')

    def test_application_failure_removes_created_fifo(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            perf = root / 'perf'
            perf.write_text('#!/bin/bash\nexit 0\n')
            perf.chmod(0o755)
            env = os.environ.copy()
            env.update({
                'PATH': directory + os.pathsep + env['PATH'],
                'CE_REGION_MODE': 'TRUE',
                'CE_PERF_CTL_FILE': str(root / 'fifo'),
                'PERF_RECORD_NAME': str(root / 'record'),
                'OMP_NUM_THREADS': '1',
                'SAMPLING_FREQ': '100',
            })
            result = subprocess.run(
                [str(ROOT / 'collect' / 'run_perf.sh'), 'NOMPI', '1',
                 'cycles', '--', '/bin/bash', '-c', 'sleep 0.1; exit 7'],
                env=env, capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertFalse((root / 'fifo').exists())

    def test_created_fifo_removed_after_multiple_events(self):
        for script in ('run_perf.sh', 'run_wrapper.sh'):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                fifo = root / 'control'
                binary = root / 'target'
                binary.symlink_to('/bin/sleep')
                perf = root / 'perf'
                perf.write_text('#!/bin/bash\n[ "$1" != record ] || sleep 0.05\n')
                perf.chmod(0o755)
                env = os.environ.copy()
                env.update({
                    'PATH': directory + os.pathsep + env['PATH'],
                    'CE_REGION_MODE': 'TRUE',
                    'CE_PERF_CTL_FILE': str(fifo),
                    'CE_MPI_MODE': 'FALSE',
                    'BINARY_NAME': str(binary),
                    'KEEP_TMP': 'TRUE',
                    'EXEC_FILE': 'display',
                    'OMP_NUM_THREADS': '1',
                    'PERF_RECORD_NAME': str(root / 'record'),
                    'PERF_REPORT_NAME': str(root / 'report'),
                    'PS_NAME': str(root / 'ps'),
                    'SAMPLING_FREQ': '100',
                })
                result = subprocess.run(
                    [str(ROOT / 'collect' / script), 'NOMPI', '2',
                     'cycles', 'instructions', '--', str(binary), '0.3'],
                    cwd=root, env=env, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertFalse(fifo.exists())


if __name__ == '__main__':
    unittest.main()
