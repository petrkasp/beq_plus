"""Convert the FATE benchmark (algebra, Lean 4.28) to the ProofNet-Verified row format used by generate.py/score.py.

Source: github.com/frenzymath/FATE, tag/commit in SOURCE.json (MIT), files FATE-{M,H,X}.json. Kept: every problem
whose reference is one theorem over plain Mathlib. Dropped: problems whose reference needs its own definitions
(listed in SOURCE.json), because a model that is not shown those definitions cannot state an equivalent theorem.

    python -m experiments.fate.prepare --fate-dir DIR     # DIR = clone of frenzymath/FATE with submodules
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

DECL = re.compile(r"^(?:theorem|lemma)\s+(\S+)", re.M)
OWN_DEF = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)?(?:noncomputable\s+|local\s+|scoped\s+|private\s+)*"
    r"(def|abbrev|structure|inductive|class|instance|notation|infix\w*|attribute|axiom|macro|syntax)\b", re.M)
OUT = Path(__file__).resolve().parents[2] / "data" / "fate"


def convert(level: str, r: dict) -> tuple[dict | None, str | None]:
    code = r["formal_statement"].replace("\r", "")
    bare = re.sub(r"/-.*?-/", "", code, flags=re.S)
    bare = re.sub(r"--.*", "", bare)
    decls = list(DECL.finditer(bare))
    own = OWN_DEF.findall(bare)
    if own:
        return None, "own definitions: " + ", ".join(sorted(set(own)))
    if len(decls) != 1:
        return None, f"{len(decls)} theorems"
    pre = [l.rstrip() for l in bare[: decls[0].start()].splitlines()]
    # a problem's own namespace only avoids name clashes between files
    pre = [l for l in pre if l.strip() and not re.match(r"(namespace|section|noncomputable section)\b", l)]
    stmt = re.sub(r"^\s*end\b.*$", "", bare[decls[0].start():], flags=re.M).strip()
    stmt = re.sub(r"^lemma\b", "theorem", stmt)
    if not re.search(r":=\s*(by\s*)?sorry\s*$", stmt):
        return None, "does not end in sorry"
    return {
        "name": f"FATE_{level}_{r['id']}",
        "level": level,
        "header": "\n".join(pre),
        "helper": "",
        "informal_stmt": r["informal_statement"].strip(),
        "formal_stmt": stmt,
        "tag": r.get("tag"),
    }, None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fate-dir", type=Path, required=True)
    args = ap.parse_args()
    rows, dropped, commits = [], {}, {}
    for level in "MHX":
        d = args.fate_dir / f"FATE-{level}"
        commits[level] = subprocess.check_output(["git", "-C", str(d), "rev-parse", "HEAD"], text=True).strip()
        for r in json.loads((d / f"FATE-{level}.json").read_text()):
            assert r["version"] == "v4.28.0", r["version"]
            row, why = convert(level, r)
            if row:
                rows.append({"index": len(rows), **row})
            else:
                dropped[f"FATE_{level}_{r['id']}"] = why
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "fate-4.28.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (OUT / "SOURCE.json").write_text(json.dumps(
        {"repo": "https://github.com/frenzymath/FATE-{M,H,X}", "commits": commits, "dropped": dropped}, indent=1) + "\n")
    print(len(rows), {l: sum(r["level"] == l for r in rows) for l in "MHX"}, "dropped", len(dropped))
    print(dropped)


if __name__ == "__main__":
    main()
