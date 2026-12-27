"""Formalizer configurations for E2 (model families under one protocol).

Each config fixes the model's *native* prompt and recommended sampling
parameters from its model card, so that every model is run the way its
authors intended. What is shared across models (the "one protocol") is the
benchmark, the number of seeds and samples, the post-processing in
`extract.py`, and the scorer (BEq+ against ProofNet-Verified references).

Prompts were transcribed from the model cards (checked 2026-12-08). Before
the first real run, diff them against the cards once more; `generate.py`
stores every prompt it sends in the output so this can be audited later.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Problem:
    name: str
    informal_stmt: str
    header: str
    helper: str


@dataclass(frozen=True)
class FormalizerConfig:
    key: str
    hf_id: str
    build_messages: Callable[[Problem, bool], list[dict]]
    temperature: float
    top_p: float
    max_tokens: int
    top_k: int = -1
    # extra kwargs for tokenizer.apply_chat_template (e.g. Qwen3 thinking switch)
    chat_template_kwargs: dict = field(default_factory=dict)
    max_model_len: int = 32768
    # extra request fields for the openai backend only (e.g. reasoning_effort)
    api_params: dict = field(default_factory=dict)
    thinking: bool = False  # reasons before it answers (besides the models `generate.is_thinking` knows by name)
    notes: str = ""

    @property
    def prompt_has_context(self) -> bool:
        """Whether the first prompt already shows the Lean header and helper definitions."""
        return self.build_messages is qwen3_messages


def _helper_suffix(p: Problem) -> str:
    """Appended to native prompts only for the 21 rows whose reference uses helper defs."""
    if not p.helper.strip():
        return ""
    return (
        "\n\nThe following Lean definitions are already available and should be used:\n"
        f"```lean4\n{p.helper.strip()}\n```"
    )


def _context_block(p: Problem) -> str:
    ctx = p.header.strip()
    if p.helper.strip():
        ctx += "\n\n" + p.helper.strip()
    return ctx


# --- Kimina-Autoformalizer-7B -------------------------------------------------
# Card: system "You are an expert in mathematics and Lean 4.", user prompt asks to
# autoformalize "in Lean 4 with a header" under a given theorem name.
# Sampling: temperature 0.6, top_p 0.95, max_tokens 2048. Output: Lean code ending in `by sorry`.
def kimina_messages(p: Problem, with_context: bool) -> list[dict]:
    user = (
        "Please autoformalize the following problem in Lean 4 with a header. "
        f"Use the following theorem names: {p.name}.\n\n" + p.informal_stmt.strip()
    )
    user += _context_suffix(p) if with_context else _helper_suffix(p)
    return [
        {"role": "system", "content": "You are an expert in mathematics and Lean 4."},
        {"role": "user", "content": user},
    ]


# --- Goedel-Formalizer-V2-8B --------------------------------------------------
# Card: single user turn, "think before" instruction, answer in a ```lean4 block.
# Sampling: temperature 0.9, top_k 20, top_p 0.95, max_new_tokens 16384.
# (The card's string concatenation has no newline before the last sentence; we keep
# the newline, which is the evident intent. Note this in the thesis.)
def goedel_v2_messages(p: Problem, with_context: bool) -> list[dict]:
    user = (
        "Please autoformalize the following natural language problem statement in Lean 4. "
        f"Use the following theorem name: {p.name}\n"
        "The natural language statement is: \n"
        f"{p.informal_stmt.strip()}"
    )
    user += _context_suffix(p) if with_context else _helper_suffix(p)
    user += "\nThink before you provide the lean statement."
    return [{"role": "user", "content": user}]


# --- MathForm-8B --------------------------------------------------------------
# Card (checked 2026-12-27): one user turn, temperature 0.6, top_p 0.95, max_new_tokens 16384; top_k 20 is in its
# generation_config.json. Trained on FormalVerse, which contains ProofNet problems (data/fate/formalverse_overlap.json):
# use it on FATE only.
def mathform_messages(p: Problem, with_context: bool) -> list[dict]:
    user = (
        "Please convert the following informal math problem to a formal one in Lean 4 with a header. "
        f"Use the following theorem names: {p.name}.\n\n" + p.informal_stmt.strip()
    )
    user += _context_suffix(p) if with_context else _helper_suffix(p)
    return [{"role": "user", "content": user}]


# --- Qwen3-8B (general model) -------------------------------------------------
# No native formalization prompt, so we write one and always show the exact
# Lean context (header + helper) the statement will be checked in.
# Thinking mode, Qwen's recommended sampling: T 0.6, top_p 0.95, top_k 20.
QWEN_INSTRUCTION = """Translate the following natural-language mathematical statement into a single Lean 4 theorem statement using Mathlib.

