"""Pluggable formalizers for the E3 loop.

A formalizer turns a batch of chat conversations into one completion each. The loop
never cares which backend produced the text, so the same driver runs:

* ``vllm``:   an E2 model (`experiments/e2/models.py` CONFIGS) in-process with vLLM,
              using that model's native prompt and recommended sampling. Default.
* ``openai``: any OpenAI-compatible chat endpoint (a separate `vllm serve`, the HF
              router, an API model). Prompts still come from an E2 config.
* ``scripted``: canned answers, for tests and the Lean-only smoke test (no GPU).

Adding a model = adding a `FormalizerConfig` to the E2 CONFIGS; adding a backend =
a class with ``chat(conversations, seeds) -> list[Completion]``.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Protocol

from ..e2.models import CONFIGS, FormalizerConfig


@dataclass
class Completion:
    text: str
    finish_reason: str | None
    prompt_tokens: int = 0
    completion_tokens: int = 0


class Formalizer(Protocol):
    cfg: FormalizerConfig

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]: ...


class VLLMFormalizer:
    """In-process vLLM. Each conversation gets one sample with its own seed."""

    def __init__(self, cfg: FormalizerConfig, engine_seed: int, model_path: str | None = None,
                 tensor_parallel: int = 1, gpu_mem: float = 0.90):
        from vllm import LLM  # imported here so the rest is importable without a GPU

        self.cfg = cfg
        self.llm = LLM(
            model=model_path or cfg.hf_id,
            seed=engine_seed,
            max_model_len=cfg.max_model_len,
            tensor_parallel_size=tensor_parallel,
            gpu_memory_utilization=gpu_mem,
            trust_remote_code=True,
        )
        self.tok = self.llm.get_tokenizer()

    def render(self, conv: list[dict]) -> str:
        return self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True,
                                            **self.cfg.chat_template_kwargs)

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]:
        from vllm import SamplingParams

        cfg = self.cfg
        prompts = [self.render(c) for c in conversations]
        lens = [len(self.tok(p, add_special_tokens=False).input_ids) for p in prompts]
        params = [
            SamplingParams(
                n=1, temperature=cfg.temperature, top_p=cfg.top_p, top_k=cfg.top_k, seed=s,
                # repair turns carry history: never ask for more than the context has left
                max_tokens=max(16, min(cfg.max_tokens, cfg.max_model_len - n - 8)),
            )
            for s, n in zip(seeds, lens)
        ]
        outs = self.llm.generate(prompts, params)
        return [
            Completion(o.outputs[0].text, o.outputs[0].finish_reason,
                       len(o.prompt_token_ids or []), len(o.outputs[0].token_ids))
            for o in outs
        ]


class OpenAIFormalizer:
    """OpenAI-compatible chat endpoint (e.g. `vllm serve`, HF router, API model)."""

    def __init__(self, cfg: FormalizerConfig, base_url: str, model_name: str | None = None,
                 api_key_env: str = "OPENAI_API_KEY", concurrency: int = 32):
        from openai import OpenAI

        self.cfg = cfg
        self.model_name = model_name or cfg.hf_id
        self.client = OpenAI(base_url=base_url, api_key=os.environ.get(api_key_env, "EMPTY"))
        self.concurrency = concurrency

    def _one(self, conv: list[dict], seed: int) -> Completion:
        cfg = self.cfg
        extra = {}
        if cfg.top_k > 0:
            extra["top_k"] = cfg.top_k  # vLLM server extension; ignored or rejected elsewhere
        if cfg.chat_template_kwargs:
            extra["chat_template_kwargs"] = cfg.chat_template_kwargs
        r = self.client.chat.completions.create(
            model=self.model_name, messages=conv, temperature=cfg.temperature, top_p=cfg.top_p,
            max_tokens=cfg.max_tokens, seed=seed, extra_body=extra or None,
        )
        ch = r.choices[0]
        text = ch.message.content or ""
        reasoning = getattr(ch.message, "reasoning_content", None) or (ch.message.model_extra or {}).get("reasoning")
        if reasoning:  # keep the same shape as in-process output so extraction is identical
            text = f"<think>{reasoning}</think>{text}"
        u = r.usage
        return Completion(text, ch.finish_reason, getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]:
        with ThreadPoolExecutor(self.concurrency) as ex:
            return list(ex.map(self._one, conversations, seeds))


class ScriptedFormalizer:
    """Answers from a function `(conversation, seed) -> text`. No model; for tests and smoke runs."""

    def __init__(self, cfg: FormalizerConfig, answer: Callable[[list[dict], int], str]):
        self.cfg = cfg
        self.answer = answer

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]:
        return [Completion(self.answer(c, s), "stop", 0, 0) for c, s in zip(conversations, seeds)]


def make_formalizer(args, engine_seed: int) -> Formalizer:
    cfg = CONFIGS[args.model]
    if args.backend == "vllm":
        return VLLMFormalizer(cfg, engine_seed, args.model_path, args.tensor_parallel, args.gpu_mem)
    if args.backend == "openai":
        return OpenAIFormalizer(cfg, args.base_url, args.served_model_name, args.api_key_env)
    if args.backend == "scripted":
        from .smoke import scripted_answer

        return ScriptedFormalizer(cfg, scripted_answer)
    raise ValueError(args.backend)
