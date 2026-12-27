"""E3 semantic round: an LLM judge reviews every typechecked statement, and the formalizer
gets one chance to fix what the judge flags.

Runs after the compile-repair loop, in two GPU jobs (so the judge and the formalizer never
share a GPU):

1. ``judge``: the judge model (default Qwen3-8B, thinking) reads the informal problem, the
   Lean context and the final statement of every trajectory that typechecked, and answers
   ``VERDICT: FAITHFUL`` or ``VERDICT: UNFAITHFUL`` with a list of issues. Identical
   (problem, statement) pairs are judged once. Output: one row per trajectory.
   The verdicts double as the plan's "second opinion": `analyze_judge` compares them with BEq+.
2. ``repair``: for every UNFAITHFUL verdict the formalizer gets one more turn: its native
   first prompt, its statement and the judge's issues (chat, or one fresh prompt with
   ``--repair-format single`` for single-turn models). The new statement is typechecked; if it
   typechecks it replaces the prediction, otherwise the old (typechecking) one is kept.
   Output: loop-format rows with model tag ``<source>+sem`` for `score.py` and `analyze.py`.

``repair --control`` runs the two ablations of step 2 on the same flagged statements: ``blind``
(tag ``+sem-blind``) asks for a revision without showing the judge's issues, ``fresh``
(``+sem-fresh``) draws a new sample from the native prompt. They separate the value of the
critique from the value of a second try on statements the judge rejects.

Lean timeouts are retried once with a longer timeout; if the check still fails the old
prediction is kept and the row is flagged with ``semantic_error`` (never counted as a failure).

    python -m experiments.e3.semantic judge --inputs results/e3/generated/kimina-7b+resample_s0.jsonl \
        --out results/e3/semantic/judge/kimina-7b+resample_s0.jsonl
    python -m experiments.e3.semantic repair --model kimina-7b --repair-format single \
        --source results/e3/generated/kimina-7b+resample_s0.jsonl \
        --judgments results/e3/semantic/judge/kimina-7b+resample_s0.jsonl \
        --out results/e3/generated/kimina-7b+resample+sem_s0.jsonl --lean-project ~/lean428
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict
from pathlib import Path

from ..e2.generate import load_problems, postprocess
from ..e2.models import CONFIGS, _context_block
from .feedback import answer_for_history
from .gencache import cached

JUDGE_PROMPT = """You are checking an autoformalization. Decide whether the Lean 4 statement below is a faithful formalization of the natural-language problem: the same objects, hypotheses, quantifiers and conclusion, with nothing added, dropped, weakened or strengthened. Ignore the proof (it is `sorry`), naming and stylistic differences, and standard ways of encoding the same mathematics in Mathlib.

Natural-language problem:
{informal}

Lean 4 context (already in scope):
```lean4
{context}
```

Lean 4 statement:
```lean4
{statement}
```

Think it through. Then end your answer with exactly one line `VERDICT: FAITHFUL` or `VERDICT: UNFAITHFUL`. If it is unfaithful, put the concrete problems right before that line, under `ISSUES:`, one per line starting with `- `."""

VERDICT_RE = re.compile(r"VERDICT:\s*\**\s*(FAITHFUL|UNFAITHFUL)", re.IGNORECASE)

SEM_FIX = (
    "Revise the statement so that it faithfully formalizes the original problem and still typechecks. "
    "If you are confident an issue is mistaken, you may keep that part unchanged. Do not prove it: end with "
    "`:= by sorry`. Give the full revised theorem in a single ```lean4 code block at the end of your answer."
)


def parse_verdict(text: str) -> tuple[str | None, list[str]]:
    """(FAITHFUL | UNFAITHFUL | None, issues) from the judge's answer (reasoning ignored)."""
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    elif "<think>" in text:
        return None, []
    ms = VERDICT_RE.findall(text)
    if not ms:
        return None, []
    verdict = ms[-1].upper()
    issues = []
    if "ISSUES:" in text.upper():
        block = re.split(r"ISSUES:", text, flags=re.IGNORECASE)[-1]
        block = VERDICT_RE.split(block)[0]
        issues = [l.strip()[2:].strip() for l in block.splitlines() if l.strip().startswith("- ")]
    return verdict, issues


