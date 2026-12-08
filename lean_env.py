"""Shared Lean environment configuration for BEq+ runs.

Two ways to get a Lean + Mathlib project:

* ``--lean-project DIR``: an existing Lake project that already has Mathlib built
  (e.g. one created with ``setup_lean_project.sh``). Recommended when the Mathlib
  cache servers are not reachable, because the project can be built once and reused.
* otherwise a ``TempRequireProject`` that LeanInteract creates in its cache
  directory for the requested Lean version (this runs ``lake exe cache get``).
"""

from __future__ import annotations

from lean_interact import LeanREPLConfig
from lean_interact.project import LocalProject, TempRequireProject

# Lean 4.28.0 is the version of the ProofNet-Verified snapshot (Mathlib v4.28.0, 8f9d9cf).
DEFAULT_LEAN_VERSION = "v4.28.0"


def make_repl_config(
    lean_version: str = DEFAULT_LEAN_VERSION,
    lean_project: str | None = None,
    memory_hard_limit_mb: int | None = None,
    verbose: bool = False,
) -> LeanREPLConfig:
    if lean_project:
        project = LocalProject(directory=lean_project, auto_build=False)
    else:
        project = TempRequireProject(lean_version=lean_version, require="mathlib")
    return LeanREPLConfig(project=project, memory_hard_limit_mb=memory_hard_limit_mb, verbose=verbose)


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
