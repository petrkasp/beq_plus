"""E1 step 3: how much do reference errors change the verdict on stored predictions?

Joins the scored distinct predictions (score.py output on unique.jsonl, any number of shards) back onto
predictions.jsonl and writes `summary.md` and `flips.jsonl`.

Three verdicts per sample, all BEq+ on Lean 4.28, each in its reference's own header:
    pnv       against ProofNet-Verified (corrected reference; the E1/E2 headline)
    proofnet  against the original ProofNet statement (ported to 4.28 by the ProofNet-Verified authors)
    sharp     against ProofNet# (only problems where the ProofNet# statement still typechecks on 4.28)
plus the stored verdict of the original run (`old_beq_plus`: BEq+ on Lean 4.8.0 against ProofNet).

Tables
    1. Scores per system and reference set (TC@1, BEq+@1, BEq+@k), on the problems where all three
       references typecheck, so the columns are comparable. The stored 4.8.0 score is shown next to them.
    2. Reference effect, per sample: 2x2 of (verdict vs ProofNet, verdict vs ProofNet-Verified), split by
       the ProofNet-Verified audit label of the original reference (faithful or not). "Penalized" = correct
       by the verified reference but wrong by the original one; "rewarded" = the reverse.
    3. Paired per-problem comparison of BEq+@k under the two references (sign-flip test, bootstrap CI).
    4. Toolchain drift: stored 4.8.0 verdict vs the same reference set rescored on 4.28 (ProofNet).
    5. Controls: the references scored against each other (ref-pnv against pnv must be 100%).

Samples are never counted as wrong because Lean timed out: a verdict that score.py flagged (timeouts, harness
crashes) is left out of that metric and counted in the `flagged` columns; re-run score.py to resolve them.
Samples whose distinct prediction has not been scored yet are counted as `unscored` and left out too.

Example:
    python -m experiments.e1.analyze --predictions results/e1/predictions.jsonl \
        --scored 'results/e1/scored/*.jsonl' --out results/e1
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
from collections import Counter, defaultdict

import numpy as np

from experiments.e2.aggregate import bootstrap_ci, holm, pass_at_k, sign_flip_test
from pnv_data import load_problems

REFS = ("pnv", "proofnet", "proofnet_sharp")
REF_LABEL = {"pnv": "ProofNet-Verified", "proofnet": "ProofNet", "proofnet_sharp": "ProofNet#"}
CONTROL_PREFIX = "ref-"
# Errors of the ProofNet-Verified typecheck/BEq+ that come from the infrastructure, not from the prediction.
PNV_INFRA = ("typecheck_timeout", "beq_timeout", "lean_error", "harness_exception")


def _decl_kind(statement: str) -> str:
    """Why a reference may not be scorable: BEq+ needs a `theorem` (a Prop); ProofNet has `instance` statements."""
    m = re.search(r"^\s*(?:noncomputable\s+)?(theorem|lemma|instance|def|abbrev|example)\b", statement, re.M)
    kind = m.group(1) if m else "unparsed"
    return "ill-typed on 4.28" if kind in ("theorem", "lemma") else f"`{kind}` (not a theorem)"


def read_jsonl(paths: list[str]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as f:
            rows.extend(json.loads(line) for line in f if line.strip())
    return rows


def latest_by_key(scored: list[dict]) -> dict[str, dict]:
    """pred_key -> last scored row of the newest scorer revision (score.py appends retries; the newest wins).

    Ordering by scorer_rev first keeps an old-revision row that a still-running older job appended after a
    re-score from overriding the fixed verdict."""
    out = {}
    for r in scored:
        k = r["sample_idx"]
        if k not in out or (r.get("scorer_rev") or 1) >= (out[k].get("scorer_rev") or 1):
            out[k] = r
    return out


def verdicts(s: dict | None) -> dict:
    """Per-metric value: True/False, or one of the strings 'unscored', 'flagged', 'ref_ill_typed'."""
    if s is None:
        return {m: "unscored" for m in ("typecheck",) + REFS}
    err = str(s.get("error") or "")
    if err.startswith("harness_exception"):
        return {m: "flagged" for m in ("typecheck",) + REFS}
    out = {}
    out["typecheck"] = "flagged" if err.startswith(("typecheck_timeout", "lean_error")) else bool(s.get("typecheck"))
    out["pnv"] = "flagged" if err.startswith(PNV_INFRA) else bool(s.get("beq_plus"))
    flagged_refs = set(s.get("flagged_refs") or [])
    for ref in REFS[1:]:
        key = f"beq_plus_{ref}"
        if ref in flagged_refs:
            out[ref] = "flagged"
        elif key not in s:
            out[ref] = "unscored"  # scored without --references
        elif s[key] is None:
            out[ref] = "ref_ill_typed"
        else:
            out[ref] = bool(s[key])
    return out


def join(preds: list[dict], scored: dict[str, dict]) -> list[dict]:
    rows = []
    for p in preds:
        r = dict(p)
        r["v"] = verdicts(scored.get(p["pred_key"]))
        rows.append(r)
    return rows


def ref_ok_by_problem(rows: list[dict]) -> dict[str, dict[str, bool | None]]:
    """problem -> ref -> True (reference typechecks on 4.28), False (it does not), None (unknown yet)."""
    ok: dict = defaultdict(lambda: {r: None for r in REFS})
    for r in rows:
        for ref in REFS:
            v = r["v"][ref]
            if isinstance(v, bool):
                ok[r["id"]][ref] = True
            elif v == "ref_ill_typed" and ok[r["id"]][ref] is None:
                ok[r["id"]][ref] = False
    return ok


def _rate(vals: list) -> tuple[float, int]:
    good = [v for v in vals if isinstance(v, bool)]
    return (sum(good) / len(good) if good else float("nan")), len(good)


def per_problem(rows: list[dict], metric: str, k: int) -> dict[str, float]:
    """problem -> pass@k for one system and metric over the samples with a real verdict."""
    by_id: dict = defaultdict(list)
    for r in rows:
        v = r["v"][metric] if metric != "old" else r.get("old_beq_plus")
        if metric == "old" and v is None:
            v = False if r.get("old_typecheck") is False or r.get("prediction") is None else None
        if isinstance(v, bool):
            by_id[r["id"]].append(v)
    return {pid: pass_at_k(len(vs), sum(vs), min(k, len(vs))) for pid, vs in by_id.items() if vs}


def table_scores(rows_by_model: dict, common: set[str], ks: list[int]) -> list[str]:
    lines = [
        "| system | k | stored BEq+@1 (4.8, ProofNet) | TC@1 (4.28) | "
        + " | ".join(f"BEq+@{k} {REF_LABEL[r]}" for r in REFS for k in ks)
        + " | flagged | unscored |",
        "|---|---|---|---|" + "---|" * (len(REFS) * len(ks)) + "---|---|",
    ]
    for model, rows in rows_by_model.items():
        rs = [r for r in rows if r["id"] in common]
        if not rs:
            continue
        k_max = max(Counter(r["id"] for r in rs).values())
        old = per_problem(rs, "old", 1)
        cells = [f"{np.mean(list(old.values())):.1%}" if old and not model.startswith(CONTROL_PREFIX) else "-"]
        tc, _ = _rate([r["v"]["typecheck"] for r in rs])
        cells.append(f"{tc:.1%}")
        for ref in REFS:
            for k in ks:
                if k > k_max:
                    cells.append("-")
                    continue
                pp = per_problem(rs, ref, k)
                cells.append(f"{np.mean(list(pp.values())):.1%} ({len(pp)})" if pp else "-")
        flagged = sum(v == "flagged" for r in rs for v in r["v"].values())
        unscored = sum(r["v"]["pnv"] == "unscored" for r in rs)
        lines.append(f"| {model} | {k_max} | " + " | ".join(cells) + f" | {flagged} | {unscored} |")
    lines.append("")
    lines.append("@1 is the mean over samples (unbiased pass@1); @k is pass@k over the k stored samples. In brackets: "
                 "problems with at least one real verdict. Stored BEq+ counts a sample that did not typecheck then as 0.")
    return lines


def flip_counts(rows: list[dict], ref: str, problems) -> tuple[list[str], list[dict]]:
    """2x2 of (verdict vs `ref`, verdict vs pnv) per audit label of `ref`, plus the flipped samples."""
    cnt: dict = defaultdict(Counter)
    flips = []
    for r in rows:
        a, b = r["v"][ref], r["v"]["pnv"]
        if not (isinstance(a, bool) and isinstance(b, bool)):
            continue
        audit = problems[r["id"]].audit.get(ref, {})
        label = audit.get("q2_faithfulness", "unknown")
        group = "faithful" if label == "faithful" else "not faithful"
        cnt[group][(a, b)] += 1
        cnt["all"][(a, b)] += 1
        if a != b:
            flips.append(
                {
                    "id": r["id"],
                    "model": r["model"],
                    "sample_idx": r["sample_idx"],
                    "reference": ref,
                    "kind": "penalized" if b else "rewarded",
                    "audit_faithfulness": label,
                    "audit_error_type": audit.get("q4_error_type"),
                    "prediction": r["prediction"],
                }
            )
    lines = []
    for group in ("all", "faithful", "not faithful"):
        c = cnt[group]
        n = sum(c.values())
        if not n:
            continue
        lines.append(
            f"| {group} | {n} | {c[(True, True)]} | {c[(False, False)]} | {c[(False, True)]} | {c[(True, False)]} "
            f"| {(c[(False, True)] + c[(True, False)]) / n:.1%} |"
        )
    return lines, flips


def paired_tests(rows_by_model: dict, common: set[str], ref: str, k: int) -> list[str]:
    lines = [
        f"| system | BEq+@{k} {REF_LABEL['pnv']} | BEq+@{k} {REF_LABEL[ref]} | diff | 95% CI | p | p (Holm) | problems |",
        "|---|---|---|---|---|---|---|---|",
    ]
    res = []
    for model, rows in rows_by_model.items():
        if model.startswith(CONTROL_PREFIX):
            continue
        rs = [r for r in rows if r["id"] in common]
        if not rs or k > max(Counter(r["id"] for r in rs).values()):
            continue
        a, b = per_problem(rs, "pnv", k), per_problem(rs, ref, k)
        ids = sorted(set(a) & set(b))
        if not ids:
            continue
        x, y = np.array([a[i] for i in ids]), np.array([b[i] for i in ids])
        d = x - y
        res.append((model, x.mean(), y.mean(), d.mean(), bootstrap_ci(d), sign_flip_test(d), len(ids)))
    adj = holm([r[5] for r in res])
    for (model, xa, ya, dm, ci, p, n), pa in zip(res, adj):
        lines.append(f"| {model} | {xa:.1%} | {ya:.1%} | {dm:+.1%} | [{ci[0]:+.1%}, {ci[1]:+.1%}] | {p:.3g} | {pa:.3g} | {n} |")
    return lines


def drift_table(rows_by_model: dict) -> list[str]:
    lines = [
        "| system | samples | stored=1, 4.28=1 | stored=0, 4.28=0 | stored=1, 4.28=0 | stored=0, 4.28=1 | stored TC=1, 4.28 TC=0 |",
        "|---|---|---|---|---|---|---|",
    ]
    for model, rows in rows_by_model.items():
        if model.startswith(CONTROL_PREFIX):
            continue
        c = Counter()
        tc_lost = 0
        for r in rows:
            old, new = r.get("old_beq_plus"), r["v"]["proofnet"]
            if r.get("old_typecheck") is True and r["v"]["typecheck"] is False:
                tc_lost += 1
            if old is None or not isinstance(new, bool):
                continue
            c[(old, new)] += 1
        n = sum(c.values())
        if n:
            lines.append(
                f"| {model} | {n} | {c[(True, True)]} | {c[(False, False)]} | {c[(True, False)]} | {c[(False, True)]} | {tc_lost} |"
            )
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--predictions", default="results/e1/predictions.jsonl")
    parser.add_argument("--scored", nargs="+", default=["results/e1/scored/*.jsonl"], help="score.py outputs (globs ok)")
    parser.add_argument("--out", default="results/e1")
    parser.add_argument("--ks", type=int, nargs="+", default=[1, 8])
    args = parser.parse_args()

    problems = load_problems()
    preds = read_jsonl([args.predictions])
    paths = sorted({p for g in args.scored for p in glob.glob(g)})
    scored = latest_by_key(read_jsonl(paths)) if paths else {}
    rows = join(preds, scored)
    rows_by_model: dict = defaultdict(list)
    for r in rows:
        rows_by_model[r["model"]].append(r)

    ref_ok = ref_ok_by_problem(rows)
    # Problems where no reference is known to be ill-typed on 4.28 (unknown counts as fine on a partial run).
    common = {pid for pid in problems if not any(ref_ok.get(pid, {}).get(r) is False for r in REFS)}
    ill = {r: sum(1 for pid in problems if ref_ok.get(pid, {}).get(r) is False) for r in REFS}

    out = ["# E1: stored predictions rescored on ProofNet-Verified (Lean 4.28)", ""]
    out.append(f"Scored files: {len(paths)}; distinct predictions scored: {len(scored)}; samples: {len(rows)}.")
    out.append(
        f"Problems where no reference is known to fail to typecheck on 4.28 (used in tables 1 and 3): {len(common)} of {len(problems)}. "
        f"References that do not typecheck on 4.28: " + ", ".join(f"{REF_LABEL[r]} {n}" for r, n in ill.items()) + "."
    )
    revs = Counter(s.get("scorer_rev") or 1 for s in scored.values())
    out.append("Scorer revisions of the scored rows: " + ", ".join(f"rev {k}: {v}" for k, v in sorted(revs.items())) + ".")
    status = Counter(v for r in rows for v in r["v"].values() if isinstance(v, str))
    if status.get("flagged") or status.get("unscored"):
        out.append(
            f"\n**Warning:** {status.get('flagged', 0)} verdicts are flagged (timeouts/crashes) and "
            f"{status.get('unscored', 0)} are not scored yet. They are left out of every rate below; re-run score.py."
        )
    out += ["", "## 1. Scores per reference set", ""] + table_scores(rows_by_model, common, args.ks)

    all_flips = []
    for ref in REFS[1:]:
        out += ["", f"## 2. Reference effect: {REF_LABEL[ref]} vs ProofNet-Verified (per sample)", ""]
        out.append(f"Audit label = ProofNet-Verified's faithfulness label of the {REF_LABEL[ref]} reference.")
        out.append("")
        out.append("| system | audit label | samples | both 1 | both 0 | penalized (PNV 1, old 0) | rewarded (PNV 0, old 1) | disagree |")
        out.append("|---|---|---|---|---|---|---|---|")
        for model, rs in rows_by_model.items():
            if model.startswith(CONTROL_PREFIX):
                continue
            lines, flips = flip_counts(rs, ref, problems)
            all_flips += flips
            out += [f"| {model} " + line for line in lines]
        for k in args.ks:
            out += ["", f"## 3. Paired per-problem BEq+@{k}: ProofNet-Verified vs {REF_LABEL[ref]}", ""]
            out += paired_tests(rows_by_model, common, ref, k)

    out += ["", "## 4b. Problems whose old reference cannot be scored on 4.28", ""]
    out.append("Excluded from tables 1-3. Under that reference every prediction on these problems is wrong by "
               "construction, so a prediction that is correct by ProofNet-Verified is penalized there too.")
    out.append("")
    out.append("| reference | problems | why | system | PNV-correct samples there |")
    out.append("|---|---|---|---|---|")
    for ref in REFS[1:]:
        bad = sorted(pid for pid in problems if ref_ok.get(pid, {}).get(ref) is False)
        if not bad:
            continue
        kinds = Counter(_decl_kind(problems[pid].references[ref]) for pid in bad)
        why = ", ".join(f"{n} {k}" for k, n in kinds.most_common())
        first = True
        for model, rs in rows_by_model.items():
            if model.startswith(CONTROL_PREFIX):
                continue
            n_ok = sum(1 for r in rs if r["id"] in bad and r["v"]["pnv"] is True)
            lead = f"| {REF_LABEL[ref]} | {len(bad)} | {why} " if first else "| | | "
            out.append(lead + f"| {model} | {n_ok} |")
            first = False

    out += ["", "## 4. Toolchain drift: stored verdict (4.8.0, ProofNet) vs ProofNet on 4.28", ""] + drift_table(rows_by_model)
    out.append("")
    out.append("The stored verdict was only computed for samples that typechecked on the original toolchain.")

    out += ["", "## 5. Controls: references scored as predictions", ""]
    out.append("| control | problems | TC (PNV header) | BEq+ vs PNV | BEq+ vs ProofNet | BEq+ vs ProofNet# |")
    out.append("|---|---|---|---|---|---|")
    for model, rs in rows_by_model.items():
        if not model.startswith(CONTROL_PREFIX):
            continue
        cells = [f"{_rate([r['v'][m] for r in rs])[0]:.1%} ({_rate([r['v'][m] for r in rs])[1]})" for m in ("typecheck",) + REFS]
        out.append(f"| {model} | {len(rs)} | " + " | ".join(cells) + " |")

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    with open(os.path.join(args.out, "flips.jsonl"), "w", encoding="utf-8") as f:
        for fl in all_flips:
            f.write(json.dumps(fl, ensure_ascii=False) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
