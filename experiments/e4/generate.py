"""E4 evaluation: sample from a formalizer with a learned playbook on one held-out fold.

Same as E2's generation (offline vLLM, native prompt, model-card sampling, n samples per
problem, request seeds from `e2.generate.request_seed` with the problem's index in the full
dataset), except that the playbook is appended to the prompt and only the fold's problems
are generated. Rows go to `score.py` / `e2/run_score.pbs` unchanged.

    python -m experiments.e4.generate --model kimina-7b --seed 0 --fold 0 \
        --playbook results/e4/train/kimina-7b_f0/best_playbook.json \
        --out results/e4/generated/kimina-7b+ace_f0_s0.jsonl
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from ..e2.generate import _gpu_name, load_problems, postprocess, request_seed
from ..e2.models import CONFIGS
from ..e3.formalizers import add_api_args, chat_cached, make_formalizer
from ..e3.loop import turn_seed
from .folds import load_folds
from .playbook import Playbook
from .prompts import inject_playbook


def generate_api(args, cfg, probs, idx, pb_text: str, run_name: str) -> None:
    """One request per sample, with the same seeds as turn 0 of the E3 loop: without a playbook the
    requests are identical to that turn's, so the two arms differ only in the playbook."""
    keys = [(p, j) for p in probs for j in range(args.n)]
    convs = [inject_playbook(cfg.build_messages(p, False), pb_text) for p, _ in keys]
    seeds = [turn_seed(args.seed, idx[p.name], j, 0) for p, j in keys]
    t0 = time.time()
    comps = chat_cached(lambda: make_formalizer(args, args.seed), convs, seeds, args.gen_cache)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for (p, j), c in zip(keys, comps):
            f.write(json.dumps({
                "id": p.name, "model": run_name, "hf_id": cfg.hf_id, "seed": args.seed, "sample_idx": j,
                "fold": args.fold, **postprocess(cfg, c.text, c.finish_reason), "raw_output": c.text,
                "finish_reason": c.finish_reason, "prompt_tokens": c.prompt_tokens,
                "completion_tokens": c.completion_tokens}, ensure_ascii=False) + "\n")
    meta = {"model": run_name, "hf_id": cfg.hf_id, "seed": args.seed, "fold": args.fold, "n": args.n,
            "n_problems": len(probs), "playbook": args.playbook, "playbook_chars": len(pb_text),
            "wall_seconds": time.time() - t0, "base_url": args.base_url, "api_params": cfg.api_params}
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="kimina-7b", choices=sorted(CONFIGS))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--fold", type=int, default=None, help="only this fold's problems (default: all)")
    ap.add_argument("--folds", default="experiments/e4/folds.json")
    ap.add_argument("--playbook", default=None, help="playbook .json/.md; none = the E2 prompt exactly")
    ap.add_argument("--tag", default="ace", help="model name suffix: <model>+<tag>")
    ap.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--model-path", default=None)
    ap.add_argument("--gpu-mem", type=float, default=0.90)
    ap.add_argument("--backend", choices=("vllm", "openai"), default="vllm")
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--served-model-name", default=None)
    ap.add_argument("--api-key-env", default="OPENAI_API_KEY")
    ap.add_argument("--gen-cache", default=None, help="openai backend: store answers here and reuse them on resume")
    add_api_args(ap)
    args = ap.parse_args()

    cfg = CONFIGS[args.model]
    all_probs = load_problems(args.dataset)
    idx = {p.name: i for i, p in enumerate(all_probs)}
    probs = all_probs
    if args.fold is not None:
        folds = load_folds(args.folds)
        probs = [p for p in all_probs if folds.get(p.name) == args.fold]
    probs = probs[: args.limit] if args.limit else probs
    pb_text = Playbook.load(args.playbook).render() if args.playbook else ""
    run_name = f"{cfg.key}+{args.tag}"
    if args.backend == "openai":
        return generate_api(args, cfg, probs, idx, pb_text, run_name)

    from vllm import LLM, SamplingParams

    llm = LLM(model=args.model_path or cfg.hf_id, seed=args.seed, max_model_len=cfg.max_model_len,
              gpu_memory_utilization=args.gpu_mem, trust_remote_code=True)
    tok = llm.get_tokenizer()
    prompts = [tok.apply_chat_template(inject_playbook(cfg.build_messages(p, False), pb_text), tokenize=False,
                                       add_generation_prompt=True, **cfg.chat_template_kwargs) for p in probs]
    params = [SamplingParams(n=args.n, temperature=cfg.temperature, top_p=cfg.top_p, top_k=cfg.top_k,
                             max_tokens=cfg.max_tokens, seed=request_seed(args.seed, idx[p.name])) for p in probs]
    t0 = time.time()
    outs = llm.generate(prompts, params)
    wall = time.time() - t0

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for p, prompt, res in zip(probs, prompts, outs):
            for j, o in enumerate(res.outputs):
                f.write(json.dumps({
                    "id": p.name, "model": run_name, "hf_id": cfg.hf_id, "seed": args.seed, "sample_idx": j,
                    "fold": args.fold, **postprocess(cfg, o.text, o.finish_reason), "raw_output": o.text,
                    "finish_reason": o.finish_reason, "prompt_tokens": len(res.prompt_token_ids or []),
                    "completion_tokens": len(o.token_ids), "prompt": prompt if j == 0 else None,
                }, ensure_ascii=False) + "\n")
    meta = {"model": run_name, "hf_id": cfg.hf_id, "seed": args.seed, "fold": args.fold, "n": args.n,
            "n_problems": len(probs), "playbook": args.playbook, "playbook_chars": len(pb_text),
            "wall_seconds": wall, "gpu": _gpu_name()}
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
