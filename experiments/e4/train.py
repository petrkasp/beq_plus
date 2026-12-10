"""E4: learn a playbook for a frozen formalizer with ACE (offline mode), one cross-fitting fold.

One training step on a batch of B training problems:
 1. Generator: the formalizer (default Kimina-Autoformalizer-7B, native E2 prompt + playbook)
    samples --n-train statements per problem.
 2. Environment: each statement is scored exactly like the final metric (`score.py`: typecheck
    in the ProofNet-Verified header + helper, then BEq+ with the strict guard against the
    verified reference). Lean timeouts / crashes are retried once with twice the timeout; still
    failing samples are flagged and simply not shown to the reflector (never counted as wrong).
 3. Reflector (default Qwen3-8B, thinking): for every problem with a wrong sample, diagnoses up
    to two distinct wrong attempts (plus a correct one for contrast, if any) against the
    reference, writes general lessons and tags the playbook bullets helpful / harmful.
 4. Curator (same model): turns the batch's reflections into delta operations (ADD / EDIT /
    REMOVE), applied deterministically; near-duplicates are dropped, clearly harmful bullets
    removed, and the playbook pruned to --budget-chars (`playbook.py`).
This batches ACE's per-sample loop (one curator call per batch instead of per sample) so the
GPU and the Lean workers are used in parallel; ACE's multi-round test-time retry is not used.

Model selection: at step 0 and every --eval-every steps (default: each epoch's end) the playbook
is evaluated on the fold's validation split (--n-val samples per problem, the same request seeds
every time, so snapshots are compared on common random numbers). The best snapshot (ties ->
earlier, i.e. the empty / initial playbook wins ties) is written to best_playbook.json; that is
the playbook evaluated on the held-out fold (`generate.py`). Test-fold problems are never used.

Backends: the generator and the reflector each talk to an OpenAI-compatible server (two
`vllm serve` processes in the PBS job, `run_train.pbs`), or are scripted (tests).

Output dir: state.json (resumable), steps.jsonl (everything each step saw and did),
evals.jsonl, playbooks/step_XXXX.{json,md}, best_playbook.{json,md}, final_playbook.{json,md}.

Example:
    python -m experiments.e4.train --fold 0 --out-dir results/e4/train/kimina-7b_f0 \
        --gen-base-url http://localhost:8000/v1 --refl-base-url http://localhost:8001/v1 \
        --lean-project ~/lean428 --workers 10
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import multiprocessing as mp
import random
import time
from pathlib import Path

from lean_env import add_lean_args, make_repl_config
from parallel import _call, _init
from pnv_data import load_problems as load_pnv

from ..e2.aggregate import is_flagged
from ..e2.generate import load_problems as load_e2_problems
from ..e2.generate import postprocess
from ..e2.models import CONFIGS
from ..e3.formalizers import OpenAIFormalizer
from .folds import load_folds, split_train_val
from .playbook import MAX_BULLET_CHARS, Playbook
from .prompts import curator_messages, extract_json, inject_playbook, reflector_messages


def req_seed(seed: int, phase: int, step: int, pidx: int, j: int) -> int:
    """phase 0 = training generation, 1 = validation (step-independent: common random numbers)."""
    return (seed * 1_000_003 + phase * 500_009 + step * 7_919 + pidx * 101 + j) % (2**31 - 1)


# ------------------------------------------------------------------ Lean scoring

def _init_or_die(*initargs):
    """Worker initializer: a worker that cannot start its Lean server (missing module, broken toolchain)
    kills the whole run instead of letting multiprocessing respawn it forever (seen in E3)."""
    try:
        _init(*initargs)
    except BaseException:
        import os
        import signal
        import traceback

        traceback.print_exc()
        print(f"[worker {os.getpid()}] initialisation failed; stopping the run", flush=True)
        os.kill(os.getppid(), signal.SIGTERM)
        os._exit(1)


class ScorePool:
    """Persistent pool of Lean REPLs running score.py's `score_row` (typecheck + strict BEq+)."""

    def __init__(self, args):
        from score import score_row

        config = make_repl_config(args.lean_version, args.lean_project, args.memory_limit_mb, verbose=False)
        warm = "import Mathlib" if args.warmup_timeout > 0 else None
        self.pool = mp.get_context("spawn").Pool(args.workers, initializer=_init_or_die,
                                                 initargs=(config, score_row, warm, args.warmup_timeout))
        self.warmup_timeout = args.warmup_timeout

    def score(self, rows: list[dict], timeout: int) -> list[dict]:
        tasks = [{"row": r, "extra_refs": [], "timeout": timeout, "warmup_timeout": self.warmup_timeout} for r in rows]
        return list(self.pool.imap(_call, tasks))

    def close(self):
        self.pool.terminate()


