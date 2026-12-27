"""E3: compile-repair loop vs. budget-matched resampling on ProofNet-Verified (Lean 4.28).

Each (problem, sample_idx) is one independent trajectory of at most --max-turns
generations. After every generation the statement is typechecked with the harness's
check (ProofNet-Verified header + helper, Lean 4.28 via LeanInteract):

* it typechecks          -> the trajectory stops; that statement is the prediction
* it does not typecheck  -> next turn, by --strategy:
    repair    the model's answer and the Lean errors are appended to the chat
              (`feedback.feedback_message`) and it is asked to fix the statement
    resample  a fresh, independent sample from the original prompt (no feedback);
              the budget-matched baseline: same number of generations, same stop rule
* Lean timed out / crashed -> the check is retried once with twice the timeout; if it
              fails again the trajectory is frozen with `loop_error` set, so it is flagged
              and excluded downstream (never counted as a failure), and re-checked on resume.

Turn 0 is identical for both strategies (same per-request seeds), or is taken from E2
outputs with --init-from, which makes "budget 1" exactly the E2 baseline.

Output: one row per trajectory in the format `score.py` reads (id, model, seed,
sample_idx, prediction) plus `turns` (every generation with its check), `stop_turn`
(0-based turn whose statement typechecked, or null), `loop_error`, token totals.
Because a trajectory stops at its first typechecking turn, scoring only the final
prediction gives BEq+ at every budget b: correct@b = beq_plus and stop_turn < b
(`analyze.py`).

A checkpoint (`<out>.state.jsonl`) is written after every round; re-running the same
command resumes from it.

Example (GPU node, from the repo root):
    python -m experiments.e3.loop --model qwen3-8b --strategy repair --seed 0 --n 8 \
        --max-turns 4 --out results/e3/generated/qwen3-8b+repair_s0.jsonl \
        --lean-project ~/lean428 --workers 8
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from lean_env import add_lean_args, make_repl_config
from parallel import STALL_S, imap_restarting, make_pool
from pnv_data import _join_header
from score import open_lines

from ..e2.generate import load_problems as load_e2_problems
from ..e2.generate import postprocess
from ..e2.models import CONFIGS, _context_block
from .feedback import answer_for_history, check_task, feedback_message
from .formalizers import add_api_args, chat_cached, make_formalizer

STRATEGIES = ("repair", "resample")


def turn_seed(seed: int, problem_idx: int, sample_idx: int, turn: int) -> int:
    """Per-request seed. Turn 0 does not depend on the strategy, so both start from the same samples."""
    return (seed * 1_000_003 + problem_idx * 1_009 + sample_idx * 101 + turn * 7_919) % (2**31 - 1)


def initial_messages(cfg, problem, with_context: bool) -> list[dict]:
    return cfg.build_messages(problem, with_context)


def show_context(mode: str, cfg, with_context: bool) -> bool:
    """Whether repair feedback shows the Lean header. `auto`: only if the first prompt did not."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    saw_it = with_context or cfg.prompt_has_context  # the general-model prompt always shows the context
    return not saw_it


def single_turn_repair(first: list[dict], turn: dict, check: dict, feedback: str) -> list[dict]:
    """The first prompt with the previous attempt and its Lean feedback appended to its user message.

    For single-turn formalizers (e.g. Kimina-Autoformalizer), which in a chat history copy their
    previous answer verbatim (E3 smoke, 40 problems: 0/26 repaired, turn outputs byte-identical).
    Only the latest attempt is shown, so the prompt does not grow with the turns."""
    attempt = check.get("statement") or turn.get("prediction") or answer_for_history(turn.get("raw_output") or "")
    conv = [dict(m) for m in first]
    conv[-1]["content"] = (
        conv[-1]["content"].rstrip()
        + "\n\nA previous attempt at this formalization failed to typecheck:\n```lean4\n"
        + attempt.strip() + "\n```\n\n" + feedback
    )
    return conv


