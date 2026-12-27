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

import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import Callable, Iterator, Protocol

from ..e2.models import CONFIGS, FormalizerConfig
from .gencache import cached


@dataclass
class Completion:
    text: str
    finish_reason: str | None  # "context_overflow": the prompt did not fit the context, nothing was generated
    prompt_tokens: int = 0
    completion_tokens: int = 0
    trimmed: int = 0  # repair exchanges dropped from the history so that the prompt fits (VLLMFormalizer.fit)


# A prompt must leave this many tokens of the context for the answer, else the repair history is
# shortened (VLLMFormalizer.fit). Small on purpose: until a history no longer fits at all it is sent
# unchanged, with max_tokens clamped to what is left, exactly as before shortening existed.
CONTEXT_RESERVE = 32


def chat_cached(make: Callable[[], "Formalizer"], convs: list, seeds: list[int], path: str | None) -> list[Completion]:
    """`formalizer.chat`, with the answers stored in `path` as they come (gencache.py). `make` is called only
    if something has to be generated."""
    def generate(items):
        f = make()
        answers = getattr(f, "chat_iter", f.chat)  # an API's answers come one by one and are stored one by one
        for c in answers([c for c, _ in items], [s for _, s in items]):
            yield asdict(c)
    return [Completion(**a) for a in cached([[c, s] for c, s in zip(convs, seeds)], generate, path)]


class Formalizer(Protocol):
    cfg: FormalizerConfig

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]: ...


def vllm_kwargs(cfg: FormalizerConfig, gpu_mem: float) -> dict:
    """Engine memory settings: --gpu-mem and the config's context, overridden by the JSON in E3_VLLM_KWARGS
    (a shorter max_model_len only applies to models with a longer one). A 24 GB card needs that: with 0.85,
    Qwen3-8B leaves 2 GB of cache, one 32k-token request may use 4.5 GB, and vLLM refuses to start."""
    kw = {"gpu_memory_utilization": gpu_mem, **json.loads(os.environ.get("E3_VLLM_KWARGS") or "{}")}
    return {**kw, "max_model_len": min(kw.get("max_model_len", cfg.max_model_len), cfg.max_model_len)}


class VLLMFormalizer:
    """In-process vLLM. Each conversation gets one sample with its own seed."""

    def __init__(self, cfg: FormalizerConfig, engine_seed: int, model_path: str | None = None,
                 tensor_parallel: int = 1, gpu_mem: float = 0.90):
        from vllm import LLM  # imported here so the rest is importable without a GPU

        self.cfg = cfg
        memory = vllm_kwargs(cfg, gpu_mem)
        self.max_model_len = memory["max_model_len"]
        self.llm = LLM(
            model=model_path or cfg.hf_id,
            seed=engine_seed,
            tensor_parallel_size=tensor_parallel,
            **memory,
            trust_remote_code=True,
        )
        self.tok = self.llm.get_tokenizer()

    def render(self, conv: list[dict]) -> str:
        return self.tok.apply_chat_template(conv, tokenize=False, add_generation_prompt=True,
                                            **self.cfg.chat_template_kwargs)

    def n_tokens(self, prompt: str) -> int:
        return len(self.tok(prompt, add_special_tokens=False).input_ids)

    def fit(self, conv: list[dict]) -> tuple[str, int, int]:
        """Render `conv` so that it fits the context with CONTEXT_RESERVE tokens left for the answer.

        A repair chat grows by one answer and one feedback message per turn, and with an 8k context
        (Kimina) a few long turns no longer fit: vLLM then rejects the whole batch (E3 job 26445172).
        Then the oldest exchanges (an answer and the feedback after it) are dropped, keeping the first
        prompt and the latest attempt with its feedback: a sliding window. Histories that fit are sent
        unchanged. Returns (prompt, tokens, exchanges dropped); the prompt is still too long when the
        latest exchange alone does not fit, and `chat` then answers it with "context_overflow"."""
        prompt = self.render(conv)
        n = self.n_tokens(prompt)
        limit = self.max_model_len - CONTEXT_RESERVE
        first = next((i for i, m in enumerate(conv) if m.get("role") == "user"), 0)
        dropped = 0
        while n > limit and len(conv) - first - 1 >= 4:  # at least two exchanges after the first prompt
            conv = conv[: first + 1] + conv[first + 3:]
            dropped += 1
            prompt = self.render(conv)
            n = self.n_tokens(prompt)
        return prompt, n, dropped

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]:
        from vllm import SamplingParams

        cfg = self.cfg
        limit = self.max_model_len - CONTEXT_RESERVE
        fitted = [self.fit(c) for c in conversations]
        todo = [i for i, (_, n, _) in enumerate(fitted) if n <= limit]
        params = [
            SamplingParams(
                n=1, temperature=cfg.temperature, top_p=cfg.top_p, top_k=cfg.top_k, seed=seeds[i],
                # repair turns carry history: never ask for more than the context has left
                max_tokens=max(16, min(cfg.max_tokens, self.max_model_len - fitted[i][1] - 8)),
            )
            for i in todo
        ]
        res = [Completion("", "context_overflow", n, 0, d) for _, n, d in fitted]
        if todo:
            outs = self.llm.generate([fitted[i][0] for i in todo], params)
            for i, o in zip(todo, outs):
                res[i] = Completion(o.outputs[0].text, o.outputs[0].finish_reason, len(o.prompt_token_ids or []),
                                    len(o.outputs[0].token_ids), fitted[i][2])
        n_trim = sum(d > 0 for _, _, d in fitted)
        if n_trim or len(todo) < len(fitted):
            print(f"[formalizer] {n_trim} of {len(fitted)} conversations shortened to fit the {self.max_model_len}-token "
                  f"context ({sum(d for _, _, d in fitted)} exchanges dropped); {len(fitted) - len(todo)} did not fit "
                  "and got no answer", flush=True)
        return res


