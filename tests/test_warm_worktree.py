"""Tests with real git and real cargo on a tiny project (no crates to download).

Layout of every test: <temp>/main is the repository, <temp>/helper is a path
dependency outside of it. A worktree next to main finds the same helper, so
helper plays the part of a dependency that must not be rebuilt."""
import contextlib
import io
import msvcrt
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "experiments")]

import sample
import warm_worktree

TOOL = ROOT / "warm_worktree.py"
WORK = ROOT / ".work"


@contextlib.contextmanager
def locked(path):
    """Holds a file the way a running cargo (or another program) does."""
    with open(path, "r+b") as file:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


class WarmWorktreeTest(unittest.TestCase):
    def setUp(self):
        WORK.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.main = self.temp / "main"
        self.dest = self.temp / "feature"

    def make_project(self, build=True):
        helper = self.temp / "helper"
        (helper / "src").mkdir(parents=True)
        (helper / "Cargo.toml").write_text(sample.GREET_TOML.replace("greet", "helper"))
        (helper / "src/lib.rs").write_text("")
        sample.create(self.main, crates=False)
        with open(self.main / "app/Cargo.toml", "a") as file:
            file.write('helper = { path = "../../helper" }\n')
        if build:
            self.assertEqual(self.run_app(self.main), "hello from main")
        else:
            self.assertEqual(sample.cargo(self.main, "generate-lockfile").returncode, 0)
        sample.git(self.main, "commit", "-am", "Use helper")

    def add_branch(self, name):
        """A branch with another greet; main's files keep their old mtimes."""
        source = self.main / "greet/src/lib.rs"
        old, stat = source.read_bytes(), source.stat()
        sample.git(self.main, "checkout", "-b", name)
        source.write_text(sample.greet_source(name))
        sample.git(self.main, "commit", "-am", "Other greeting")
        sample.git(self.main, "checkout", "-")
        source.write_bytes(old)
        os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    def run_app(self, folder):
        result = sample.cargo(folder, "run", "-q")
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout.strip()

    def tool(self, *args, cwd=None, **extra_env):
        return subprocess.run([sys.executable, str(TOOL), *map(str, args)],
                              cwd=cwd or self.main, env={**sample.cargo_env(), **extra_env},
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf-8", errors="replace")

    def tool_in_process(self, *args):
        """For tests that replace a part of the tool; returns the exit code."""
        quiet = io.StringIO()
        with contextlib.chdir(self.main), contextlib.redirect_stdout(quiet), \
                contextlib.redirect_stderr(quiet), \
                mock.patch.dict(os.environ, sample.cargo_env(), clear=True):
            return warm_worktree.main([str(arg) for arg in args])

    def assert_refused(self, result, message):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(message, result.stdout)
        self.assertNotIn("Traceback", result.stdout)

    def test_dependency_is_not_rebuilt_but_the_members_are(self):
        self.make_project()
        built = next(self.main.glob("target/debug/deps/libhelper-*.rlib"))
        result = self.tool(self.dest)
        self.assertEqual(result.returncode, 0, result.stdout)
        copied = self.dest / built.relative_to(self.main)
        self.assertEqual(copied.stat().st_mtime_ns, built.stat().st_mtime_ns)
        output = sample.cargo(self.dest, "build").stdout
        self.assertIn("Compiling greet", output)
        self.assertIn("Compiling app", output)
        self.assertNotIn("Compiling helper", output)

    def test_each_worktree_runs_its_own_source(self):
        self.make_project()
        self.add_branch("other")
        result = self.tool(self.dest, "other")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(self.run_app(self.dest), "hello from other")
        self.assertEqual(self.run_app(self.main), "hello from main")
        self.assertEqual(self.run_app(self.dest), "hello from other")

    def test_own_source_wins_even_if_the_copy_loses_the_file_times(self):
        self.make_project()
        self.add_branch("other")
        copytree = shutil.copytree

        def careless_copy(source, dest, **options):
            time.sleep(0.05)
            with mock.patch("shutil.copytree", copytree):  # it calls itself by name
                return copytree(source, dest, copy_function=shutil.copyfile, **options)

        with mock.patch("shutil.copytree", careless_copy):
            self.assertEqual(self.tool_in_process(self.dest, "other"), 0)
        self.assertEqual(self.run_app(self.dest), "hello from other")

    def test_new_branch_and_a_clean_worktree(self):
        self.make_project()
        result = self.tool("-b", "topic", self.dest)
        self.assertEqual(result.returncode, 0, result.stdout)
        status = subprocess.run(["git", "-C", str(self.dest), "status", "--short", "--branch"],
                                capture_output=True, text=True).stdout
        self.assertEqual(status.strip(), "## topic")

    def test_no_target_yet_makes_a_cold_worktree_and_says_so(self):
        self.make_project(build=False)
        result = self.tool(self.dest)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("nothing to copy", result.stdout)
        self.assertTrue((self.dest / "Cargo.toml").exists())
        self.assertFalse((self.dest / "target").exists())

    def test_existing_destination_is_refused_and_untouched(self):
        self.make_project(build=False)
        self.dest.mkdir()
        (self.dest / "keep.txt").write_text("mine")
        self.assert_refused(self.tool(self.dest), "already exists")
        self.assertEqual([p.name for p in self.dest.iterdir()], ["keep.txt"])

    def test_not_a_rust_project(self):
        self.main.mkdir()
        sample.git(self.main, "init")
        sample.git(self.main, "commit", "--allow-empty", "-m", "Empty")
        self.assert_refused(self.tool(self.dest), "Cargo.toml")
        self.assertFalse(self.dest.exists())

    def test_git_refusal_is_passed_on(self):
        self.make_project()
        self.assert_refused(self.tool(self.dest, "no-such-branch"), "no-such-branch")
        self.assertFalse(self.dest.exists())

    def test_shared_target_setting_is_refused(self):
        self.make_project()
        result = self.tool(self.dest, CARGO_TARGET_DIR=str(self.temp / "shared"))
        self.assert_refused(result, "outside")
        self.assertFalse(self.dest.exists())

    def test_separate_build_dir_is_refused(self):
        self.make_project()
        result = self.tool(self.dest, CARGO_BUILD_BUILD_DIR=str(self.temp / "shared"))
        self.assert_refused(result, "build-dir")
        self.assertFalse(self.dest.exists())

    def test_destination_inside_target_is_refused(self):
        self.make_project()
        self.assert_refused(self.tool(self.main / "target/feature"), "inside")
        self.assertFalse((self.main / "target/feature").exists())

    def test_running_build_is_refused(self):
        self.make_project()
        with locked(self.main / "target/debug/.cargo-lock"):
            result = self.tool(self.dest)
        self.assert_refused(result, "build is running")
        self.assertFalse(self.dest.exists())

    def test_cargo_is_locked_out_during_the_copy(self):
        self.make_project()
        seen = []

        def copy(source, dest, **options):
            with self.assertRaises(OSError):
                with locked(self.main / "target/debug/.cargo-lock"):
                    pass
            seen.append(source)
            raise OSError("stop here")

        with mock.patch("shutil.copytree", copy):
            self.assertEqual(self.tool_in_process(self.dest), 1)
        self.assertEqual(len(seen), 1)

    def test_failed_copy_can_not_be_mistaken_for_a_worktree(self):
        self.make_project()
        with locked(next(self.main.glob("target/debug/deps/libhelper-*.rlib"))):
            result = self.tool(self.dest)
        self.assert_refused(result, "copy failed")
        self.assertFalse((self.dest / "target").exists())
        self.assertFalse((self.dest / "Cargo.toml").exists())
        self.assertNotEqual(sample.cargo(self.dest, "build").returncode, 0)
        # The message gives one command that cleans up; it must really work.
        self.assertIn(f'git worktree remove --force "{self.dest}"', result.stdout)
        sample.git(self.main, "worktree", "remove", "--force", str(self.dest))
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