def score_with_retry(pool, rows: list[dict], timeout: int) -> list[dict]:
    """Score; rows flagged by the infrastructure are retried once with twice the timeout."""
    out = pool.score(rows, timeout)
    redo = [i for i, r in enumerate(out) if is_flagged(r)]
    if redo:
        again = pool.score([rows[i] for i in redo], 2 * timeout)
        for i, r in zip(redo, again):
            out[i] = r
    return out


# ------------------------------------------------------------------ helpers

def generate(gen, cfg, problems, playbook_text: str, n: int, seed_fn) -> list[dict]:
    """n samples per problem with the playbook; returns rows in score.py's format."""
    convs, seeds, keys = [], [], []
    for p in problems:
        msgs = inject_playbook(cfg.build_messages(p, False), playbook_text)
        for j in range(n):
            convs.append(msgs)
            seeds.append(seed_fn(p, j))
            keys.append((p.name, j))
    comps = gen.chat(convs, seeds)
    rows = []
    for (name, j), c in zip(keys, comps):
        pp = postprocess(cfg, c.text, c.finish_reason)
        rows.append({"id": name, "model": cfg.key, "seed": 0, "sample_idx": j, "prediction": pp["prediction"],
                     "raw_output": c.text, "completion_tokens": c.completion_tokens,
                     "prompt_tokens": c.prompt_tokens, "truncated": pp["truncated"]})
    return rows


def metrics(scored: list[dict]) -> dict:
    """BEq+@1 / TC@1 (mean over problems of the per-problem rate), flagged samples left out."""
    per = {}
    n_flag = 0
    for r in scored:
        if is_flagged(r):
            n_flag += 1
            continue
        d = per.setdefault(r["id"], [0, 0, 0])
        d[0] += 1
        d[1] += bool(r.get("typecheck"))
        d[2] += bool(r.get("beq_plus"))
    ps = [d for d in per.values() if d[0]]
    if not ps:
        return {"beq1": 0.0, "tc1": 0.0, "solved": 0, "problems": 0, "flagged": n_flag}
    return {"beq1": sum(d[2] / d[0] for d in ps) / len(ps), "tc1": sum(d[1] / d[0] for d in ps) / len(ps),
            "solved": sum(d[2] > 0 for d in ps), "problems": len(ps), "flagged": n_flag}


def pick_attempts(rows: list[dict]) -> list[dict] | None:
    """Attempts shown to the reflector for one problem, or None if there is nothing to learn from.

    Up to two distinct wrong statements (one unfaithful and one ill-typed if both occur) and one correct."""
    ok = [r for r in rows if not is_flagged(r)]
    wrong = [r for r in ok if not r.get("beq_plus")]
    if not wrong:
        return None
    right = [r for r in ok if r.get("beq_plus")]
    seen, chosen = set(), []
    unfaithful = [r for r in wrong if r.get("typecheck")]
    illtyped = [r for r in wrong if not r.get("typecheck")]
    for group in (unfaithful, illtyped, wrong):
        for r in group:
            key = " ".join((r.get("prediction") or "").split())
            if key in seen:
                continue
            seen.add(key)
            chosen.append(r)
            break
        if len(chosen) >= 2:
            break
    chosen = chosen[:2] + right[:1]
    return [{"prediction": r.get("prediction"), "typecheck": r.get("typecheck"), "beq_plus": r.get("beq_plus"),
             "errors": r.get("typecheck_errors") or []} for r in chosen]


