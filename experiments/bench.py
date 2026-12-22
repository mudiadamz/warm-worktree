"""Times "I want a new worktree" until `cargo build` in it is done, three ways.

Run: python experiments/bench.py
Needs about a minute; close other heavy programs first. Works in a temporary
folder under .work/. Crates are downloaded before the clock starts."""
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import sample

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".work"
ROUNDS = {"clean": 3, "shared": 5, "warm": 5}


def new_worktree(kind, main, dest, shared):
    """Makes one worktree and builds it; returns (seconds in total, in the build)."""
    started = time.perf_counter()
    if kind == "warm":
        subprocess.run([sys.executable, str(ROOT / "warm_worktree.py"), str(dest)], cwd=main,
                       env=sample.cargo_env(), check=True, stdout=subprocess.DEVNULL)
    else:
        sample.git(main, "worktree", "add", str(dest))
    created = time.perf_counter()
    result = sample.cargo(dest, "build", target_dir=shared if kind == "shared" else None)
    ended = time.perf_counter()
    compiled = result.stdout.count("Compiling")
    if result.returncode or (compiled == 2) != (kind != "clean"):
        raise SystemExit(f"unexpected build of {dest.name}:\n{result.stdout}")
    return ended - started, ended - created


def main():
    print(subprocess.run(["cargo", "--version"], capture_output=True, text=True).stdout.strip())
    print(f"Windows {platform.version()}, {platform.processor()}, Python {platform.python_version()}")
    WORK.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as folder:
        work = Path(folder)
        project, shared = sample.create(work / "main"), work / "shared"
        warmups = [threading.Thread(target=sample.cargo, args=(project, "build"),
                                    kwargs={"target_dir": target}) for target in (None, shared)]
        for thread in warmups:
            thread.start()
        for thread in warmups:
            thread.join()
        files = [f for f in (project / "target").rglob("*") if f.is_file()]
        size = sum(f.stat().st_size for f in files) / 1e6
        print(f"main's target/: {len(files)} files, {size:.0f} MB")
        times = {kind: [] for kind in ROUNDS}
        for i in range(max(ROUNDS.values())):
            for kind, rounds in ROUNDS.items():
                if i < rounds:
                    times[kind].append(new_worktree(kind, project, work / f"{kind}{i}", shared))
        for kind, pairs in times.items():
            totals = [total for total, _ in pairs]
            print(f"{kind:7} median {statistics.median(totals):5.2f}s  "
                  f"(build alone {statistics.median(b for _, b in pairs):5.2f}s)  all: "
                  + " ".join(f"{total:.2f}" for total in totals))


if __name__ == "__main__":
    main()
