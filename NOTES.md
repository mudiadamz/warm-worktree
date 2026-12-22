# NOTES

## Status

v0.1.0, 2026-12-22. Works, tested on Windows 11 with cargo 1.97.1 and Python 3.13.6 only.

## Done

- Experiments first (`experiments/shared_target.py`): shared target dir, two builds at once, hand-copied target dirs.
- `warm_worktree.py`: worktree without files, copy `target/` under cargo's own lock, write the sources last.
- Refuses: existing destination, no cargo project, running build, target dir outside the repository, separate build-dir, destination inside `target/`.
- 14 unittest tests with real git and cargo. The tests were written before the tool; two checks were added after it (see the mistake).
- Checked that the tests bite: broken versions of the tool (no lock, no `.partial` name, sources first, file times lost) each fail at least one test.
- `experiments/bench.py` for the numbers in the README, `docs/demo.txt` with captured output.

## Left

- Linux and macOS: needs `fcntl` instead of `msvcrt`, and a real test run there. Refused for now.
- Python older than 3.13: not tried.
- Run the `post-checkout` hook.
- Big projects: `target/` was only 182 MB here. Copying many GB may need another way (block cloning on ReFS, copying dependencies only).

## Learned

- Sharing `CARGO_TARGET_DIR` between worktrees went wrong without any trick: edit both, build one, run the other. No warning, exit 0. `cargo test` reported a failing test as passed.
- Both worktrees got the same fingerprint folder (`greet-<hash>`) for the same member, so only file times decide what is "fresh".
- The lock is not the problem: a second build waits politely and then uses the first worktree's output.
- A shared build-dir with separate target dirs has the same problem.
- Copying `target/` is not safe by itself. With sources older than the build, or with lost file times, the copy also ran main's code.
- `.cargo-lock` in the profile folder is held during the whole build, and `msvcrt.locking` sees it and can hold it.

## Hardest decision

What to do first: write the sources or copy `target/`. A plain `git worktree add` followed by a copy is shorter and runs the `post-checkout` hook, but then a correct binary depends on the copy keeping every file time. Writing the sources last is right even if the times are lost, and a failed copy leaves a folder without `Cargo.toml` that nobody can mistake for a working one. The price: two git steps, and no `post-checkout` hook.

## The mistake

The first version also copied cargo's lock files, which the tool itself was holding. It worked only because Python 3.13 copies through a Windows call that does not read the locked bytes; a copy that reads the file fails. All 13 tests were green. It showed up only when I broke the tool on purpose, one protection at a time, and a broken version failed for the wrong reason. Lock files are now skipped, and there are two more checks: file times survive the copy, and the right source wins even when they do not.
