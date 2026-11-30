"""bin/wiki/doctor: environment self-check without Python on Linux, macOS and Windows.

Each test runs the doctor with PATH limited to a directory of stub tools, so the
result depends only on the stubs. On Windows the doctor.cmd variant runs under cmd.
Assertions use ASCII tokens (status labels, names, versions) so they do not depend
on the console code page.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BIN_DIR = PROJECT_ROOT / 'bin' / 'wiki'
WINDOWS = os.name == 'nt'


class DoctorTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.stubs = base / 'stubs'
        self.work = base / 'project'
        self.stubs.mkdir()
        self.work.mkdir()

    def stub(self, name, posix_body, windows_body):
        if WINDOWS:
            path = self.stubs / f'{name}.cmd'
            path.write_bytes(('@echo off\r\n' + windows_body.replace('\n', '\r\n')).encode())
        else:
            path = self.stubs / name
            path.write_text('#!/bin/sh\n' + posix_body, encoding='utf-8')
            path.chmod(0o755)
        return path

    def tool(self, name, version_line):
        self.stub(name, f'echo "{version_line}"\n', f'echo {version_line}\n')

    def broken_tool(self, name):
        self.stub(name, 'exit 1\n', 'exit /b 1\n')

    def real_python(self, name, *, drop_first=False):
        executable = sys.executable
        if WINDOWS:
            arguments = '%2 %3' if drop_first else '%*'
            self.stub(name, '', f'"{executable}" {arguments}\n')
        else:
            self.stub(name, f'exec "{executable}" "$@"\n', '')

    def fake_python(self, name, probe_output):
        self.stub(name, f'printf "%s" "{probe_output}"\n', f'echo {probe_output}\n')

    def run_doctor(self, *arguments, hold_stdin=False):
        """hold_stdin keeps an open, never-written pipe: a tool reading it would hang."""
        if not hold_stdin:
            return self._run_doctor(arguments, subprocess.DEVNULL)
        reader, writer = os.pipe()
        try:
            return self._run_doctor(arguments, reader)
        finally:
            os.close(reader)
            os.close(writer)

    def _run_doctor(self, arguments, stdin):
        if WINDOWS:
            system = os.environ.get('SystemRoot', r'C:\Windows')
            env = {'PATH': f'{self.stubs};{system}\\System32', 'SystemRoot': system,
                   'PATHEXT': '.COM;.EXE;.BAT;.CMD', 'COMSPEC': os.environ['COMSPEC']}
            command = [os.environ['COMSPEC'], '/d', '/c', str(BIN_DIR / 'doctor.cmd'), *arguments]
        else:
            env = {'PATH': str(self.stubs)}
            command = ['/bin/sh', str(BIN_DIR / 'doctor'), *arguments]
        result = subprocess.run(command, cwd=self.work, env=env, stdin=stdin,
                                capture_output=True, timeout=30)
        result.stdout = result.stdout.decode('utf-8', 'replace')
        result.stderr = result.stderr.decode('utf-8', 'replace')
        return result

    def lines(self, result, label):
        return [line for line in result.stdout.splitlines() if line.startswith(label)]

    def assertLine(self, result, label, *tokens):
        matching = [line for line in self.lines(result, label) if all(t in line for t in tokens)]
        self.assertTrue(matching, f'no "{label}" line with {tokens}:\n{result.stdout}{result.stderr}')

    def python_name(self):
        return 'py' if WINDOWS else 'python3'

    def good_python(self):
        if WINDOWS:
            self.real_python('py', drop_first=True)
        else:
            self.real_python('python3')


class DoctorReadyTest(DoctorTestCase):
    def test_python_and_gh_are_ready(self):
        self.good_python()
        self.tool('gh', 'gh version 2.62.0 (2024-11-14)')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        version = '.'.join(map(str, sys.version_info[:3]))
        self.assertLine(result, 'ok', self.python_name(), version)
        self.assertLine(result, 'ok', 'gh', '2.62.0')
        self.assertLine(result, 'skip', 'glab')
        self.assertEqual(self.lines(result, 'error'), [])

    def test_glab_alone_is_enough(self):
        self.good_python()
        self.tool('glab', 'glab 1.48.0 (2024-11-01)')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLine(result, 'ok', 'glab', '1.48.0')
        self.assertLine(result, 'skip', 'gh')

    def test_writes_nothing_and_does_not_read_stdin(self):
        self.good_python()
        self.stub('gh', 'read line\necho "gh version 1.0.0"\n',
                  'set /p line=\necho gh version 1.0.0\nexit /b 0\n')

        result = self.run_doctor(hold_stdin=True)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_help_and_unknown_argument(self):
        help_result = self.run_doctor('--help')
        self.assertEqual(help_result.returncode, 0, help_result.stdout + help_result.stderr)
        self.assertIn('gh', help_result.stdout)

        unknown = self.run_doctor('--json')
        self.assertEqual(unknown.returncode, 2, unknown.stdout + unknown.stderr)


class DoctorForgeTest(DoctorTestCase):
    def test_no_forge_client_is_an_error(self):
        self.good_python()

        result = self.run_doctor()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertLine(result, 'error', 'gh', 'glab')

    def test_broken_client_does_not_count(self):
        self.good_python()
        self.broken_tool('gh')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertLine(result, 'warn', 'gh', '--version')
        self.assertLine(result, 'error', 'gh', 'glab')

    def test_broken_gh_with_working_glab_is_ready(self):
        self.good_python()
        self.broken_tool('gh')
        self.tool('glab', 'glab 1.48.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLine(result, 'warn', 'gh')
        self.assertLine(result, 'ok', 'glab')


class DoctorPythonTest(DoctorTestCase):
    def test_missing_python_is_an_error(self):
        self.tool('gh', 'gh version 2.62.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertLine(result, 'error', 'Python', '3.10')
        self.assertLine(result, 'ok', 'gh')

    def test_old_python_is_an_error(self):
        self.fake_python('python3' if not WINDOWS else 'python', '3.8.10 old')
        self.tool('gh', 'gh version 2.62.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertLine(result, 'error', '3.8.10', '3.10')

    def test_unusable_python_is_an_error(self):
        self.broken_tool('python3' if not WINDOWS else 'python')
        self.tool('gh', 'gh version 2.62.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertLine(result, 'error', 'Python')

    @unittest.skipIf(WINDOWS, 'shebang python3 matters only on POSIX')
    def test_python_without_python3_is_a_warning(self):
        self.real_python('python')
        self.tool('gh', 'gh version 2.62.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLine(result, 'warn', 'python3', 'python bin/wiki/')

    @unittest.skipUnless(WINDOWS, 'py launcher and Store alias exist only on Windows')
    def test_windows_falls_back_from_unusable_py_to_python(self):
        self.broken_tool('py')
        self.real_python('python')
        self.tool('gh', 'gh version 2.62.0')

        result = self.run_doctor()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLine(result, 'ok', 'python')


if __name__ == '__main__':
    unittest.main()