def semantic_feedback(issues: list[str], context: str | None) -> str:
    parts = ["A reviewer checked whether your Lean statement faithfully formalizes the problem and found these issues:"]
    parts.append("\n".join(f"- {i}" for i in issues) if issues else "- (no details given) The statement does not match the problem.")
    if context is not None:
        parts.append(f"The statement is checked after exactly this context, which is added automatically:\n```lean4\n{context.strip()}\n```")
    parts.append(SEM_FIX)
    return "\n\n".join(parts)


def final_statement(row: dict) -> str | None:
    """The statement as the loop typechecked it (proof -> sorry, renamed), else the raw prediction."""
    turns = row.get("turns") or []
    if turns and turns[-1].get("check", {}).get("statement"):
        return turns[-1]["check"]["statement"]
    return row.get("prediction")


def key(r: dict) -> tuple:
    return (r["id"], r["model"], r["seed"], r["sample_idx"])


def read_jsonl(path: str) -> list[dict]:
    return [json.loads(l) for l in open(path) if l.strip()]


# --------------------------------------------------------------------------- judge
def cmd_judge(args) -> None:
    cfg = CONFIGS[args.judge]
    problems = {p.name: p for p in load_problems(args.dataset)}
    rows = [r for path in args.inputs for r in read_jsonl(path)]
    todo = [r for r in rows if r.get("stop_turn") is not None and not r.get("loop_error")]
    uniq: dict = {}
    for r in todo:
        uniq.setdefault((r["id"], " ".join((final_statement(r) or "").split())), r)
    print(f"{len(rows)} trajectories, {len(todo)} typechecked, {len(uniq)} distinct statements to judge")

    from transformers import AutoTokenizer

    from .formalizers import vllm_kwargs

    tok = AutoTokenizer.from_pretrained(args.model_path or cfg.hf_id, trust_remote_code=True)
    keys = list(uniq)
    prompts = []
    for k in keys:
        r, p = uniq[k], problems[k[0]]
        msg = JUDGE_PROMPT.format(informal=p.informal_stmt.strip(), context=_context_block(p), statement=final_statement(r).strip())
        prompts.append(tok.apply_chat_template([{"role": "user", "content": msg}], tokenize=False,
                                               add_generation_prompt=True, **cfg.chat_template_kwargs))
    llm = None

    def generate(items):
        nonlocal llm
        from vllm import LLM, SamplingParams

        llm = llm or LLM(model=args.model_path or cfg.hf_id, seed=args.seed, trust_remote_code=True,
                         **vllm_kwargs(cfg, args.gpu_mem))
        params = [SamplingParams(n=1, temperature=cfg.temperature, top_p=cfg.top_p, top_k=cfg.top_k,
                                 max_tokens=cfg.max_tokens, seed=s) for _, s in items]
        return [{"text": res.outputs[0].text, "finish_reason": res.outputs[0].finish_reason,
                 "prompt_tokens": len(res.prompt_token_ids or []), "completion_tokens": len(res.outputs[0].token_ids)}
                for res in llm.generate([p for p, _ in items], params)]

    verdicts = {}
    items = [[p, args.seed * 1_000_003 + i] for i, p in enumerate(prompts)]
    for k, o in zip(keys, cached(items, generate, args.gen_cache)):
        v, issues = parse_verdict(o["text"])
        verdicts[k] = {"judge_verdict": v, "judge_issues": issues, "judge_output": o["text"],
                       "judge_finish_reason": o["finish_reason"], "judge_prompt_tokens": o["prompt_tokens"],
                       "judge_completion_tokens": o["completion_tokens"]}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out + ".tmp", "w") as f:
        for r in todo:
            k = (r["id"], " ".join((final_statement(r) or "").split()))
            f.write(json.dumps({"id": r["id"], "model": r["model"], "seed": r["seed"], "sample_idx": r["sample_idx"],
                                "judge": args.judge, "judge_hf_id": args.model_path or cfg.hf_id, "statement": final_statement(r), **verdicts[k]},
                               ensure_ascii=False) + "\n")
    Path(args.out + ".tmp").rename(args.out)   # the file exists only when it is complete
    n = {v: sum(x["judge_verdict"] == v for x in verdicts.values()) for v in ("FAITHFUL", "UNFAITHFUL", None)}
    print(f"verdicts over distinct statements: {n}")


