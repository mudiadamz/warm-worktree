"""What really happens when worktrees share one cargo target directory?

Run: python experiments/shared_target.py
Works in a temporary folder under .work/ and needs about a minute. No file time
is changed by hand, except where the output says so."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import sample

WORK = Path(__file__).resolve().parent.parent / ".work"


def edited_worktree(main, name, expected=None):
    """A plain git worktree in which greet says `name`."""
    folder = main.parent / name
    sample.git(main, "worktree", "add", "-b", name, str(folder))
    (folder / "greet/src/lib.rs").write_text(sample.greet_source(name, expected))
    return folder


def run_app(folder, target=None):
    return sample.cargo(folder, "run", "-q", target_dir=target).stdout.strip()


def stale_binary(work):
    print("[1] Two worktrees, one shared target, run one after the other")
    main = sample.create(work / "main", crates=False)
    one, two = edited_worktree(main, "one"), edited_worktree(main, "two")
    time.sleep(0.1)
    shared = work / "shared"
    for folder in (one, two, one):
        print(f"    cargo run in '{folder.name}': {run_app(folder, shared)}")
    (two / "greet/src/lib.rs").write_text(sample.greet_source("two"))
    print("    now save greet/src/lib.rs in 'two' again, same content")
    for folder in (two, one):
        print(f"    cargo run in '{folder.name}': {run_app(folder, shared)}")


def false_green_test(work):
    print("[2] A failing test in one worktree, a passing one in the other")
    main = sample.create(work / "main", crates=False)
    good = edited_worktree(main, "good")
    broken = edited_worktree(main, "broken", expected="something else")
    time.sleep(0.1)
    for label, target in (("own target", None), ("shared target", work / "shared")):
        for folder in (good, broken):
            code = sample.cargo(folder, "test", "-q", "-p", "greet", target_dir=target).returncode
            print(f"    {label}, cargo test in '{folder.name}': "
                  f"{'ok' if code == 0 else 'FAILED'} (exit {code})")


def seeded_copy(work):
    print("[3] Own target per worktree, copied from main with cp-like tools")
    import shutil
    main = sample.create(work / "main", crates=False)
    old = edited_worktree(main, "old")
    time.sleep(0.1)
    run_app(main)
    new = edited_worktree(main, "new")
    shutil.copytree(main / "target", new / "target")
    print(f"    'new' was checked out after main's build, file times kept: {run_app(new)}")
    shutil.copytree(main / "target", old / "target")
    print(f"    'old' was checked out before main's build, file times kept: {run_app(old)}")
    lost = edited_worktree(main, "lost")
    time.sleep(0.1)
    shutil.copytree(main / "target", lost / "target", copy_function=shutil.copyfile)
    print(f"    'lost' was checked out after main's build, file times lost: {run_app(lost)}")


def build_at_once(folders, targets):
    """Starts one build per folder; returns seconds until each ended, and outputs."""
    started = time.perf_counter()
    jobs = []
    for folder, target in zip(folders, targets):
        log = open(folder.parent / f"{folder.name}.log", "w+", encoding="utf-8")
        jobs.append((subprocess.Popen(["cargo", "build"], cwd=folder, stdout=log, stderr=log,
                                      env=sample.cargo_env(target)), log))
        time.sleep(0.5)
    seconds = [None] * len(jobs)
    while None in seconds:
        for i, (process, _) in enumerate(jobs):
            if seconds[i] is None and process.poll() is not None:
                seconds[i] = time.perf_counter() - started
        time.sleep(0.02)
    outputs = []
    for _, log in jobs:
        log.seek(0)
        outputs.append(log.read())
        log.close()
    return seconds, outputs


def lock(work):
    print("[4] Two builds at once, empty target, with serde, serde_json, regex and clap")
    main = sample.create(work / "main")
    one, two = edited_worktree(main, "one"), edited_worktree(main, "two")
    time.sleep(0.1)
    shared = work / "shared"
    seconds, outputs = build_at_once([one, two], [shared, shared])
    print(f"    shared target: 'one' done after {seconds[0]:.1f}s, 'two' after {seconds[1]:.1f}s")
    print("    everything cargo printed for 'two':")
    for line in outputs[1].splitlines():
        print(f"      | {line.replace(str(work), '<work>')}")
    print(f"    the program that 'two' got: {run_app(two, shared)}")
    seconds, outputs = build_at_once([one, two], [None, None])
    waited = any("Blocking" in text for text in outputs)
    print(f"    own targets: 'one' done after {seconds[0]:.1f}s, 'two' after {seconds[1]:.1f}s, "
          f"waited for a lock: {'yes' if waited else 'no'}")
    print(f"    the program that 'two' got: {run_app(two)}")


if __name__ == "__main__":
    parts = {f.__name__: f for f in (stale_binary, false_green_test, seeded_copy, lock)}
    print(subprocess.run(["cargo", "--version"], capture_output=True, text=True).stdout.strip())
    WORK.mkdir(exist_ok=True)
    for name in sys.argv[1:] or parts:
        with tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as folder:
            parts[name](Path(folder))