class LeanPool:
    """Pool of Lean REPLs (one per worker). Started for every round, so Lean holds no memory while the model
    generates, and restarted when a worker is killed (parallel.imap_restarting)."""

    def __init__(self, args):
        config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb, verbose=False)
        warm = "import Mathlib" if args.warmup_timeout > 0 else None
        self.new_pool = lambda: make_pool(config, check_task, args.workers, warm, args.warmup_timeout)
        self.stall = STALL_S + args.warmup_timeout

    def check(self, tasks: list[dict]) -> dict:
        out = {}
        for res in imap_restarting(self.new_pool, tasks, stall=self.stall) if tasks else ():
            if "check" in res:
                out[res["key"]] = res["check"]
            else:  # the worker crashed on this task: an infrastructure failure, never a verdict
                out[res["key"]] = {"ok": False, "reason": res.get("error", "harness_exception")[:300],
                                   "statement": None, "errors": []}
        return out

    def close(self):
        pass   # check() closes its own pool


def is_infra(check: dict) -> bool:
    r = check.get("reason") or ""
    return r.startswith(("typecheck_timeout", "lean_error", "harness_exception"))


def load_init(path: str, run_model: str | None, seed: int) -> dict:
    """E2 generated rows -> {(id, sample_idx): row} for turn 0."""
    rows = {}
    with open(path) as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r.get("seed") == seed and (run_model is None or r.get("model") == run_model):
                    rows[(r["id"], r["sample_idx"])] = r
    return rows


def load_turn0(path: str, seed: int) -> dict:
    """Finished loop output -> {(id, sample_idx): its turn 0 with the Lean check}, so that a run which starts
    from the same drafts need not check them again. Checks that Lean failed on are left out."""
    rows = {}
    with open(path) as f:
        for r in map(json.loads, filter(str.strip, f)):
            t = r["turns"][0] if r.get("turns") else {}
            if r["seed"] == seed and t.get("check") and not is_infra(t["check"]):
                rows[(r["id"], r["sample_idx"])] = {k: v for k, v in t.items() if k != "feedback"}
    return rows


def new_state(problems, n: int, cfg, with_context: bool) -> list[dict]:
    return [
        {
            "id": p.name, "pidx": i, "sample_idx": j,
            "conv": initial_messages(cfg, p, with_context),
            "turns": [], "done": False, "stop_turn": None, "loop_error": None, "needs_check": False,
        }
        for i, p in enumerate(problems)
        for j in range(n)
    ]


