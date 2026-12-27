"""Rows and statement keys shared by the selection scripts. Nothing here knows about a benchmark or a model."""

from __future__ import annotations

import gzip
import json
import re


def read_rows(paths: list[str]) -> list[dict]:
    """Scored rows from (gzipped) JSONL; for a repeated sample the last row wins, so give re-check files last."""
    latest: dict = {}
    for p in paths:
        with (gzip.open(p, "rt", encoding="utf-8") if str(p).endswith(".gz") else open(p, encoding="utf-8")) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    latest[(r["id"], r["model"], r["seed"], r["sample_idx"])] = r
    return list(latest.values())


def statement_key(prediction: str) -> str:
    """The statement without comments, theorem name, proof and whitespace differences."""
    s = re.sub(r"/-.*?-/", " ", prediction or "", flags=re.S)
    s = re.sub(r"--.*", " ", s)
    s = re.sub(r":=\s*(by)?\s*(sorry)?\s*$", "", s.strip())
    # Keep anything before the theorem (`open ... in`, attributes): it can change the meaning.
    s = re.sub(r"\b(theorem|lemma|example)\s+[^\s:({\[⦃]+", "theorem ", s, count=1)
    return re.sub(r"\s+", " ", re.sub(r"\s*([()\[\]{}:,])\s*", r"\1", s)).strip()


def opens_key(row: dict) -> str:
    """The `open` lines the model wrote around its statement, as one string."""
    return "\n".join(row.get("model_opens") or [])
