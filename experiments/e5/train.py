"""E5a: QLoRA fine-tune of Qwen3-8B on public informal -> Lean 4 statement pairs.

Format: one user turn with E2's Qwen3 instruction (`experiments.e2.models.QWEN_INSTRUCTION`:
the Lean context the statement is checked in, the theorem name, the informal statement), in
non-thinking mode; the answer is the theorem in a ```lean4 block, ending in `:= by sorry`.
Loss on the answer tokens only. The fine-tuned model is evaluated with exactly this prompt
(`models.py: qwen3-8b-e5a`), so the only thing that changes against the base Qwen3-8B
non-thinking run is the weights.

QLoRA: 4-bit NF4 base with double quantization, bf16 compute, LoRA r=64 / alpha=128 /
dropout 0.05 on all attention and MLP projections; AdamW (paged, 8-bit), lr 2e-4, cosine,
3% warmup, effective batch 64 sequences, 2 epochs; 1% of the data held out for eval loss.

  python -m experiments.e5.train --data data/e5/train.jsonl --out results/e5/train/e5a
Resumes from the last checkpoint in --out. Writes the LoRA adapter to <out>/adapter.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
from pathlib import Path

from experiments.e2.models import Problem, qwen3_messages

BASE = "Qwen/Qwen3-8B"


def answer_text(formal_stmt: str) -> str:
    return f"```lean4\n{formal_stmt.strip()}\n```"


def build_example(tok, row: dict, max_len: int) -> dict | None:
    p = Problem(name=row["name"], informal_stmt=row["informal_stmt"], header=row["header"], helper="")
    prompt = tok.apply_chat_template(qwen3_messages(p), tokenize=False, add_generation_prompt=True,
                                     enable_thinking=False)
    completion = answer_text(row["formal_stmt"]) + tok.eos_token + "\n"  # eos = <|im_end|>
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    c_ids = tok(completion, add_special_tokens=False)["input_ids"]
    if len(p_ids) + len(c_ids) > max_len:
        return None
    return {"input_ids": p_ids + c_ids, "labels": [-100] * len(p_ids) + c_ids}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=64)
    ap.add_argument("--alpha", type=int, default=128)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--batch", type=int, default=8, help="per-device micro batch")
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--val-frac", type=float, default=0.01)
    ap.add_argument("--limit", type=int, default=None, help="first N rows (smoke test)")
    ap.add_argument("--max-steps", type=int, default=-1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-4bit", action="store_true", help="bf16 LoRA instead of QLoRA")
    args = ap.parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                              DataCollatorForSeq2Seq, Trainer, TrainingArguments)
    from transformers.trainer_utils import get_last_checkpoint

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(args.base)
    text = gzip.open(args.data, "rt").read() if args.data.endswith(".gz") else Path(args.data).read_text()
    rows = [json.loads(l) for l in text.splitlines() if l.strip()][: args.limit]
    random.Random(args.seed).shuffle(rows)
    exs, dropped = [], 0
    for r in rows:
        e = build_example(tok, r, args.max_len)
        if e is None:
            dropped += 1
        else:
            exs.append({**e, "id": r["id"]})
    n_val = max(1, int(len(exs) * args.val_frac))
    val, train = exs[:n_val], exs[n_val:]
    n_tok = sum(len(e["input_ids"]) for e in train)
    info = {"n_rows": len(rows), "dropped_too_long": dropped, "n_train": len(train), "n_val": len(val),
            "train_tokens": n_tok, "args": vars(args)}
    (out / "data_info.json").write_text(json.dumps(info, indent=1))
    (out / "val_ids.json").write_text(json.dumps([e["id"] for e in val]))
    print(json.dumps(info, indent=1), flush=True)

    quant = None if args.no_4bit else BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16)
    model = AutoModelForCausalLM.from_pretrained(
        args.base, quantization_config=quant, torch_dtype=torch.bfloat16,
        attn_implementation="sdpa", device_map={"": 0} if torch.cuda.is_available() else None)
    model.config.use_cache = False
    if quant is not None:
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    else:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=args.alpha, lora_dropout=args.dropout, bias="none", task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    model.print_trainable_parameters()

    cols = ["input_ids", "labels"]
    train_ds = Dataset.from_list([{k: e[k] for k in cols} for e in train])
    val_ds = Dataset.from_list([{k: e[k] for k in cols} for e in val])
    targs = TrainingArguments(
        output_dir=str(out),
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.03,
        weight_decay=0.0,
        optim="paged_adamw_8bit" if torch.cuda.is_available() else "adamw_torch",
        bf16=torch.cuda.is_available(),
        logging_steps=10,
        eval_strategy="steps",
        eval_steps=100,
        save_strategy="steps",
        save_steps=100,
        save_total_limit=2,
        group_by_length=True,  # fewer pad tokens; lengths vary 150-2000
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        report_to=[],
        seed=args.seed,
        dataloader_num_workers=2,
    )
    trainer = Trainer(
        model=model, args=targs, train_dataset=train_ds, eval_dataset=val_ds,
        data_collator=DataCollatorForSeq2Seq(tok, padding=True, label_pad_token_id=-100, pad_to_multiple_of=8),
    )
    trainer.train(resume_from_checkpoint=get_last_checkpoint(str(out)))
    model.save_pretrained(out / "adapter")
    tok.save_pretrained(out / "adapter")
    metrics = trainer.evaluate()
    (out / "final_eval.json").write_text(json.dumps(metrics, indent=1))
    (out / "log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
