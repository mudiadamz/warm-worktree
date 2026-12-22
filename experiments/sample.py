"""Creates the sample project that the experiments use: a git repository with a
cargo workspace of two members (app -> greet) and a few common crates."""
import os
import subprocess
from pathlib import Path

ROOT_TOML = """[workspace]
members = ["app", "greet"]
resolver = "2"
"""

APP_TOML = """[package]
name = "app"
version = "0.1.0"
edition = "2021"

[dependencies]
greet = { path = "../greet" }
"""

COMMON_CRATES = """serde = { version = "1", features = ["derive"] }
serde_json = "1"
regex = "1"
clap = { version = "4", features = ["derive"] }
"""

GREET_TOML = """[package]
name = "greet"
version = "0.1.0"
edition = "2021"
"""

MAIN_RS = """fn main() {
    println!("hello from {}", greet::name());
}
"""


def greet_source(name, expected=None):
    """The library source: name() returns `name`, its test expects `expected`."""
    return f"""pub fn name() -> &'static str {{
    "{name}"
}}

#[test]
fn name_is_right() {{
    assert_eq!(name(), "{expected or name}");
}}
"""


def cargo_env(target_dir=None):
    """The environment for cargo, without any target dir setting from outside."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("CARGO_TARGET_DIR", "CARGO_BUILD_TARGET_DIR", "CARGO_BUILD_BUILD_DIR")}
    env["CARGO_TERM_COLOR"] = "never"
    if target_dir:
        env["CARGO_TARGET_DIR"] = str(target_dir)
    return env


def git(folder, *args):
    subprocess.run(["git", "-C", str(folder), *args], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cargo(folder, *args, target_dir=None):
    return subprocess.run(["cargo", *args], cwd=folder, env=cargo_env(target_dir),
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace")


def create(folder, crates=True):
    """Creates and commits the sample, with the crates already downloaded."""
    folder = Path(folder)
    for name in ("app/src", "greet/src"):
        (folder / name).mkdir(parents=True)
    (folder / "Cargo.toml").write_text(ROOT_TOML)
    (folder / "app/Cargo.toml").write_text(APP_TOML + (COMMON_CRATES if crates else ""))
    (folder / "app/src/main.rs").write_text(MAIN_RS)
    (folder / "greet/Cargo.toml").write_text(GREET_TOML)
    (folder / "greet/src/lib.rs").write_text(greet_source("main"))
    (folder / ".gitignore").write_text("/target\n")
    for step in (["generate-lockfile"], ["fetch"]):
        result = cargo(folder, *step)
        if result.returncode:
            raise SystemExit(result.stdout)
    git(folder, "init")
    git(folder, "add", "-A")
    git(folder, "commit", "-m", "Sample project")
    return folder
