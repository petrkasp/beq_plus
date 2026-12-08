"""Does a model actually repair a failed statement when shown the Lean errors?

Controlled check behind the E3 smoke finding that Kimina-Autoformalizer answers chat
feedback with its previous output verbatim. Every model gets the *same* failed attempts
(turn 0 of an E3 run's ill-typed trajectories, with their recorded Lean errors), framed
with the model's own native first prompt, and draws k samples per repair prompt.

Formats:
  chat        first prompt, the failed answer as the assistant turn, the feedback as the next user turn
              (what `loop.py --repair-format chat` sends)
  single      one fresh prompt: first prompt + failed attempt + feedback (`--repair-format single`)
  chat-noerr  control: like chat, but the user turn only says the statement failed, without the errors.
              If chat beats this, the model uses the error text, not just "try again".
  fresh       control: the first prompt alone (= resampling)

Per (model, format, temperature) it reports: copy rate (extracted statement identical
to the failed one, whitespace-normalised), raw-identical rate, and with --lean-project the
typecheck rate of the samples and the fraction of attempts fixed by at least one sample.
The rendered prompt of the first attempt in each format is saved, so the exact text the
model saw (chat template included) can be inspected.

    python -m experiments.e3.diagnose_repair --model kimina-7b \
        --source results/e3/generated/kimina-7b+repair_smoke40_s0.jsonl \
        --formats chat single chat-noerr fresh --temps 0.6 1.0 --k 8 \
        --lean-project ~/lean428 --workers 4 --out results/e3/diag/kimina-7b
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from ..e2.generate import load_problems, postprocess
from ..e2.models import CONFIGS, _context_block
from .feedback import FIX_INSTRUCTION, answer_for_history, feedback_message
from .loop import show_context, single_turn_repair

FORMATS = ("chat", "single", "chat-noerr", "fresh")


def norm(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"\btheorem\s+\S+", "theorem _", s)  # the loop renames to the problem name
    s = re.sub(r":=\s*(by\s+)?sorry\s*$", ":=", s.strip())
    return re.sub(r"\s+", " ", s).strip()


def failed_attempts(source: str, limit: int | None) -> list[dict]:
    """Turn-0 attempts that were ill-typed (real Lean errors, not timeouts)."""
    out = []
    for line in open(source):
        if not line.strip():
            continue
        r = json.loads(line)
        t0 = (r.get("turns") or [None])[0]
        if t0 and t0.get("check", {}).get("reason") == "ill_typed":
            out.append({"id": r["id"], "sample_idx": r["sample_idx"], "turn": t0, "check": t0["check"]})
    return out[:limit] if limit else out


def build(fmt: str, cfg, problem, att: dict) -> list[dict]:
    first = cfg.build_messages(problem, False)
    if fmt == "fresh":
        return first
    ctx = _context_block(problem) if show_context("auto", cfg, False) else None
    if fmt == "chat-noerr":
        fb = "Lean 4 (Mathlib) rejected your statement.\n\n" + FIX_INSTRUCTION
    else:
        fb = feedback_message(att["check"], ctx)
    if fmt == "single":
        return single_turn_repair(first, att["turn"], att["check"], fb)
    return first + [
        {"role": "assistant", "content": answer_for_history(att["turn"]["raw_output"] or "")},
        {"role": "user", "content": fb},
    ]


def summarize(rows: list[dict]) -> list[dict]:
    groups: dict = {}
    for r in rows:
        groups.setdefault((r["model"], r["format"], r["temperature"]), []).append(r)
    out = []
    for (m, f, t), rs in sorted(groups.items()):
        samples = [s for r in rs for s in r["samples"]]
        d = {
            "model": m, "format": f, "temperature": t, "attempts": len(rs), "samples": len(samples),
            "copy_rate": sum(s["copy"] for s in samples) / len(samples),
            "raw_identical_rate": sum(s["raw_identical"] for s in samples) / len(samples),
            "no_statement_rate": sum(s["prediction"] is None for s in samples) / len(samples),
        }
        if all("typecheck" in s for s in samples):
            d["typecheck_rate"] = sum(bool(s["typecheck"]) for s in samples) / len(samples)
            d["fixed_attempts"] = sum(any(s["typecheck"] for s in r["samples"]) for r in rs) / len(rs)
            d["lean_failures"] = sum(s["typecheck"] is None for s in samples)
        out.append(d)
    return out


def to_markdown(summary: list[dict]) -> str:
    lines = ["| model | format | T | attempts | samples | copy | raw identical | no statement | typecheck | fixed (>=1 of k) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for d in summary:
        tc = f"{d['typecheck_rate']:.0%}" if "typecheck_rate" in d else "-"
        fx = f"{d['fixed_attempts']:.0%}" if "fixed_attempts" in d else "-"
        lines.append(f"| {d['model']} | {d['format']} | {d['temperature']} | {d['attempts']} | {d['samples']} "
                     f"| {d['copy_rate']:.0%} | {d['raw_identical_rate']:.0%} | {d['no_statement_rate']:.0%} | {tc} | {fx} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, choices=sorted(CONFIGS))
    ap.add_argument("--source", required=True, help="loop.py output whose ill-typed turn-0 attempts are repaired")
    ap.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    ap.add_argument("--formats", nargs="+", default=list(FORMATS), choices=FORMATS)
    ap.add_argument("--temps", type=float, nargs="+", default=None, help="default: the model's own temperature")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True, help="prefix: writes OUT.jsonl, OUT.md, OUT.prompts.txt")
    ap.add_argument("--model-path", default=None)
    ap.add_argument("--gpu-mem", type=float, default=0.85)
    ap.add_argument("--lean-project", default=None, help="typecheck every sample (else copy rates only)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args()

    from vllm import LLM, SamplingParams

    cfg = CONFIGS[args.model]
    problems = {p.name: p for p in load_problems(args.dataset)}
    atts = failed_attempts(args.source, args.limit)
    print(f"{len(atts)} ill-typed attempts from {args.source}")
    llm = LLM(model=args.model_path or cfg.hf_id, seed=args.seed, max_model_len=cfg.max_model_len,
              gpu_memory_utilization=args.gpu_mem, trust_remote_code=True)
    tok = llm.get_tokenizer()
    temps = args.temps or [cfg.temperature]

    jobs, prompts = [], []
    for fmt in args.formats:
        for i, a in enumerate(atts):
            conv = build(fmt, cfg, problems[a["id"]], a)
            prompts.append(tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True, **cfg.chat_template_kwargs))
            jobs.append((fmt, i, a))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out + ".prompts.txt", "w") as f:
        for fmt in args.formats:
            j = next(j for j, (ff, i, _) in enumerate(jobs) if ff == fmt)
            f.write(f"===== {fmt} | {jobs[j][2]['id']} sample {jobs[j][2]['sample_idx']}\n{prompts[j]}\n\n")

    rows = []
    for t in temps:
        lens = [len(tok(p, add_special_tokens=False).input_ids) for p in prompts]
        params = [SamplingParams(n=args.k, temperature=t, top_p=cfg.top_p, top_k=cfg.top_k, seed=args.seed * 7919 + jj,
                                 max_tokens=max(16, min(cfg.max_tokens, cfg.max_model_len - n - 8)))
                  for jj, n in enumerate(lens)]
        for j, ((fmt, i, a), res) in enumerate(zip(jobs, llm.generate(prompts, params))):
            prev = a["turn"]
            samples = []
            for o in res.outputs:
                pp = postprocess(cfg, o.text, o.finish_reason)
                samples.append({
                    "prediction": pp["prediction"], "raw_output": o.text, "finish_reason": o.finish_reason,
                    "copy": pp["prediction"] is not None and norm(pp["prediction"]) == norm(prev.get("prediction")),
                    "raw_identical": o.text.strip() == (prev.get("raw_output") or "").strip(),
                })
            rows.append({"model": cfg.key, "format": fmt, "temperature": t, "id": a["id"],
                         "sample_idx": a["sample_idx"], "prompt_tokens": lens[j], "samples": samples})

    if args.lean_project:
        from pnv_data import load_problems as load_pnv

        from .loop import LeanPool

        pnv = load_pnv()
        ns = argparse.Namespace(lean_version="v4.28.0", lean_project=args.lean_project, memory_limit_mb=None,
                                warmup_timeout=3600, workers=args.workers)
        pool = LeanPool(ns)
        try:
            tasks = [{"key": (ri, si), "name": r["id"], "header": pnv[r["id"]].src_header,
                      "prediction": s["prediction"], "timeout": args.timeout}
                     for ri, r in enumerate(rows) for si, s in enumerate(r["samples"])]
            checks = pool.check(tasks)
            for (ri, si), c in checks.items():
                infra = (c.get("reason") or "").startswith(("typecheck_timeout", "lean_error", "harness_exception"))
                rows[ri]["samples"][si]["typecheck"] = None if infra else c["ok"]
        finally:
            pool.close()

    with open(args.out + ".jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    md = to_markdown(summarize(rows))
    Path(args.out + ".md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