def safe_chat(llm, convs: list[list[dict]], seeds: list[int]):
    """llm.chat, but a failed request (e.g. prompt + max_tokens over the context) gives an empty answer
    instead of killing the run. Only the reflector / curator use this; their failures are logged."""
    one = getattr(llm, "_one", None)
    if one is None:
        return llm.chat(convs, seeds)
    from concurrent.futures import ThreadPoolExecutor

    from ..e3.formalizers import Completion

    def call(c, s):
        try:
            return one(c, s)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] reflector/curator request failed: {type(e).__name__}: {str(e)[:200]}", flush=True)
            return Completion(f"(request failed: {type(e).__name__})", "error")

    with ThreadPoolExecutor(getattr(llm, "concurrency", 16)) as ex:
        return list(ex.map(call, convs, seeds))


def ask_json(llm, messages: list[dict], seed: int, tries: int = 2) -> tuple[dict | None, list[str]]:
    raws = []
    for t in range(tries):
        c = safe_chat(llm, [messages], [seed + t])[0]
        raws.append(c.text)
        obj = extract_json(c.text)
        if obj is not None:
            return obj, raws
    return None, raws


def ask_json_batch(llm, batch: list[list[dict]], seed: int) -> list[tuple[dict | None, str]]:
    """One call per conversation in parallel; unparseable answers are retried once (in parallel too)."""
    comps = safe_chat(llm, batch, [seed + i for i in range(len(batch))])
    res = [(extract_json(c.text), c.text) for c in comps]
    redo = [i for i, (o, _) in enumerate(res) if o is None]
    if redo:
        again = safe_chat(llm, [batch[i] for i in redo], [seed + 10_000 + i for i in redo])
        for i, c in zip(redo, again):
            res[i] = (extract_json(c.text), res[i][1] + "\n\n=== retry ===\n\n" + c.text)
    return res


# ------------------------------------------------------------------ main loop

