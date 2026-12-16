"""The playbook: a list of short, sectioned bullets that is pasted into the formalizer's prompt.

Follows ACE (Zhang et al., "Agentic Context Engineering", 2025): the context is a set of
itemised bullets, each with an id and helpful/harmful counters, updated by small *deltas*
(ADD / EDIT / REMOVE) instead of being rewritten as a whole, which avoids "context collapse".
Grow-and-refine is done here deterministically: near-duplicate ADDs are dropped, bullets that
were tagged harmful clearly more often than helpful are removed, and the playbook is pruned
to a character budget by score.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field

SECTIONS = [
    "Mathlib names and API (Lean 4.28)",
    "Types, coercions and casts",
    "Encoding mathematical notions",
    "Faithfulness to the informal statement",
    "Lean syntax",
]
MAX_BULLET_CHARS = 400
DUP_JACCARD = 0.75
HARMFUL_MARGIN = 3  # remove a bullet once harmful >= helpful + HARMFUL_MARGIN


def mentions_reference(text: str) -> bool:
    """True for advice that only makes sense next to the reference formalization, which the formalizer never
    sees (smoke job 26530927: "Match the conclusion structure of the reference formalization")."""
    return "reference" in (text or "").lower()


@dataclass
class Bullet:
    id: str
    section: str
    content: str
    helpful: int = 0
    harmful: int = 0
    added_step: int = 0

    @property
    def score(self) -> int:
        return self.helpful - self.harmful


def _tokens(text: str) -> set[str]:
    return {t.strip(".'") for t in re.findall(r"[\w.']+", text.lower())} - {""}


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def normalize_section(section: str | None) -> str:
    """Map a free-form section name from the curator onto SECTIONS (fallback: the last one)."""
    s = (section or "").strip().lower()
    for name in SECTIONS:
        if s == name.lower():
            return name
    best, best_j = SECTIONS[-1], 0.0
    for name in SECTIONS:
        j = jaccard(s, name)
        if j > best_j:
            best, best_j = name, j
    return best


@dataclass
class Playbook:
    bullets: list[Bullet] = field(default_factory=list)
    next_id: int = 1

    # ---------------------------------------------------------------- rendering
    def render(self, with_ids: bool = False, with_counts: bool = False) -> str:
        """Markdown. The formalizer sees plain bullets; reflector/curator see ids (and counts)."""
        lines = []
        for sec in SECTIONS:
            items = [b for b in self.bullets if b.section == sec]
            if not items:
                continue
            lines.append(f"## {sec}")
            for b in items:
                tag = ""
                if with_ids:
                    tag = f"[{b.id}" + (f" +{b.helpful}/-{b.harmful}" if with_counts else "") + "] "
                lines.append(f"- {tag}{b.content}")
            lines.append("")
        return "\n".join(lines).strip()

    def __len__(self) -> int:
        return len(self.bullets)

    def chars(self) -> int:
        return len(self.render())

    def get(self, bid: str) -> Bullet | None:
        return next((b for b in self.bullets if b.id == bid), None)

    def stats(self) -> dict:
        return {
            "bullets": len(self.bullets),
            "chars": self.chars(),
            "per_section": {s: sum(b.section == s for b in self.bullets) for s in SECTIONS},
        }

    # ---------------------------------------------------------------- deltas
    def add(self, section: str, content: str, step: int = 0) -> tuple[Bullet | None, str]:
        content = " ".join((content or "").split())
        if not content:
            return None, "empty"
        if len(content) > MAX_BULLET_CHARS:
            return None, "too_long"
        for b in self.bullets:
            if jaccard(b.content, content) >= DUP_JACCARD:
                return None, f"duplicate_of:{b.id}"
        b = Bullet(f"b{self.next_id:04d}", normalize_section(section), content, added_step=step)
        self.next_id += 1
        self.bullets.append(b)
        return b, "ok"

    def apply(self, ops: list[dict], step: int = 0, max_adds: int | None = None) -> list[dict]:
        """Apply curator operations; returns one log record per operation (with its outcome).

        EDIT and REMOVE reach only bullets that existed before this call, i.e. the ones the curator was
        shown: it cannot know the ids its own ADDs get, so an EDIT/REMOVE that names one of those is a
        guess (smoke job 26530927: a REMOVE copied from the prompt's example deleted a fresh ADD). ADD and
        EDIT refuse text that mentions the reference ("mentions_reference"): the formalizer never sees one."""
        log = []
        n_adds = 0
        shown = {b.id for b in self.bullets}
        for op in ops or []:
            if not isinstance(op, dict):
                log.append({"op": op, "result": "malformed"})
                continue
            kind = str(op.get("op") or op.get("type") or "").upper()
            rec = dict(op)
            if kind == "ADD":
                if max_adds is not None and n_adds >= max_adds:
                    rec["result"] = "over_add_limit"
                elif mentions_reference(str(op.get("content") or "")):
                    rec["result"] = "mentions_reference"
                else:
                    b, res = self.add(op.get("section", ""), op.get("content", ""), step)
                    rec["result"] = res
                    if b:
                        rec["id"] = b.id
                        n_adds += 1
            elif kind == "EDIT":
                bid = str(op.get("id") or op.get("bullet_id"))
                b = self.get(bid) if bid in shown else None
                content = " ".join(str(op.get("content") or "").split())
                if b is None:
                    rec["result"] = "unknown_id"
                elif not content or len(content) > MAX_BULLET_CHARS:
                    rec["result"] = "bad_content"
                elif mentions_reference(content):
                    rec["result"] = "mentions_reference"
                else:
                    b.content = content
                    rec["result"] = "ok"
            elif kind == "REMOVE":
                bid = str(op.get("id") or op.get("bullet_id"))
                b = self.get(bid) if bid in shown else None
                if b is None:
                    rec["result"] = "unknown_id"
                else:
                    self.bullets.remove(b)
                    rec["result"] = "ok"
            else:
                rec["result"] = "unknown_op"
            log.append(rec)
        return log

    def tag(self, tags: list[dict]) -> int:
        """Reflector bullet tags -> counters. Returns how many tags were applied."""
        n = 0
        for t in tags or []:
            if not isinstance(t, dict):
                continue
            b = self.get(str(t.get("id") or t.get("bullet_id")))
            tag = str(t.get("tag", "")).lower()
            if b is None or tag not in ("helpful", "harmful"):
                continue
            if tag == "helpful":
                b.helpful += 1
            else:
                b.harmful += 1
            n += 1
        return n

    def refine(self, max_chars: int) -> list[str]:
        """Drop clearly harmful bullets, then the lowest-scoring (oldest first) until under budget."""
        removed = []
        for b in list(self.bullets):
            if b.harmful >= b.helpful + HARMFUL_MARGIN:
                self.bullets.remove(b)
                removed.append(b.id)
        while self.bullets and self.chars() > max_chars:
            worst = min(self.bullets, key=lambda b: (b.score, b.added_step))
            self.bullets.remove(worst)
            removed.append(worst.id)
        return removed

    # ---------------------------------------------------------------- io
    def to_dict(self) -> dict:
        return {"next_id": self.next_id, "bullets": [asdict(b) for b in self.bullets]}

    @classmethod
    def from_dict(cls, d: dict) -> "Playbook":
        return cls([Bullet(**b) for b in d.get("bullets", [])], d.get("next_id", 1))

    def save(self, path) -> None:
        from pathlib import Path

        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
        p.with_suffix(".md").write_text(self.render(with_ids=True, with_counts=True) + "\n")

    @classmethod
    def load(cls, path) -> "Playbook":
        """A saved .json playbook, or a hand-written markdown file (`## Section` + `- bullet` lines)."""
        from pathlib import Path

        text = Path(path).read_text()
        if str(path).endswith(".json"):
            return cls.from_dict(json.loads(text))
        pb, section = cls(), SECTIONS[-1]
        for line in text.splitlines():
            if line.startswith("## "):
                section = normalize_section(line[3:])
            elif line.lstrip().startswith("- "):
                content = re.sub(r"^\[[^\]]*\]\s*", "", line.lstrip()[2:])
                pb.add(section, content)
        return pb
