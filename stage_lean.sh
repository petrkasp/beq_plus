#!/usr/bin/env bash
# Stage Lean + Mathlib onto a job's local scratch from one compressed bundle, instead of reading
# them over NFS.
#
# Why (measured 2026-12-14 on Lean 4.28 / Mathlib v4.28.0):
#   * `import Mathlib` opens and maps ~32k files (.olean, .olean.server, .olean.private, .ir; 5.5 GB
#     for Mathlib + 1.9 GB for the Lean core). From cold NFS this took ~400 s per job on MetaCentrum,
#     and again whenever memory pressure evicted the pages; from local disk it takes ~15 s cold, ~6 s warm.
#   * Every Lean REPL start goes through `lake env`, which runs `git rev-parse` and `git diff HEAD` in
#     each of the 9 dependency repos. After a fresh clone the git index is "racily clean", so each
#     `git diff` re-reads ~4,000 Mathlib sources: thousands of NFS round trips per worker (re)start.
#   * The project has ~120k files (48k .hash, 8k .trace, 8k .c, ...): `cp -a` to scratch took 54 min.
#   A bundle holds only what Lean needs at run time (2.8 GB compressed, ~45k files): one sequential
#   NFS read, then ~25 s to unpack. Packing also refreshes the git indexes, which helps jobs that
#   still use the NFS copy.
#
# Pack once on a frontend, and again whenever the project changes (jobs detect a stale bundle):
#   ./stage_lean.sh pack [PROJECT_DIR] [BUNDLE_DIR]    # defaults: $HOME/lean428, $HOME/lean_bundles
#
# In a PBS job, after LEAN_PROJECT, ELAN_HOME/PATH and TMPDIR are set:
#   source "$REPO/stage_lean.sh" && stage_lean
# On success it points LEAN_PROJECT at the staged project and puts the staged toolchain first on PATH
# (no elan needed). If there is no bundle, it is stale, zstd is missing, scratch is too small, or
# unpacking fails, it leaves both unchanged and the job reads the NFS project as before.
# Needs ~9 GB of scratch (request scratch_local >= 12gb). STAGE_LEAN=0 disables it;
# LEAN_BUNDLE_DIR overrides where bundles are looked up (default $PBS_O_HOME/lean_bundles).

# The key ties a bundle to the exact toolchain and dependency revisions of its project.
_stage_lean_key() {
  cat "$1/lean-toolchain" "$1/lake-manifest.json" 2>/dev/null | sha256sum | cut -c1-16
}

_stage_lean_toolchain_dir() {  # "leanprover/lean4:v4.28.0" -> $ELAN_HOME/toolchains/leanprover--lean4---v4.28.0
  local tc
  tc="$(tr -d '[:space:]' < "$1/lean-toolchain")"
  tc="${tc//\//--}"
  echo "${ELAN_HOME:-$HOME/.elan}/toolchains/${tc//:/---}"
}