def save_state(path: Path, state: list[dict]) -> None:
    tmp = path.with_suffix(".tmp")
    with tmp.open("w") as f:
        for s in state:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def run(args, pool_factory=None, formalizer=None) -> None:
    """`pool_factory` / `formalizer` can be injected (tests); default: LeanPool and `make_formalizer`."""
    cfg = CONFIGS[args.model]
    run_name = cfg.key + ("+ctx" if args.with_context else "")
    problems = load_e2_problems(args.dataset, args.limit)
    if args.ids:
        keep = set(args.ids.split(","))
        problems = [p for p in problems if p.name in keep]
    by_name = {p.name: p for p in problems}
    ctx_in_feedback = show_context(args.feedback_context, cfg, args.with_context)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    state_path = Path(str(out) + ".state.jsonl")
    if state_path.exists():
        state = [json.loads(l) for l in state_path.read_text().splitlines() if l.strip()]
        if {s["id"] for s in state} != set(by_name):
            raise SystemExit(f"{state_path} was made for other problems: use another --out or delete it")
        for s in state:  # re-check trajectories frozen by a Lean infrastructure failure
            if s["loop_error"]:
                s.update(done=False, loop_error=None, needs_check=True)
        print(f"resumed {len(state)} trajectories from {state_path}")
    else:
        state = new_state(problems, args.n, cfg, args.with_context)
    init = load_init(args.init_from, args.init_model, args.seed) if args.init_from else None
    turn0 = load_turn0(args.init_checks, args.seed) if getattr(args, "init_checks", None) else {}

    pool = (pool_factory or LeanPool)(args)
    gen_seconds = 0.0
    check_seconds = 0.0
    try:
        for rnd in range(args.max_turns + 2):  # +2: room for resumed re-checks
            active = [s for s in state if not s["done"]]
            if not active:
                break
            to_gen = [s for s in active if not s["needs_check"] and len(s["turns"]) < args.max_turns]
            # ---- generate
            if to_gen:
                from_init = [s for s in to_gen if init is not None and not s["turns"]]
                fresh = [s for s in to_gen if not (init is not None and not s["turns"])]
                for s in from_init:
                    r = init.get((s["id"], s["sample_idx"]))
                    if r is None:
                        raise SystemExit(f"--init-from has no row for {s['id']} sample {s['sample_idx']} seed {args.seed}")
                    known = turn0.get((s["id"], s["sample_idx"]), {})
                    if known.get("prediction") != r.get("prediction"):
                        known = {}   # not the same draft
                    s["turns"].append({
                        "turn": 0, "source": "init", "prediction": r.get("prediction"), "raw_output": r.get("raw_output", ""),
                        "finish_reason": r.get("finish_reason"), "prompt_tokens": r.get("prompt_tokens", 0),
                        "completion_tokens": r.get("completion_tokens", 0), "truncated": r.get("truncated", False),
                        **({"check": known["check"]} if known else {}),
                    })
                    s["needs_check"] = True
                if fresh:
                    convs, seeds = [], []
                    for s in fresh:
                        t = len(s["turns"])
                        if args.strategy == "repair":
                            convs.append(s["conv"])
                        else:
                            convs.append(initial_messages(cfg, by_name[s["id"]], args.with_context))
                        seeds.append(turn_seed(args.seed, s["pidx"], s["sample_idx"], t))
                    t0 = time.time()

                    def engine():
                        nonlocal formalizer
                        formalizer = formalizer or make_formalizer(args, args.seed)
                        return formalizer

                    comps = chat_cached(engine, convs, seeds, getattr(args, "gen_cache", None))
                    gen_seconds += time.time() - t0
                    for s, c in zip(fresh, comps):
                        pp = postprocess(cfg, c.text, c.finish_reason)
                        s["turns"].append({
                            "turn": len(s["turns"]), "source": args.strategy if s["turns"] else "sample",
                            "prediction": pp["prediction"], "raw_output": c.text, "finish_reason": c.finish_reason,
                            "prompt_tokens": c.prompt_tokens, "completion_tokens": c.completion_tokens,
                            "truncated": pp["truncated"], "model_opens": pp["model_opens"],
                        })
                        s["needs_check"] = True
            # ---- check (retry infrastructure failures once with a longer timeout)
            pending = [s for s in active if s["needs_check"]]
            t0 = time.time()
            key = lambda s: (s["id"], s["sample_idx"])  # noqa: E731
            last_check = {key(s): s["turns"][-1].get("check") for s in pending}
            checks = {k: c for k, c in last_check.items() if c and not is_infra(c)}   # from --init-checks
            todo, timeout = [s for s in pending if key(s) not in checks], args.timeout
            for attempt in range(2):
                tasks = [
                    {"key": (s["id"], s["sample_idx"]), "name": s["id"], "header": _join_header(by_name[s["id"]].header, by_name[s["id"]].helper),
                     "prediction": s["turns"][-1]["prediction"], "timeout": timeout,
                     "opens": open_lines(s["turns"][-1].get("model_opens")) if getattr(args, "model_opens", False) else ""}
                    for s in todo
                ]
                res = pool.check(tasks)
                checks.update({tuple(k) if isinstance(k, list) else k: v for k, v in res.items()})
                todo = [s for s in todo if is_infra(checks[(s["id"], s["sample_idx"])])]
                timeout *= 2
                if not todo:
                    break
            check_seconds += time.time() - t0
            # ---- advance
            for s in pending:
                c = checks[(s["id"], s["sample_idx"])]
                turn = s["turns"][-1]
                turn["check"] = c
                s["needs_check"] = False
                if c["ok"]:
                    s.update(done=True, stop_turn=turn["turn"])
                elif is_infra(c):
                    s.update(done=True, loop_error=c["reason"])
                elif len(s["turns"]) >= args.max_turns:
                    s["done"] = True
                elif args.strategy == "repair":
                    ctx = _context_block(by_name[s["id"]]) if ctx_in_feedback else None
                    msg = feedback_message(c, ctx)
                    turn["feedback"] = msg
                    if args.repair_format == "chat":
                        s["conv"] = s["conv"] + [
                            {"role": "assistant", "content": answer_for_history(turn["raw_output"])},
                            {"role": "user", "content": msg},
                        ]
                    else:  # single: a fresh one-turn prompt holding the failed attempt and the errors
                        s["conv"] = single_turn_repair(
                            initial_messages(cfg, by_name[s["id"]], args.with_context), turn, c, msg)
            save_state(state_path, state)
            n_ok = sum(s["stop_turn"] is not None for s in state)
            n_err = sum(bool(s["loop_error"]) for s in state)
            print(f"round {rnd}: {len(pending)} checked, typechecked so far {n_ok}/{len(state)}, "
                  f"lean failures {n_err}, gen {gen_seconds:.0f}s, lean {check_seconds:.0f}s", flush=True)
    finally:
        pool.close()

    model_tag = f"{run_name}+{args.strategy}" + ("-single" if args.strategy == "repair" and args.repair_format == "single" else "")
    if args.init_from and args.init_model and args.init_model != cfg.key:
        # cross-model: another model drafted turn 0 (e.g. "kimina-7b>qwen3-8b+repair")
        model_tag = f"{args.init_model}>{model_tag}"
    with out.open("w") as f:
        for s in state:
            last = s["turns"][-1] if s["turns"] else {}
            f.write(json.dumps({
                "id": s["id"], "model": model_tag, "seed": args.seed, "sample_idx": s["sample_idx"],
                "prediction": last.get("prediction"), "model_opens": last.get("model_opens"),
                "stop_turn": s["stop_turn"], "n_turns": len(s["turns"]), "loop_error": s["loop_error"],
                "max_turns": args.max_turns, "strategy": args.strategy,
                "completion_tokens": sum(t.get("completion_tokens") or 0 for t in s["turns"]),
                "prompt_tokens": sum(t.get("prompt_tokens") or 0 for t in s["turns"]),
                "turns": s["turns"],
            }, ensure_ascii=False) + "\n")
    meta = {
        "model": model_tag, "hf_id": getattr(args, "model_path", None) or cfg.hf_id, "seed": args.seed, "n": args.n, "n_problems": len(problems),
        "max_turns": args.max_turns, "strategy": args.strategy, "backend": args.backend,
        "repair_format": args.repair_format,
        "init_from": args.init_from, "feedback_context": ctx_in_feedback,
        "gen_seconds": gen_seconds, "lean_check_seconds": check_seconds,
        "wall_seconds": gen_seconds + check_seconds,
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, choices=sorted(CONFIGS), help="E2 formalizer config (prompt + sampling)")
    ap.add_argument("--strategy", required=True, choices=STRATEGIES)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--n", type=int, default=8, help="trajectories per problem")
    ap.add_argument("--max-turns", type=int, default=4, help="generation budget per trajectory (incl. the first)")
    ap.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=None, help="first N problems only")
    ap.add_argument("--ids", default=None, help="comma-separated problem names only")
    ap.add_argument("--with-context", action="store_true", help="E2 ablation: header+helper in the first prompt")
    ap.add_argument("--repair-format", choices=("chat", "single"), default="chat",
                    help="repair: continue the chat (chat) or send one fresh prompt with the last attempt + errors (single)")
    ap.add_argument("--feedback-context", choices=("auto", "always", "never"), default="auto",
                    help="show the Lean header in repair feedback (auto: if the first prompt did not)")
    ap.add_argument("--init-from", default=None, help="E2 generated JSONL to take turn 0 from (same --seed)")
    ap.add_argument("--init-model", default=None, help="model field to select in --init-from (default: any)")
    ap.add_argument("--init-checks", default=None, help="finished loop output with the same turn 0 (e.g. the drafter's "
                                                        "+resample file): reuse its Lean checks of turn 0")
    ap.add_argument("--gen-cache", default=None, help="store answers here as they are generated and reuse them on resume")
    # formalizer backend
    ap.add_argument("--backend", choices=("vllm", "openai", "scripted"), default="vllm")
    ap.add_argument("--model-path", default=None)
    ap.add_argument("--tensor-parallel", type=int, default=1)
    ap.add_argument("--gpu-mem", type=float, default=0.85, help="vLLM GPU memory fraction")
    ap.add_argument("--base-url", default=None, help="openai backend: endpoint, e.g. http://localhost:8000/v1")
    ap.add_argument("--served-model-name", default=None)
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY")
    add_api_args(ap)
    # Lean
    ap.add_argument("--workers", type=int, default=4, help="Lean REPL processes (~4 GB RAM each)")
    ap.add_argument("--timeout", type=int, default=120, help="seconds per typecheck (doubled on the retry)")
    ap.add_argument("--warmup-timeout", type=int, default=3600)
    ap.add_argument("--model-opens", action="store_true", help="a statement that fails in the header is checked again with "
                                                               "the model's own `open` lines (FATE; as in score.py)")
    add_lean_args(ap)
    args = ap.parse_args()
    if args.backend == "openai" and not args.base_url:
        ap.error("--backend openai needs --base-url")
    run(args)


if __name__ == "__main__":
    main()