# --------------------------------------------------------------------------- repair
def build_sem_conv(cfg, problem, statement: str, raw_answer: str, feedback: str, fmt: str, with_context: bool) -> list[dict]:
    first = cfg.build_messages(problem, with_context)
    if fmt == "single":
        conv = [dict(m) for m in first]
        conv[-1]["content"] = (conv[-1]["content"].rstrip() + "\n\nA previous attempt at this formalization:\n```lean4\n"
                               + statement.strip() + "\n```\n\n" + feedback)
        return conv
    return first + [{"role": "assistant", "content": answer_for_history(raw_answer)}, {"role": "user", "content": feedback}]


def cmd_repair(args, pool_factory=None, formalizer=None) -> None:
    from pnv_data import load_problems as load_pnv

    from .formalizers import Completion, chat_cached, make_formalizer
    from .loop import LeanPool, is_infra, show_context, turn_seed

    if getattr(args, "generate_only", False) and not args.completions:
        raise SystemExit("--generate-only needs --completions, the file to write")

    cfg = CONFIGS[args.model]
    problems = {p.name: p for p in load_problems(args.dataset)}
    pidx = {name: i for i, name in enumerate(problems)}
    pnv = load_pnv()
    rows = read_jsonl(args.source)
    judg = {key(j): j for path in args.judgments for j in read_jsonl(path)}
    control = getattr(args, "control", None)
    suffix = "+sem" + "".join(f"-{x}" for x in (getattr(args, "reviser", None), control) if x)
    ctx_shown = show_context("auto", cfg, args.with_context)

    todo = [r for r in rows if judg.get(key(r), {}).get("judge_verdict") == "UNFAITHFUL"]
    print(f"{len(rows)} trajectories, {sum(key(r) in judg for r in rows)} judged, {len(todo)} UNFAITHFUL -> one semantic turn")
    convs, seeds = [], []
    for r in todo:
        j = judg[key(r)]
        p = problems[r["id"]]
        fb = semantic_feedback([] if control == "blind" else j["judge_issues"], _context_block(p) if ctx_shown else None)
        last = r["turns"][-1]
        convs.append(cfg.build_messages(p, args.with_context) if control == "fresh" else
                     build_sem_conv(cfg, p, final_statement(r), last.get("raw_output") or "", fb,
                                    args.repair_format, args.with_context))
        seeds.append(turn_seed(r["seed"] + 100, pidx[r["id"]], r["sample_idx"], len(r["turns"])))
    stored = getattr(args, "completions", None)
    if stored and not getattr(args, "generate_only", False):   # generated elsewhere (no GPU needed here)
        saved = {tuple(d["key"]): Completion(**d["completion"]) for d in read_jsonl(stored)}
        missing = [key(r) for r in todo if key(r) not in saved]
        if missing or len(saved) != len(todo):
            raise SystemExit(f"{stored}: {len(saved)} answers for {len(todo)} flagged statements, {len(missing)} missing")
        comps = [saved[key(r)] for r in todo]
    else:
        def engine():
            nonlocal formalizer
            formalizer = formalizer or make_formalizer(args, args.seed_engine)
            return formalizer

        comps = chat_cached(engine, convs, seeds, getattr(args, "gen_cache", None)) if todo else []
    if getattr(args, "generate_only", False):
        Path(stored).parent.mkdir(parents=True, exist_ok=True)
        with open(stored + ".tmp", "w") as f:
            for r, c in zip(todo, comps):
                f.write(json.dumps({"key": key(r), "completion": asdict(c)}, ensure_ascii=False) + "\n")
        Path(stored + ".tmp").rename(stored)   # the file exists only when it is complete
        print(f"{len(comps)} answers -> {stored}")
        return

    new = {}
    for r, conv, c in zip(todo, convs, comps):
        pp = postprocess(cfg, c.text, c.finish_reason)
        new[key(r)] = {"turn": len(r["turns"]), "source": "semantic", "prediction": pp["prediction"], "raw_output": c.text,
                       "finish_reason": c.finish_reason, "prompt_tokens": c.prompt_tokens,
                       "completion_tokens": c.completion_tokens, "truncated": pp["truncated"],
                       "feedback": None if control == "fresh" else conv[-1]["content"]}
    checks = {}
    if todo:
        pool = (pool_factory or LeanPool)(args)
        try:
            pending, timeout = list(new), args.timeout
            for _ in range(2):
                tasks = [{"key": k, "name": k[0], "header": pnv[k[0]].src_header, "prediction": new[k]["prediction"],
                          "timeout": timeout} for k in pending]
                checks.update({tuple(k): v for k, v in pool.check(tasks).items()})
                pending = [k for k in pending if is_infra(checks[k])]
                timeout *= 2
                if not pending:
                    break
        finally:
            pool.close()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stats = {"unfaithful": len(todo), "replaced": 0, "kept_ill_typed": 0, "lean_failures": 0}
    with out.open("w") as f:
        for r in rows:
            r, k = dict(r), key(r)
            j = judg.get(k, {})
            r.update(model=r["model"] + suffix, semantic=True, judge_verdict=j.get("judge_verdict"),
                     judge_issues=j.get("judge_issues"), judge_completion_tokens=j.get("judge_completion_tokens", 0),
                     judge_prompt_tokens=j.get("judge_prompt_tokens", 0), semantic_changed=False, semantic_error=None)
            if k in new:
                t = dict(new[k])
                t["check"] = c = checks[k]
                r["turns"] = r["turns"] + [t]
                r["n_turns"] = len(r["turns"])
                if c["ok"]:
                    r["prediction"], r["semantic_changed"] = t["prediction"], True
                    stats["replaced"] += 1
                elif is_infra(c):
                    r["semantic_error"] = c["reason"]
                    stats["lean_failures"] += 1
                else:
                    stats["kept_ill_typed"] += 1
                r["completion_tokens"] = (r.get("completion_tokens") or 0) + (t["completion_tokens"] or 0)
                r["prompt_tokens"] = (r.get("prompt_tokens") or 0) + (t["prompt_tokens"] or 0)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(stats))
    out.with_suffix(".meta.json").write_text(json.dumps({**stats, "model": args.model, "hf_id": getattr(args, "model_path", None) or cfg.hf_id, "source": args.source,
                                                         "repair_format": args.repair_format, "control": control}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("--inputs", nargs="+", required=True, help="loop.py outputs")
    j.add_argument("--out", required=True)
    j.add_argument("--judge", default="qwen3-8b", choices=sorted(CONFIGS))
    j.add_argument("--model-path", default=None)
    j.add_argument("--seed", type=int, default=0)
    j.add_argument("--gpu-mem", type=float, default=0.90)
    j.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    r = sub.add_parser("repair")
    r.add_argument("--model", required=True, choices=sorted(CONFIGS), help="the formalizer that wrote --source")
    r.add_argument("--source", required=True, help="one loop.py output")
    r.add_argument("--judgments", nargs="+", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--repair-format", choices=("chat", "single"), default="chat")
    r.add_argument("--control", choices=("blind", "fresh"), default=None, help="ablation, see the module docstring")
    for q in (j, r):
        q.add_argument("--gen-cache", default=None, help="store answers here as they are generated and reuse them on resume")
    r.add_argument("--reviser", default=None, help="name for the output's tag (+sem-NAME) when --model did not write "
                                                    "--source, e.g. qwen3 revising Goedel's statements")
    r.add_argument("--completions", default=None, help="stored answers: read them instead of using a GPU, or write them "
                                                        "with --generate-only (generation on one machine, Lean on another)")
    r.add_argument("--generate-only", action="store_true", help="write --completions and stop before the typecheck")
    r.add_argument("--with-context", action="store_true")
    r.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    r.add_argument("--seed-engine", type=int, default=0)
    r.add_argument("--backend", choices=("vllm", "openai", "scripted"), default="vllm")
    r.add_argument("--model-path", default=None)
    r.add_argument("--tensor-parallel", type=int, default=1)
    r.add_argument("--gpu-mem", type=float, default=0.85)
    r.add_argument("--base-url", default=None)
    r.add_argument("--served-model-name", default=None)
    r.add_argument("--api-key-env", default="OPENAI_API_KEY")
    from .formalizers import add_api_args
    add_api_args(r)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--timeout", type=int, default=120)
    r.add_argument("--warmup-timeout", type=int, default=3600)
    from lean_env import add_lean_args

    add_lean_args(r)
    args = ap.parse_args()
    cmd_judge(args) if args.cmd == "judge" else cmd_repair(args)


if __name__ == "__main__":
    main()
