"""Checks lean_env.stage_project (stage_lean.sh) without Lean, on a tiny fake project and bundle.

    python tests/test_stage_lean.py        (or: python -m pytest tests/test_stage_lean.py)

Needs bash, tar and zstd; skipped without zstd.
"""

import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import lean_env  # noqa: E402


def make_bundle(root: str) -> tuple[str, str]:
    """A project 'proj' plus its bundle in root/bundles, keyed like stage_lean_pack keys it."""
    proj = os.path.join(root, "proj")
    os.makedirs(proj)
    with open(os.path.join(proj, "lean-toolchain"), "w") as f:
        f.write("leanprover/lean4:v4.28.0\n")
    with open(os.path.join(proj, "lake-manifest.json"), "w") as f:
        f.write('{"packages": []}\n')
    src = os.path.join(root, "src")
    os.makedirs(os.path.join(src, "toolchain", "bin"))
    lake = os.path.join(src, "toolchain", "bin", "lake")
    with open(lake, "w") as f:
        f.write("#!/bin/sh\necho fake lake\n")
    os.chmod(lake, 0o755)
    shutil.copytree(proj, os.path.join(src, "project"))
    bundles = os.path.join(root, "bundles")
    os.makedirs(bundles)
    subprocess.run(f'tar -c -C "{src}" toolchain project | zstd -q -o "{bundles}/proj.tar.zst"', shell=True, check=True)
    key = subprocess.run(["bash", "-c", 'source "$1" && _stage_lean_key "$2"', "t", lean_env.STAGE_SCRIPT, proj],
                         capture_output=True, text=True, check=True).stdout.strip()
    with open(os.path.join(bundles, "proj.info"), "w") as f:
        f.write(f"key={key}\nbytes=10000\nfiles=5\n")
    return proj, bundles


def run(proj: str, **env) -> tuple[str, str]:
    """stage_project in a fresh process, with only the given PBS-like variables set."""
    clean = {k: v for k, v in os.environ.items() if k not in ("SCRATCHDIR", "STAGE_LEAN", "LEAN_BUNDLE_DIR", "LEAN_PROJECT")}
    clean.update(env)
    code = ("import os, sys; sys.path.insert(0, sys.argv[2]); import lean_env; path = os.environ['PATH']; "
            "print(*lean_env.stage_project(sys.argv[1]), sep='\\n'); assert os.environ['PATH'] == path")
    out = subprocess.run([sys.executable, "-c", code, proj, os.path.dirname(lean_env.STAGE_SCRIPT)],
                         env=clean, capture_output=True, text=True, check=True).stdout.split("\n")
    return out[0], out[1]


def test_stage_project():
    if not shutil.which("zstd"):
        print("skipped: no zstd")
        return
    with tempfile.TemporaryDirectory() as root:
        proj, bundles = make_bundle(root)
        scratch = os.path.join(root, "scratch")
        os.makedirs(scratch)
        env = {"SCRATCHDIR": scratch, "LEAN_BUNDLE_DIR": bundles}

        staged, lake = run(proj, **env)
        assert staged.startswith(scratch + "/lean_stage_") and staged.endswith("/project"), staged
        assert os.path.isfile(os.path.join(staged, "lean-toolchain"))
        assert lake == os.path.join(os.path.dirname(staged), "toolchain", "bin", "lake"), lake
        assert run(proj, **env) == (staged, lake)  # second call reuses the copy
        assert run(staged, **env) == (staged, "lake")  # a project already on scratch is left alone

        assert run(proj, LEAN_BUNDLE_DIR=bundles)[0] == proj  # not in a PBS job
        assert run(proj, STAGE_LEAN="0", **env)[0] == proj
        assert run(proj, SCRATCHDIR=scratch, LEAN_BUNDLE_DIR=os.path.join(root, "none"))[0] == proj

        with open(os.path.join(proj, "lake-manifest.json"), "a") as f:
            f.write(" ")  # project changed since packing: the bundle is stale
        assert run(proj, **env)[0] == proj


if __name__ == "__main__":
    test_stage_project()
    print("ok")