class BrokenStream(Exception):
    """A streamed answer that stopped before its end."""


def _reasoning(message) -> str:
    """The reasoning of an answer or a streamed piece of it; servers name the field differently."""
    extra = message.model_extra or {}
    return getattr(message, "reasoning_content", None) or extra.get("reasoning") or ""


class OpenAIFormalizer:
    """OpenAI-compatible chat endpoint (e.g. `vllm serve`, HF router, API model).

    A request that still fails after `max_retries` (rate limit, server error, broken connection) raises: an
    outage must stop the run, which then continues from its --gen-cache, and never look like a wrong answer.
    `stream` reads the answer as it is written, so that a proxy does not close a long silent request."""

    def __init__(self, cfg: FormalizerConfig, base_url: str, model_name: str | None = None,
                 api_key_env: str = "OPENAI_API_KEY", concurrency: int = 32, stream: bool = False,
                 max_retries: int = 2):
        from openai import OpenAI

        self.cfg = cfg
        self.model_name = model_name or cfg.hf_id
        self.client = OpenAI(base_url=base_url, api_key=os.environ.get(api_key_env, "EMPTY"), max_retries=0)
        self.concurrency = concurrency
        self.stream = stream
        self.max_retries = max_retries

    def _one(self, conv: list[dict], seed: int) -> Completion:
        from openai import APIError  # also covers connection errors, timeouts and errors sent inside a stream

        for attempt in range(self.max_retries + 1):
            try:
                return self._request(conv, seed)
            except (APIError, BrokenStream) as e:
                status = getattr(e, "status_code", None)
                if attempt == self.max_retries or (status and status < 500 and status not in (408, 409, 429)):
                    raise
                wait = min(120, 5 * 2**attempt) * random.uniform(0.75, 1.25)
                print(f"[api] {type(e).__name__} {status or ''}: retry {attempt + 1} in {wait:.0f} s", flush=True)
                time.sleep(wait)

    def _request(self, conv: list[dict], seed: int) -> Completion:
        cfg = self.cfg
        extra = dict(cfg.api_params)
        if cfg.top_k > 0:
            extra["top_k"] = cfg.top_k  # vLLM server extension; ignored or rejected elsewhere
        if cfg.chat_template_kwargs:
            extra["chat_template_kwargs"] = cfg.chat_template_kwargs
        request = dict(model=self.model_name, messages=conv, temperature=cfg.temperature, top_p=cfg.top_p,
                       max_tokens=cfg.max_tokens, seed=seed, extra_body=extra or None)
        if self.stream:
            text, reasoning, finish, u = self._read_stream(request)
        else:
            r = self.client.chat.completions.create(**request)
            ch, u = r.choices[0], r.usage
            text, reasoning, finish = ch.message.content or "", _reasoning(ch.message), ch.finish_reason
        if reasoning:  # keep the same shape as in-process output so extraction is identical
            text = f"<think>{reasoning}</think>{text}"
        return Completion(text, finish, getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))

    def _read_stream(self, request: dict) -> tuple[str, str, str, object]:
        import httpx

        text, reasoning, finish, usage = [], [], None, None
        try:
            for part in self.client.chat.completions.create(**request, stream=True,
                                                            stream_options={"include_usage": True}):
                usage = part.usage or usage
                for ch in part.choices:
                    text.append(ch.delta.content or "")
                    reasoning.append(_reasoning(ch.delta))
                    finish = ch.finish_reason or finish
        except httpx.HTTPError as e:
            raise BrokenStream(repr(e)) from e
        if finish is None:
            raise BrokenStream("the stream ended without a finish reason")
        return "".join(text), "".join(reasoning), finish, usage

    def chat_iter(self, conversations: list[list[dict]], seeds: list[int]) -> Iterator[Completion]:
        """Answers in order, each as soon as it and those before it are there."""
        with ThreadPoolExecutor(self.concurrency) as ex:
            yield from ex.map(self._one, conversations, seeds)

    def chat(self, conversations: list[list[dict]], seeds: list[int]) -> list[Completion]:
        return list(self.chat_iter(conversations, seeds))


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
        return OpenAIFormalizer(cfg, args.base_url, args.served_model_name, args.api_key_env,
                                getattr(args, "concurrency", 32), getattr(args, "stream", False),
                                getattr(args, "api_retries", 2))
    if args.backend == "scripted":
        from .smoke import scripted_answer

        return ScriptedFormalizer(cfg, scripted_answer)
    raise ValueError(args.backend)


def add_api_args(ap) -> None:
    """Options of the openai backend that a shared, rate-limited API needs."""
    ap.add_argument("--concurrency", type=int, default=32, help="openai backend: parallel requests")
    ap.add_argument("--stream", action="store_true", help="openai backend: stream answers (long requests through a proxy)")
    ap.add_argument("--api-retries", type=int, default=2, help="openai backend: retries of a failed request")
