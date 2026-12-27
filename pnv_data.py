"""Loaders for ProofNet-Verified (Lean 4.28) and the two older reference sets of the same 367 problems."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "proofnet_verified")

# Reference sets that a prediction can be scored against.
#   pnv            ProofNet-Verified 4.28 (the corrected ground truth; headline metric)
#   proofnet       original ProofNet statements, ported to Lean 4.28 by the ProofNet-Verified authors
#   proofnet_sharp ProofNet# statements (written for Lean 4.7-4.16; only those that typecheck on 4.28 are scored)
REFERENCE_SETS = ("pnv", "proofnet", "proofnet_sharp")


@dataclass(frozen=True)
class Problem:
    index: int
    name: str
    header: str
    helper: str
    informal_stmt: str
    formal_stmt: str  # ProofNet-Verified reference
    references: dict[str, str]  # reference set -> formal statement
    ref_headers: dict[str, str]  # reference set -> header (imports, opens, helper defs) the reference is written for
    audit: dict[str, dict]  # reference set -> audit row (faithfulness labels), for proofnet / proofnet_sharp

    @property
    def src_header(self) -> str:
        """ProofNet-Verified header + helper definitions; predictions are generated against this context."""
        return self.ref_headers["pnv"]


def _read_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _join_header(header: str, helper: str | None) -> str:
    if helper and helper.strip():
        return header.rstrip() + "\n\n" + helper.strip()
    return header.rstrip()


def _sharp_key(sharp_id: str) -> str:
    return re.sub(r"[|\-]", "_", sharp_id)


def split_by_original(problems: dict[str, "Problem"] | None = None) -> dict[str, set[str]]:
    """Problem names by whether their original ProofNet reference was faithful (the audit's label).

    Kimina-Autoformalizer was trained on ProofNet and copies its original statements word for word, so its
    level is inflated where the original was faithful and deflated where it was flawed: report both parts.
    """
    problems = problems or load_problems()
    ok = {k for k, p in problems.items() if p.audit["proofnet"]["q2_faithfulness"] == "faithful"}
    return {"faithful original": ok, "flawed original": set(problems) - ok}


def load_problems(data_dir: str = DATA_DIR) -> dict[str, Problem]:
    """Returns the 367 ProofNet-Verified problems keyed by `name` (e.g. "Artin_exercise_2_2_9")."""
    pnv = _read_jsonl(os.path.join(data_dir, "proofnet-verified-4.28.jsonl"))
    original = {r["name"]: r for r in _read_jsonl(os.path.join(data_dir, "proofnet-original-4.28.jsonl"))}
    sharp = {_sharp_key(r["id"]): r for r in _read_jsonl(os.path.join(data_dir, "proofnet-sharp.jsonl"))}
    audits = {
        "proofnet": {r["file"]: r for r in _read_jsonl(os.path.join(data_dir, "audit-proofnet.jsonl"))},
        "proofnet_sharp": {r["file"]: r for r in _read_jsonl(os.path.join(data_dir, "audit-proofnet-sharp.jsonl"))},
    }

    problems = {}
    for r in pnv:
        name = r["name"]
        # BEq+ needs both statements in one Lean context. Each reference set is checked in its own header
        # (its own `open`s and helper definitions); the prediction must also typecheck there.
        refs = {"pnv": r["formal_stmt"]}
        headers = {"pnv": _join_header(r["header"], r.get("helper"))}
        if name in original:
            refs["proofnet"] = original[name]["formal_stmt"]
            headers["proofnet"] = _join_header(original[name]["header"], original[name].get("helper"))
        if name in sharp:
            refs["proofnet_sharp"] = sharp[name]["lean4_formalization"]
            headers["proofnet_sharp"] = sharp[name]["lean4_src_header"].rstrip()
        file = f"proofnet-{r['index']}.lean"
        problems[name] = Problem(
            index=r["index"],
            name=name,
            header=r["header"],
            helper=r.get("helper") or "",
            informal_stmt=r["informal_stmt"],
            formal_stmt=r["formal_stmt"],
            references=refs,
            ref_headers=headers,
            audit={k: v[file] for k, v in audits.items() if file in v},
        )
    return problems


FATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "fate")


def load_fate(data_dir: str = FATE_DIR) -> dict[str, Problem]:
    """The 309 FATE problems (algebra, Lean 4.28; experiments/fate) in the same form, keyed e.g. "FATE_M_35".

    FATE has one reference per problem. It sits under the key "pnv", which score.py reads as *the* reference."""
    problems = {}
    for r in _read_jsonl(os.path.join(data_dir, "fate-4.28.jsonl")):
        problems[r["name"]] = Problem(
            index=r["index"], name=r["name"], header=r["header"], helper=r["helper"],
            informal_stmt=r["informal_stmt"], formal_stmt=r["formal_stmt"],
            references={"pnv": r["formal_stmt"]}, ref_headers={"pnv": _join_header(r["header"], r["helper"])}, audit={},
        )
    return problems


def fate_clean(data_dir: str = FATE_DIR) -> set[str]:
    """The 220 FATE problems to report: no text match with ProofNet, NuminaMath-LEAN, Herald or FormalVerse
    (overlap.json), and a reference that says what the informal statement says (audit/audit.json)."""
    with open(os.path.join(data_dir, "overlap.json"), encoding="utf-8") as f:
        matched = json.load(f)["matched"]
    with open(os.path.join(data_dir, "audit", "audit.json"), encoding="utf-8") as f:
        audit = json.load(f)
    return set(load_fate(data_dir)) - set(matched) - set(audit["wrong"]) - set(audit["doubtful"])


if __name__ == "__main__":
    probs = load_problems()
    print(len(probs), "problems")
    for k in REFERENCE_SETS:
        print(k, sum(k in p.references for p in probs.values()))
