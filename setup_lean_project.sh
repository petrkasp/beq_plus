#!/usr/bin/env bash
# Creates a Lake project with Mathlib v4.28.0 (the ProofNet-Verified toolchain) and builds it.
# Usage: ./setup_lean_project.sh [DIR] [VERSION]   (defaults ~/lean428 and v4.28.0; v4.8.0 for the original ProofNetVerif setting)
# Afterwards pass --lean-project DIR to score.py / run_proofnetverif.py / beq_plus.py.
#
# `lake exe cache get` downloads prebuilt Mathlib in minutes. If the cache servers are unreachable
# (some sandboxes block them), the script falls back to building Mathlib from source (hours).
set -euo pipefail
DIR="${1:-$HOME/lean428}"
VERSION="${2:-v4.28.0}"
mkdir -p "$DIR"
cd "$DIR"
echo "leanprover/lean4:$VERSION" > lean-toolchain
cat > lakefile.lean <<LAKE
import Lake
open Lake DSL

package beqplus

require mathlib from git
  "https://github.com/leanprover-community/mathlib4.git" @ "$VERSION"
LAKE
MATHLIB_NO_CACHE_ON_UPDATE=1 lake update
lake exe cache get || echo "Mathlib cache unavailable, building from source"
lake build Mathlib
