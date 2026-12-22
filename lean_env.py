"""Shared Lean environment configuration for BEq+ runs.

Two ways to get a Lean + Mathlib project:

* ``--lean-project DIR``: an existing Lake project that already has Mathlib built
  (e.g. one created with ``setup_lean_project.sh``). Recommended when the Mathlib
  cache servers are not reachable, because the project can be built once and reused.
* otherwise a ``TempRequireProject`` that LeanInteract creates in its cache
  directory for the requested Lean version (this runs ``lake exe cache get``).

Inside a PBS job (``SCRATCHDIR`` set), ``--lean-project`` is first copied to the job's local
scratch from a packed bundle (``stage_lean.sh``), because loading Mathlib over NFS takes 8-30
minutes per Lean start. Without a usable bundle the project is used where it is.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

from filelock import Timeout as LockTimeout
from lean_interact import LeanREPLConfig
from lean_interact.project import LocalProject, TempRequireProject

# Lean 4.28.0 is the version of the ProofNet-Verified snapshot (Mathlib v4.28.0, 8f9d9cf).
DEFAULT_LEAN_VERSION = "v4.28.0"

STAGE_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stage_lean.sh")


def _inside(path: str, root: str) -> bool:
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def stage_project(lean_project: str, timeout: int = 1800) -> tuple[str, str]:
    """Return ``(project_dir, lake)``: a copy of ``lean_project`` on the PBS job's local scratch and the
    ``lake`` of the staged toolchain, or ``(lean_project, "lake")`` when nothing is staged.

    Uses ``stage_lean`` from stage_lean.sh: the first call in a job unpacks the project's bundle
    (``$PBS_O_HOME/lean_bundles/<name>.tar.zst``) to ``$SCRATCHDIR``, later calls reuse that copy.
    The staged ``lake`` finds its own Lean next to it, so this process's PATH stays as it is.
    Does nothing outside PBS jobs, with STAGE_LEAN=0, for a project already on scratch (job scripts
    that stage it themselves also put its toolchain on PATH), and on any problem (missing or stale
    bundle, no space, no zstd): Lean then reads the project where it is, as before.
    """
    scratch = os.environ.get("SCRATCHDIR")
    if (not scratch or os.environ.get("STAGE_LEAN", "1") == "0" or not os.path.isfile(STAGE_SCRIPT)
            or _inside(lean_project, scratch)):
        return lean_project, "lake"
    try:
        return _stage(lean_project, scratch, timeout)
    except Exception as exc:  # staging only saves time: never fail a job because of it
        print(f"stage_lean: {exc!r}; using {lean_project}", file=sys.stderr)
        return lean_project, "lake"


def _stage(lean_project: str, scratch: str, timeout: int) -> tuple[str, str]:
    cmd = ["bash", "-c",
           'unset LEAN_PROJECT; source "$1" && stage_lean "$2" >&2 && printf "%s\\0%s" "${LEAN_PROJECT:-}" "$(command -v lake)"',
           "stage_lean", STAGE_SCRIPT, lean_project]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # also stops zstd/tar, which would keep filling scratch
        except OSError:
            pass
        proc.wait()
        print(f"stage_lean: no copy after {timeout} s; using {lean_project}", file=sys.stderr)
        return lean_project, "lake"
    staged, _, lake = out.partition("\0")
    if (proc.returncode != 0 or not staged or not os.path.isdir(staged)
            or not _inside(lake, scratch) or not os.access(lake, os.X_OK)):
        return lean_project, "lake"  # stage_lean has said why on stderr
    return staged, lake


def _repl_config(max_wait: int = 7200, **kwargs) -> LeanREPLConfig:
    """``LeanREPLConfig(**kwargs)``, waiting for LeanInteract's cache lock for up to ``max_wait`` seconds.

    LeanInteract prepares its REPL checkout under a file lock in its cache directory and gives up after
    300 s. On MetaCentrum that cache is on NFS and shared by all jobs: when three scoring jobs started
    together, two died on this lock (22 Dec 2026).
    """
    deadline = time.monotonic() + max_wait
    while True:
        try:
            return LeanREPLConfig(**kwargs)
        except LockTimeout as exc:
            if time.monotonic() >= deadline:
                raise
            print(f"lean_env: {exc}; trying again", file=sys.stderr, flush=True)


def make_repl_config(
    lean_version: str = DEFAULT_LEAN_VERSION,
    lean_project: str | None = None,
    memory_hard_limit_mb: int | None = None,
    verbose: bool = False,
) -> LeanREPLConfig:
    if not lean_project:
        project = TempRequireProject(lean_version=lean_version, require="mathlib")
        return _repl_config(project=project, memory_hard_limit_mb=memory_hard_limit_mb, verbose=verbose)
    staged, lake = stage_project(lean_project)
    if staged != lean_project:
        try:
            project = LocalProject(directory=staged, lake_path=lake, auto_build=False)
            return _repl_config(project=project, lake_path=lake, memory_hard_limit_mb=memory_hard_limit_mb,
                                verbose=verbose)
        except Exception as exc:
            print(f"stage_lean: Lean setup from {staged} failed ({exc!r}); using {lean_project}", file=sys.stderr)
    project = LocalProject(directory=lean_project, auto_build=False)
    return _repl_config(project=project, memory_hard_limit_mb=memory_hard_limit_mb, verbose=verbose)


def add_lean_args(parser) -> None:
    parser.add_argument("--lean-version", default=DEFAULT_LEAN_VERSION, help="Lean version (default %(default)s)")
    parser.add_argument(
        "--lean-project",
        default=None,
        help="Path to a Lake project with Mathlib already built. Overrides --lean-version.",
    )
    parser.add_argument(
        "--memory-limit-mb",
        type=int,
        default=None,
        help="Hard memory limit per Lean REPL process (MB). The server restarts when it is exceeded.",
    )
