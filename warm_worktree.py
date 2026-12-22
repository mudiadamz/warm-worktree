#!/usr/bin/env python3
"""Create a git worktree of a Rust project that already has a warm target/.

Usage (run it inside the worktree whose target/ you want to reuse):
    python warm_worktree.py [-b NEW_BRANCH] PATH [COMMIT_ISH]

The new worktree gets its own copy of target/, so dependencies are not rebuilt
and no two worktrees ever share build output. The order of the steps matters:
cargo trusts file times, so target/ is copied first (with its old times) and the
source files are written last. Every source file is then newer than the copied
output, and cargo rebuilds the workspace members from the new worktree's source.

This tool never deletes anything. Tested on Windows only.
"""
import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


class Refused(Exception):
    """The worktree can not be made; the message says why."""


def run(*command):
    """Runs a command and returns its output, or raises Refused with its error."""
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise Refused(result.stderr.strip() or f"{command[0]} failed")
    return result.stdout


def find_target():
    """Returns (root of this worktree, its target directory)."""
    root = Path(run("git", "rev-parse", "--show-toplevel").strip()).resolve()
    metadata = json.loads(run("cargo", "metadata", "--no-deps", "--format-version", "1"))
    target = Path(metadata["target_directory"]).resolve()
    if root not in target.parents:
        raise Refused(f"cargo is set to use {target}, outside {root}. Every worktree would "
                      "share it and could run another worktree's code. Remove that setting "
                      "(CARGO_TARGET_DIR or build.target-dir) first.")
    if Path(metadata.get("build_directory") or target).resolve() != target:
        raise Refused("a separate build-dir (CARGO_BUILD_BUILD_DIR or build.build-dir) "
                      "is not supported.")
    return root, target


@contextlib.contextmanager
def cargo_locked_out(target):
    """Holds cargo's own lock files, so no build changes target/ during the copy."""
    import msvcrt
    with contextlib.ExitStack() as files:
        for lock in [*target.glob("*/.cargo-lock"), *target.glob("*/*/.cargo-lock")]:
            file = files.enter_context(open(lock, "r+b"))
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise Refused(f"a build is running in {target}; try again when it is done.")
        yield


def create(dest, commit_ish=None, new_branch=None):
    """Makes the worktree. Returns seconds spent on the copy, None if there was none."""
    dest = Path(dest).resolve()
    if dest.exists():
        raise Refused(f"{dest} already exists.")
    root, target = find_target()
    if target in dest.parents:
        raise Refused(f"{dest} is inside {target}.")

    add = ["git", "worktree", "add", "--no-checkout"]
    add += ["-b", new_branch] if new_branch else []
    add += [str(dest)] + ([commit_ish] if commit_ish else [])

    if not target.exists():
        run(*add)
        run("git", "-C", str(dest), "reset", "--hard")
        return None

    with cargo_locked_out(target):
        run(*add)
        try:
            started = time.perf_counter()
            new_target = dest / target.relative_to(root)
            partial = new_target.with_name(new_target.name + ".partial")
            # copytree keeps the file times. The lock files are skipped: they are
            # locked by us, and cargo makes new ones.
            shutil.copytree(target, partial, ignore=shutil.ignore_patterns(".cargo*lock"))
            os.rename(partial, new_target)
            seconds = time.perf_counter() - started
            run("git", "-C", str(dest), "reset", "--hard")  # sources last, see the top
        except (OSError, Refused) as error:
            raise Refused(f"copy failed: {error}\n{dest} is incomplete, do not use it. "
                          f'To remove it: git worktree remove --force "{dest}"')
    return seconds


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Create a git worktree of a Rust project with a warm target/.")
    parser.add_argument("path", help="where the new worktree goes")
    parser.add_argument("commit_ish", nargs="?", help="branch or commit, as in git worktree add")
    parser.add_argument("-b", dest="new_branch", help="create this new branch")
    args = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("only Windows is supported for now")
    try:
        seconds = create(args.path, args.commit_ish, args.new_branch)
    except Refused as error:
        print(f"warm-worktree: {error}", file=sys.stderr)
        return 1
    if seconds is None:
        print(f"{args.path}: ready, but cold: no target/ here yet, so nothing to copy.")
    else:
        print(f"{args.path}: ready, target/ copied in {seconds:.1f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
