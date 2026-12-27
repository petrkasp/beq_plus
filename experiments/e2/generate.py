# /// script
# requires-python = ">=3.10"
# dependencies = ["vllm>=0.10", "transformers"]
# ///
"""E2 generation: sample formalizations from one model for one seed with vLLM.

Writes one JSONL row per sample in the format the Lean 4.28 harness
(`score.py`) reads: id, model, seed, sample_idx, prediction, raw_output,
plus bookkeeping fields (prompt, tokens, finish_reason, ...).

Example:
    python -m experiments.e2.generate --model kimina-7b --seed 0 \
        --dataset data/proofnet-verified-4.28.jsonl --out results/e2/kimina-7b_s0.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from .extract import extract_statement
from .models import CONFIGS, FormalizerConfig, Problem


def load_problems(path: str | Path, limit: int | None = None) -> list[Problem]:
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    probs = [
        Problem(
            name=r["name"],
            informal_stmt=r["informal_stmt"],
            header=r.get("header", "") or "",
            helper=r.get("helper", "") or "",
        )
        for r in rows
    ]
    return probs[:limit] if limit else probs


def request_seed(seed: int, problem_idx: int) -> int:
    """Deterministic per-request seed, so a (model, seed) run is reproducible and resumable."""
    return (seed * 1_000_003 + problem_idx) % (2**31 - 1)


def build_prompt(tokenizer, cfg: FormalizerConfig, p: Problem, with_context: bool) -> str:
    return tokenizer.apply_chat_template(
        cfg.build_messages(p, with_context),
        tokenize=False,
        add_generation_prompt=True,
        **cfg.chat_template_kwargs,
    )


def is_thinking(cfg: FormalizerConfig) -> bool:
    return cfg.key.startswith(("goedel", "mathform")) or cfg.chat_template_kwargs.get("enable_thinking", False)


def postprocess(cfg: FormalizerConfig, text: str, finish_reason: str | None) -> dict:
    truncated = finish_reason == "length"
    # A thinking model cut off before `</think>` has not given an answer yet: don't
    # mine a draft theorem out of its reasoning.
    if is_thinking(cfg) and "</think>" not in text and truncated:
        return {"prediction": None, "model_opens": [], "n_aux_decls": 0, "used_fence": False, "truncated": True}
    ex = extract_statement(text)
    return {
        "prediction": ex.prediction,
        "model_opens": ex.model_opens,
        "n_aux_decls": ex.n_aux_decls,
        "used_fence": ex.used_fence,
        "truncated": truncated,
    }


def _gpu_name() -> str | None:
    try:
        import torch

        return torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, choices=sorted(CONFIGS))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--dataset", default="data/proofnet_verified/proofnet-verified-4.28.jsonl",
                    help="ProofNet-Verified 4.28 JSONL (shipped with the harness)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=8, help="samples per problem")
    ap.add_argument("--limit", type=int, default=None, help="first N problems only (smoke test)")
    ap.add_argument("--with-context", action="store_true", help="ablation: show header+helper to trained formalizers")
    ap.add_argument("--model-path", default=None, help="local weights dir (default: HF id)")
    ap.add_argument("--tensor-parallel", type=int, default=1)
    ap.add_argument("--gpu-mem", type=float, default=0.90)
    ap.add_argument("--lora", default=None, help="LoRA adapter dir (E5a fine-tune), applied with vLLM's LoRA support")
    ap.add_argument("--run-name", default=None, help="`model` field of the rows (default: --model); names adapter variants")
    ap.add_argument("--max-lora-rank", type=int, default=64)
    args = ap.parse_args()

    from vllm import LLM, SamplingParams  # imported here so the rest is testable without a GPU

    cfg = CONFIGS[args.model]
    if args.model.endswith("-e5a") and not args.lora:
        ap.error(f"{args.model} needs --lora (the fine-tuned adapter)")
    run_name = (args.run_name or cfg.key) + ("+ctx" if args.with_context else "")
    problems = load_problems(args.dataset, args.limit)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    llm = LLM(
        model=args.model_path or cfg.hf_id,
        seed=args.seed,
        max_model_len=cfg.max_model_len,
        tensor_parallel_size=args.tensor_parallel,
        gpu_memory_utilization=args.gpu_mem,
        trust_remote_code=True,
        **({"enable_lora": True, "max_lora_rank": args.max_lora_rank} if args.lora else {}),
    )
    lora_req = None
    if args.lora:
        from vllm.lora.request import LoRARequest

        lora_req = LoRARequest("adapter", 1, str(Path(args.lora).resolve()))
    tok = llm.get_tokenizer()
    prompts = [build_prompt(tok, cfg, p, args.with_context) for p in problems]
    params = [
        SamplingParams(
            n=args.n,
            temperature=cfg.temperature,
            top_p=cfg.top_p,
            top_k=cfg.top_k,
            max_tokens=cfg.max_tokens,
            seed=request_seed(args.seed, i),
        )
        for i in range(len(problems))
    ]

    t0 = time.time()
    outputs = llm.generate(prompts, params, lora_request=lora_req)
    wall = time.time() - t0

    n_rows = 0
    with out.open("w") as f:
        for p, prompt, res in zip(problems, prompts, outputs):
            for j, o in enumerate(res.outputs):
                row = {
                    "id": p.name,
                    "model": run_name,
                    "hf_id": cfg.hf_id,
                    "seed": args.seed,
                    "sample_idx": j,
                    "with_context": args.with_context,
                    **postprocess(cfg, o.text, o.finish_reason),
                    "raw_output": o.text,
                    "finish_reason": o.finish_reason,
                    "prompt_tokens": len(res.prompt_token_ids or []),
                    "completion_tokens": len(o.token_ids),
                    "prompt": prompt if j == 0 else None,
                }
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                n_rows += 1

    meta = {
        "model": run_name,
        "hf_id": cfg.hf_id,
        "seed": args.seed,
        "n": args.n,
        "n_problems": len(problems),
        "n_rows": n_rows,
        "wall_seconds": wall,
        "sampling": {
            "temperature": cfg.temperature,
            "top_p": cfg.top_p,
            "top_k": cfg.top_k,
            "max_tokens": cfg.max_tokens,
            **cfg.chat_template_kwargs,
        },
        "with_context": args.with_context,
        "lora": args.lora,
        # wall time depends on the GPU (2-3x between cards seen on MetaCentrum), so record it;
        # generated tokens are the hardware-independent cost metric
        "gpu": _gpu_name(),
        "host": os.uname().nodename,
    }
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
