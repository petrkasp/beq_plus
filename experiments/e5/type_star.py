"""How much of a model's BEq+ failures is only `Type` instead of `Type*`?

`theorem t {X : Type} ...` speaks about types in the lowest universe, the references about `Type*`. Strict
BEq+ can't prove the general statement from the special one, so a statement that is the reference word for
word except for `Type` fails. General models write `Type`; fine-tuned ones learn `Type*` from Mathlib.

  python -m experiments.e5.type_star --out type_star.jsonl <scored files>      # rows to score again
  python score.py --predictions type_star.jsonl --out type_star.scored.jsonl --lean-project ~/lean428
then `experiments.e5.why --type-star type_star.scored.jsonl`.
Writes each distinct (problem, statement) once: typechecked, not BEq+, with `Type` replaced by `Type*`.
"""

from __future__ import annotations

import argparse
import json
import re

from experiments.e2.aggregate import is_flagged, load_rows

TYPE_RE = re.compile(r"\bType(?: (?:u|v|w|u_\d|_))?(?=\s*[)}\],])")


def generalize(statement: str) -> str:
    return TYPE_RE.sub("Type*", statement)


def key(problem_id: str, statement: str) -> tuple[str, str]:
    return problem_id, re.sub(r"\s+", " ", statement)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scored", nargs="+")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    seen = set()
    with open(args.out, "w") as f:
        for r in load_rows(args.scored):
            if is_flagged(r) or not r["typecheck"] or r["beq_plus"]:
                continue
            new = generalize(r["prediction"])
            if new == r["prediction"] or key(r["id"], new) in seen:
                continue
            seen.add(key(r["id"], new))
            f.write(json.dumps({**{k: r.get(k) for k in ("id", "model", "seed", "sample_idx", "model_opens", "n_aux_decls")},
                                "prediction": new}, ensure_ascii=False) + "\n")
    print(len(seen), "statements")


if __name__ == "__main__":
    main()