The theorem will be checked in exactly this context:
```lean4
{context}
```

Requirements:
- Use the theorem name `{name}`.
- Do not prove it: end the statement with `:= by sorry`.
- Do not repeat the imports or the context; output only the theorem.
- Put the final theorem in a single ```lean4 code block at the end of your answer.

Statement:
{informal}"""


def qwen3_messages(p: Problem, with_context: bool = True) -> list[dict]:
    # Qwen3 always gets the context: without it a general model has no way to know the conventions.
    return [
        {
            "role": "user",
            "content": QWEN_INSTRUCTION.format(
                context=_context_block(p), name=p.name, informal=p.informal_stmt.strip()
            ),
        }
    ]


def _context_suffix(p: Problem) -> str:
    """Ablation (`--with-context`): show trained formalizers the full Lean context too."""
    return (
        "\n\nThe statement will be checked in the following Lean context; do not repeat it:\n"
        f"```lean4\n{_context_block(p)}\n```"
    )


CONFIGS: dict[str, FormalizerConfig] = {
    "kimina-7b": FormalizerConfig(
        key="kimina-7b",
        hf_id="AI-MO/Kimina-Autoformalizer-7B",
        build_messages=kimina_messages,
        temperature=0.6,
        top_p=0.95,
        max_tokens=2048,
        max_model_len=8192,
        notes="Qwen2.5-7B based; no thinking.",
    ),
    "goedel-v2-8b": FormalizerConfig(
        key="goedel-v2-8b",
        hf_id="Goedel-LM/Goedel-Formalizer-V2-8B",
        build_messages=goedel_v2_messages,
        temperature=0.9,
        top_p=0.95,
        top_k=20,
        max_tokens=16384,
        notes="Qwen3-8B based; thinks before answering.",
    ),
    "mathform-8b": FormalizerConfig(
        key="mathform-8b",
        hf_id="openbmb/MathForm-8B",
        build_messages=mathform_messages,
        temperature=0.6,
        top_p=0.95,
        top_k=20,
        max_tokens=16384,
        notes="Qwen3-8B based, SFT + RL on FormalVerse; chat template of Qwen3 in thinking mode.",
    ),
    "qwen3-8b": FormalizerConfig(
        key="qwen3-8b",
        hf_id="Qwen/Qwen3-8B",
        build_messages=qwen3_messages,
        temperature=0.6,
        top_p=0.95,
        top_k=20,
        max_tokens=16384,
        chat_template_kwargs={"enable_thinking": True},
        notes="General model, thinking mode.",
    ),
    "qwen3-8b-nothink": FormalizerConfig(
        key="qwen3-8b-nothink",
        hf_id="Qwen/Qwen3-8B",
        build_messages=qwen3_messages,
        temperature=0.7,
        top_p=0.8,
        top_k=20,
        max_tokens=4096,
        chat_template_kwargs={"enable_thinking": False},
        notes="Optional cheap variant; Qwen's recommended non-thinking sampling.",
    ),
    # Strong general model, served by an API (e-INFRA CZ: experiments/strong/README.md). Same prompt as
    # Qwen3-8B. Sampling: OpenAI's recommendation for gpt-oss (T 1.0, top_p 1.0), default reasoning effort.
    "gpt-oss-120b": FormalizerConfig(
        key="gpt-oss-120b",
        hf_id="openai/gpt-oss-120b",
        build_messages=qwen3_messages,
        temperature=1.0,
        top_p=1.0,
        max_tokens=32768,
        max_model_len=131072,
        api_params={"reasoning_effort": "medium"},
        thinking=True,
        notes="Strong general model through an API; reasoning effort medium.",
    ),
    "qwen3-8b-e5a": FormalizerConfig(
        key="qwen3-8b-e5a",
        hf_id="Qwen/Qwen3-8B",
        build_messages=qwen3_messages,
        temperature=0.7,
        top_p=0.8,
        top_k=20,
        max_tokens=2048,
        max_model_len=8192,
        chat_template_kwargs={"enable_thinking": False},
        notes="E5a: Qwen3-8B + QLoRA adapter (generate.py --lora DIR), trained on this exact prompt in "
        "non-thinking mode; sampling = Qwen's non-thinking recommendation, as qwen3-8b-nothink.",
    ),
}
