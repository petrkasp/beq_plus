"""Generation in chunks with every answer stored at once, so a stopped run continues where it was.

An answer is found again by a hash of its request (conversation or prompt, and seed). Seeds are per request,
so neither the chunks nor a restart change which sample a request gets.
"""

from __future__ import annotations

import hashlib
import json
from typing import Callable, Iterable

from parallel import iter_jsonl, open_append


def request_key(item) -> str:
    return hashlib.sha256(json.dumps(item, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


def cached(items: list, generate: Callable[[list], Iterable[dict]], path: str | None, chunk: int = 256) -> list[dict]:
    """[answer of item for item in items]. `generate(items)` makes the missing ones; it is not called when
    nothing is missing. If it is a generator, every answer is stored as soon as it is yielded.
    path=None: no storing, one batch."""
    if path is None:
        return list(generate(items)) if items else []
    try:
        have = {r["request"]: r["answer"] for r in iter_jsonl(path)}
    except FileNotFoundError:
        have = {}
    keys = [request_key(i) for i in items]
    todo = list({k: i for k, i in zip(keys, items) if k not in have}.items())
    if items:
        print(f"{path}: {len(items) - sum(k not in have for k in keys)} of {len(items)} answers stored", flush=True)
    for n in range(0, len(todo), chunk):
        part = todo[n:n + chunk]
        answers = generate([i for _, i in part])
        with open_append(path) as f:
            for (k, _), a in zip(part, answers, strict=True):
                have[k] = a
                f.write(json.dumps({"request": k, "answer": a}, ensure_ascii=False) + "\n")
                f.flush()
        print(f"{path}: {n + len(part)} of {len(todo)} generated in this run", flush=True)
    return [have[k] for k in keys]