def run(args, gen=None, refl=None, pool=None) -> dict:
    cfg = CONFIGS[args.model]
    problems = {p.name: p for p in load_e2_problems(args.dataset)}
    pidx = {name: i for i, name in enumerate(problems)}
    refs = {name: p.references["pnv"] for name, p in load_pnv().items()}
    folds = load_folds(args.folds)
    learn = sorted(n for n, f in folds.items() if f != args.fold and n in problems)
    train, val = split_train_val(learn, args.val_frac, args.split_seed)
    if args.limit:
        train, val = train[: args.limit], val[: max(2, args.limit // 4)]
    test_overlap = set(train + val) & {n for n, f in folds.items() if f == args.fold}
    assert not test_overlap, "test-fold problems in the learning split"

    out = Path(args.out_dir)
    (out / "playbooks").mkdir(parents=True, exist_ok=True)
    state_path = out / "state.json"
    if state_path.exists():
        st = json.loads(state_path.read_text())
        pb = Playbook.from_dict(st["playbook"])
        print(f"resumed at step {st['step']}")
    else:
        pb = Playbook.load(args.initial_playbook) if args.initial_playbook else Playbook()
        st = {"step": 0, "playbook": pb.to_dict(), "evals": [], "best": None, "args": vars(args),
              "train": train, "val": val}
        state_path.write_text(json.dumps(st, indent=1))

    steps_per_epoch = (len(train) + args.batch - 1) // args.batch
    total_steps = steps_per_epoch * args.epochs
    eval_every = args.eval_every or steps_per_epoch

    gen = gen or OpenAIFormalizer(cfg, args.gen_base_url, args.gen_served_name, concurrency=args.concurrency)
    rcfg = dataclasses.replace(CONFIGS[args.refl_model], max_tokens=args.refl_max_tokens)
    refl = refl or OpenAIFormalizer(rcfg, args.refl_base_url, args.refl_served_name, concurrency=args.concurrency)
    pool = pool or ScorePool(args)

    def save_state():
        st["playbook"] = pb.to_dict()
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        tmp.replace(state_path)

    def evaluate(step: int):
        if any(e["step"] == step for e in st["evals"]):
            return
        t0 = time.time()
        rows = generate(gen, cfg, [problems[n] for n in val], pb.render(), args.n_val,
                        lambda p, j: req_seed(args.seed, 1, 0, pidx[p.name], j))
        scored = score_with_retry(pool, rows, args.timeout)
        m = metrics(scored)
        rec = {"step": step, "bullets": len(pb), "chars": pb.chars(), **m, "seconds": round(time.time() - t0)}
        st["evals"].append(rec)
        pb.save(out / "playbooks" / f"step_{step:04d}.json")
        if st["best"] is None or m["beq1"] > st["best"]["beq1"] + 1e-12:
            st["best"] = rec
            pb.save(out / "best_playbook.json")
        with (out / "evals.jsonl").open("a") as f:
            f.write(json.dumps(rec) + "\n")
        with (out / f"val_step_{step:04d}.jsonl").open("w") as f:
            for r in scored:
                r.pop("raw_output", None)
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"[eval] step {step}: val BEq+@1 {100*m['beq1']:.1f} TC@1 {100*m['tc1']:.1f} solved "
              f"{m['solved']}/{m['problems']} flagged {m['flagged']} | playbook {len(pb)} bullets, "
              f"{pb.chars()} chars | best step {st['best']['step']}", flush=True)
        save_state()

    try:
        evaluate(st["step"]) if st["step"] == 0 else None
        while st["step"] < total_steps:
            step = st["step"]
            epoch, k = divmod(step, steps_per_epoch)
            order = sorted(train)
            random.Random(args.seed * 1000 + epoch).shuffle(order)
            batch = order[k * args.batch:(k + 1) * args.batch]
            t0 = time.time()
            pb_text = pb.render()
            rows = generate(gen, cfg, [problems[n] for n in batch], pb_text, args.n_train,
                            lambda p, j: req_seed(args.seed, 0, step + 1, pidx[p.name], j))
            t_gen = time.time() - t0
            scored = score_with_retry(pool, rows, args.timeout)
            t_score = time.time() - t0 - t_gen

            # ---- reflect
            per_prob = {}
            for r in scored:
                per_prob.setdefault(r["id"], []).append(r)
            todo = [(n, a) for n in batch if (a := pick_attempts(per_prob.get(n, [])))]
            convs = [reflector_messages(problems[n], refs[n], pb.render(with_ids=True), a, args.max_lessons)
                     for n, a in todo]
            answers = ask_json_batch(refl, convs, req_seed(args.seed, 2, step, 0, 0)) if convs else []
            reflections, n_tags = [], 0
            for (n, a), (obj, raw) in zip(todo, answers):
                rec = {"id": n, "attempts": a, "parsed": obj is not None, "raw": raw[-6000:]}
                if obj:
                    lessons = [l for l in (obj.get("lessons") or []) if isinstance(l, str)][: args.max_lessons]
                    rec.update(diagnosis=obj.get("diagnosis", ""), lessons=lessons, bullet_tags=obj.get("bullet_tags", []))
                    n_tags += pb.tag(obj.get("bullet_tags", []))
                reflections.append(rec)
            useful = [r for r in reflections if r.get("lessons")]

            # ---- curate
            cur = {"called": False}
            if useful:
                msgs = curator_messages(pb, useful, step + 1, total_steps, args.budget_chars, args.max_adds,
                                        MAX_BULLET_CHARS)
                obj, raws = ask_json(refl, msgs, req_seed(args.seed, 3, step, 0, 0))
                ops = (obj or {}).get("operations") or []
                cur = {"called": True, "parsed": obj is not None, "ops": pb.apply(ops, step + 1, args.max_adds),
                       "raw": raws[-1][-6000:]}
            removed = pb.refine(args.budget_chars)
            m = metrics(scored)
            step_rec = {
                "step": step + 1, "epoch": epoch, "batch": batch, "train": m,
                "samples": [{k2: r.get(k2) for k2 in ("id", "sample_idx", "prediction", "typecheck", "beq_plus", "error",
                                                       "completion_tokens")} for r in scored],
                "reflections": reflections, "n_tags": n_tags, "curator": cur, "refine_removed": removed,
                "playbook": pb.stats(), "seconds": {"gen": round(t_gen), "score": round(t_score),
                                                     "total": round(time.time() - t0)},
            }
            with (out / "steps.jsonl").open("a") as f:
                f.write(json.dumps(step_rec, ensure_ascii=False) + "\n")
            ops_ok = sum(o.get("result") == "ok" for o in cur.get("ops", []))
            print(f"[step {step + 1}/{total_steps}] train BEq+@1 {100*m['beq1']:.1f} TC@1 {100*m['tc1']:.1f} | "
                  f"reflections {sum(r['parsed'] for r in reflections)}/{len(reflections)} with lessons {len(useful)} | "
                  f"ops ok {ops_ok}/{len(cur.get('ops', []))} pruned {len(removed)} | playbook {len(pb)} bullets "
                  f"{pb.chars()} chars | {step_rec['seconds']}", flush=True)
            st["step"] = step + 1
            save_state()
            if st["step"] % eval_every == 0 or st["step"] == total_steps:
                evaluate(st["step"])
    finally:
        pool.close()

    pb.save(out / "final_playbook.json")
    summary = {"fold": args.fold, "model": cfg.key, "reflector": args.refl_model, "train": len(train),
               "val": len(val), "steps": total_steps, "evals": st["evals"], "best": st["best"]}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="kimina-7b", choices=sorted(CONFIGS), help="generator (E2 config: prompt + sampling)")
    ap.add_argument("--refl-model", default="qwen3-8b", choices=sorted(CONFIGS), help="reflector + curator (sampling)")
    ap.add_argument("--fold", type=int, required=True)
    ap.add_argument("--folds", default="experiments/e4/folds.json")
    ap.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--initial-playbook", default=None, help=".json or hand-written .md")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--split-seed", type=int, default=0)
    ap.add_argument("--val-frac", type=float, default=0.25)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch", type=int, default=16, help="problems per step")
    ap.add_argument("--n-train", type=int, default=4, help="samples per problem per step")
    ap.add_argument("--n-val", type=int, default=4, help="samples per validation problem")
    ap.add_argument("--eval-every", type=int, default=0, help="steps between validation runs (0: once per epoch)")
    ap.add_argument("--max-lessons", type=int, default=2)
    ap.add_argument("--max-adds", type=int, default=4, help="ADD operations per curator call")
    ap.add_argument("--budget-chars", type=int, default=6000, help="playbook size limit (~1.5k tokens)")
    ap.add_argument("--limit", type=int, default=None, help="smoke test: first N training problems")
    ap.add_argument("--gen-base-url", default="http://localhost:8000/v1")
    ap.add_argument("--gen-served-name", default=None)
    ap.add_argument("--refl-base-url", default="http://localhost:8001/v1")
    ap.add_argument("--refl-served-name", default=None)
    ap.add_argument("--refl-max-tokens", type=int, default=12000)
    ap.add_argument("--concurrency", type=int, default=64)
    ap.add_argument("--workers", type=int, default=8, help="Lean REPL processes (~4-5 GB RAM each)")
    ap.add_argument("--timeout", type=int, default=120, help="seconds per Lean call (doubled on the retry)")
    ap.add_argument("--warmup-timeout", type=int, default=3600)
    add_lean_args(ap)
    run(ap.parse_args())


if __name__ == "__main__":
    main()