stage_lean_pack() {
  set -euo pipefail
  local project bdir tcdir name key tmp
  project="$(cd "${1:-$HOME/lean428}" && pwd)"
  bdir="${2:-$HOME/lean_bundles}"
  tcdir="$(_stage_lean_toolchain_dir "$project")"
  [ -x "$tcdir/bin/lean" ] || { echo "pack: toolchain not found at $tcdir (run lake once in $project)" >&2; return 1; }
  [ -d "$project/.lake/packages" ] || { echo "pack: $project has no .lake/packages (run setup_lean_project.sh)" >&2; return 1; }
  command -v zstd >/dev/null || { echo "pack: zstd not found" >&2; return 1; }
  name="$(basename "$project")"
  mkdir -p "$bdir"

  # `lake env` runs `git diff HEAD` in every dependency. Compare only size + whole-second mtime (tar keeps
  # both, so the unpacked copy still matches) and refresh the index so git stops re-reading sources.
  local p
  for p in "$project"/.lake/packages/*/; do
    [ -d "$p/.git" ] || continue
    git -C "$p" config core.checkStat minimal
    git -C "$p" config core.trustctime false
    git -C "$p" update-index -q --refresh >/dev/null 2>&1 || true
  done

  key="$(_stage_lean_key "$project")"
  tmp="$bdir/.$name.tar.zst.tmp.$$"
  echo "pack: $project + $tcdir -> $bdir/$name.tar.zst"
  local t0=$SECONDS
  # Left out (not needed to import or run anything): C sources, .ilean, lake's .hash/.trace files of
  # build outputs, and the toolchain's src/. Kept: package .git dirs, which `lake env` checks (without
  # them it deletes the package and clones it again).
  tar -c \
      --exclude='*/.lake/build/*.c' --exclude='*/.lake/build/*.ilean' \
      --exclude='*/.lake/build/*.hash' --exclude='*/.lake/build/*.trace' \
      --exclude='*.ilean' --exclude="$(basename "$tcdir")/src" \
      --transform="s,^$(basename "$tcdir"),toolchain," --transform="s,^$name,project," \
      -C "$(dirname "$tcdir")" "$(basename "$tcdir")" \
      -C "$(dirname "$project")" "$name" \
    | zstd -q -3 -T4 -o "$tmp"
  local bytes files
  bytes="$(zstd -dc "$tmp" | wc -c)"
  files="$(zstd -dc "$tmp" | tar -t | wc -l)"
  mv -f "$tmp" "$bdir/$name.tar.zst"   # atomic: running jobs never see a half-written bundle
  {
    echo "key=$key"
    echo "bytes=$bytes"
    echo "files=$files"
    echo "toolchain=$(basename "$tcdir")"
    echo "mathlib=$(git -C "$project/.lake/packages/mathlib" rev-parse --short HEAD 2>/dev/null || echo none)"
    echo "packed=$(date -Is) on $(hostname)"
  } > "$bdir/$name.info"
  echo "pack: done in $((SECONDS - t0)) s: $(du -h "$bdir/$name.tar.zst" | cut -f1) compressed, $((bytes / 1000000)) MB / $files entries unpacked"
}

stage_lean() {  # [PROJECT]; on success updates LEAN_PROJECT and PATH
  local project="${1:-${LEAN_PROJECT:-}}"
  if [ "${STAGE_LEAN:-1}" = 0 ]; then echo "stage_lean: off (STAGE_LEAN=0); using $project"; return 0; fi
  [ -n "$project" ] || { echo "stage_lean: no project given; nothing staged"; return 0; }
  local bdir="${LEAN_BUNDLE_DIR:-${PBS_O_HOME:-$HOME}/lean_bundles}"
  local name bundle info
  name="$(basename "$project")"
  bundle="$bdir/$name.tar.zst"; info="$bdir/$name.info"
  if [ ! -s "$bundle" ] || [ ! -s "$info" ]; then
    echo "stage_lean: no bundle at $bundle; using $project over NFS (create it: stage_lean.sh pack $project)"
    return 0
  fi
  if [ "$(_stage_lean_key "$project")" != "$(sed -n 's/^key=//p' "$info")" ]; then
    echo "stage_lean: $bundle is stale (project changed since packing); using $project over NFS. Re-pack it."
    return 0
  fi
  if ! command -v zstd >/dev/null 2>&1; then echo "stage_lean: zstd not found; using $project over NFS"; return 0; fi
  local base="${SCRATCHDIR:-${TMPDIR:-/tmp}}" need avail
  need="$(sed -n 's/^bytes=//p' "$info")"
  avail="$(df -PB1 "$base" 2>/dev/null | awk 'NR==2 {print $4}')"
  if [ -n "$need" ] && [ -n "$avail" ] && [ "$avail" -lt $((need + 1000000000)) ]; then
    echo "stage_lean: scratch has $((avail / 1000000)) MB free, needs $((need / 1000000 + 1000)) MB; using $project over NFS"
    return 0
  fi
  local dest="$base/lean_stage" t0=$SECONDS
  rm -rf "$dest" && mkdir -p "$dest"
  if zstd -dc "$bundle" | tar -x -C "$dest" && [ -x "$dest/toolchain/bin/lake" ]; then
    LEAN_PROJECT="$dest/project"
    export LEAN_PROJECT
    export PATH="$dest/toolchain/bin:$PATH"
    echo "stage_lean: unpacked $bundle to $dest in $((SECONDS - t0)) s"
  else
    echo "stage_lean: unpacking failed after $((SECONDS - t0)) s; using $project over NFS"
    rm -rf "$dest"
  fi
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  case "${1:-}" in
    pack) shift; stage_lean_pack "$@" ;;
    *) echo "usage: $0 pack [PROJECT_DIR] [BUNDLE_DIR]   (in jobs: source $0 && stage_lean)" >&2; exit 2 ;;
  esac
fi
