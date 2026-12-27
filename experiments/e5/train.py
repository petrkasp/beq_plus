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

Ablations (see README, "Follow-up runs"): `--n-train N` uses the first N training rows after the seeded
shuffle, so smaller sets are nested in larger ones; `--source herald|numina_human` keeps one source;
`--drop-augmented` leaves out Herald's machine-made competition statements;
`--lean-only` hides the informal statement and the theorem name from the prompt, so the model sees the same
Lean code but nothing to translate. `--val-ids` fixes the held-out rows (E5a's), so that eval losses are
comparable between runs.

Resumes from the last checkpoint in --out. Writes the LoRA adapter to <out>/adapter.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
from pathlib import Path

from experiments.e2.models import Problem, qwen3_messages

BASE = "Qwen/Qwen3-8B"


def answer_text(formal_stmt: str) -> str:
    return f"```lean4\n{formal_stmt.strip()}\n```"


LEAN_ONLY_PROMPT = """Write a single Lean 4 theorem statement using Mathlib.

The theorem will be checked in exactly this context:
```lean4
{header}
```

Requirements:
- Use the theorem name `X`.
- Do not prove it: end the statement with `:= by sorry`.
- Do not repeat the imports or the context; output only the theorem.
- Put the final theorem in a single ```lean4 code block at the end of your answer."""


def build_example(tok, row: dict, max_len: int, lean_only: bool = False) -> dict | None:
    formal = row["formal_stmt"]
    if lean_only:
        messages = [{"role": "user", "content": LEAN_ONLY_PROMPT.format(header=row["header"].strip())}]
        formal = re.sub(r"\btheorem\s+\S+", "theorem X", formal, count=1)  # names describe the content
    else:
        messages = qwen3_messages(Problem(name=row["name"], informal_stmt=row["informal_stmt"],
                                          header=row["header"], helper=""))
    prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    completion = answer_text(formal) + tok.eos_token + "\n"  # eos = <|im_end|>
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
    ap.add_argument("--n-train", type=int, default=None, help="use the first N training rows after the shuffle")
    ap.add_argument("--source", default=None, help="train on rows of this source only")
    ap.add_argument("--drop-augmented", action="store_true",
                    help="leave out Herald's extract_aug_* rows (competition problems formalized by a model)")
    ap.add_argument("--lean-only", action="store_true", help="hide what is to be translated (control)")
    ap.add_argument("--val-ids", default=None, help="JSON list of row ids to hold out instead of --val-frac")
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
    if args.val_ids:
        held_out = set(json.loads(Path(args.val_ids).read_text()))
        val_rows, train_rows = [r for r in rows if r["id"] in held_out], [r for r in rows if r["id"] not in held_out]
    else:
        n_val = max(1, int(len(rows) * args.val_frac))
        val_rows, train_rows = rows[:n_val], rows[n_val:]
    if args.source:
        train_rows = [r for r in train_rows if r["source"] == args.source]
    if args.drop_augmented:
        train_rows = [r for r in train_rows if not r["name"].startswith("extract_aug_")]
    train_rows = train_rows[: args.n_train]
    dropped = 0

    def examples(rs: list[dict], lean_only: bool) -> list[dict]:
        nonlocal dropped
        out = [{**e, "id": r["id"]} for r in rs if (e := build_example(tok, r, args.max_len, lean_only))]
        dropped += len(rs) - len(out)
        return out

    # The held-out loss is always on the translation task, also for the --lean-only control.
    val, train = examples(val_rows, False), examples(train_rows, args.lean_only)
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
