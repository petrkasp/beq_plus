"""Checks VLLMFormalizer.fit / chat without vLLM or a GPU: long repair chats are shortened to fit the
context (oldest exchanges dropped), and a prompt that cannot fit gets "context_overflow" instead of
failing the whole batch.

    python tests/test_formalizer_fit.py        (or: python -m pytest tests/test_formalizer_fit.py)
"""

import os
import sys
import types
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# experiments.e3.formalizers imports the E2 configs only; vllm is imported inside chat(): stub it.
vllm = types.ModuleType("vllm")
vllm.SamplingParams = lambda **kw: SimpleNamespace(**kw)
sys.modules["vllm"] = vllm

from experiments.e3 import formalizers  # noqa: E402
from experiments.e3.formalizers import CONTEXT_RESERVE, VLLMFormalizer  # noqa: E402


class WordTokenizer:
    """One token per whitespace-separated word; the chat template is one line per message."""

    def apply_chat_template(self, conv, tokenize=False, add_generation_prompt=True, **kw):
        return " ".join(f"<{m['role']}> {m['content']}" for m in conv) + " <assistant>"

    def __call__(self, text, add_special_tokens=False):
        return SimpleNamespace(input_ids=text.split())


class FakeLLM:
    def __init__(self):
        self.calls = []

    def generate(self, prompts, params):
        self.calls.append((prompts, params))
        return [SimpleNamespace(prompt_token_ids=p.split(),
                                outputs=[SimpleNamespace(text="theorem t : True := by sorry", finish_reason="stop",
                                                         token_ids=[0] * 7)])
                for p in prompts]


def make(max_model_len=200):
    f = VLLMFormalizer.__new__(VLLMFormalizer)
    f.max_model_len = max_model_len
    f.cfg = SimpleNamespace(max_model_len=max_model_len, max_tokens=100, temperature=0.6, top_p=0.95, top_k=-1,
                            chat_template_kwargs={})
    f.tok = WordTokenizer()
    f.llm = FakeLLM()
    return f


def words(n, w="x"):
    return " ".join([w] * n)


def chat_with(exchanges, first=20, answer=30, feedback=30, system=False):
    conv = [{"role": "system", "content": "sys"}] if system else []
    conv.append({"role": "user", "content": words(first, "q")})
    for k in range(exchanges):
        conv += [{"role": "assistant", "content": words(answer, f"a{k}")},
                 {"role": "user", "content": words(feedback, f"f{k}")}]
    return conv


def test_fit():
    f = make()
    short = chat_with(1)
    prompt, n, dropped = f.fit(short)
    assert dropped == 0 and prompt == f.render(short) and n == f.n_tokens(prompt)

    long = chat_with(4)  # 1 + 20 + 4 * (31 + 31) + 1 = 270 tokens > 200 - reserve
    prompt, n, dropped = f.fit(long)
    assert n <= 200 - CONTEXT_RESERVE and dropped == 2, (n, dropped)
    assert "a0" not in prompt and "f1" not in prompt and "a2" in prompt and "f3" in prompt and "q" in prompt

    sys_long = chat_with(4, system=True)
    prompt, n, dropped = f.fit(sys_long)
    assert prompt.startswith("<system> sys <user> q") and dropped == 2 and n <= 200 - CONTEXT_RESERVE

    too_long = chat_with(1, answer=150)  # the latest exchange alone does not fit: nothing left to drop
    prompt, n, dropped = f.fit(too_long)
    assert dropped == 0 and n > 200 - CONTEXT_RESERVE


def test_chat_batch():
    f = make()
    convs = [chat_with(1), chat_with(4), chat_with(1, answer=150)]
    out = f.chat(convs, [1, 2, 3])
    assert [c.finish_reason for c in out] == ["stop", "stop", "context_overflow"]
    assert [c.trimmed for c in out] == [0, 2, 0]
    assert out[2].text == "" and out[2].completion_tokens == 0
    (prompts, params), = f.llm.calls  # one generate call with the two prompts that fit
    assert len(prompts) == 2 and [p.seed for p in params] == [1, 2]
    for p, prm in zip(prompts, params):
        assert prm.max_tokens == max(16, min(100, 200 - len(p.split()) - 8))
    assert out[1].prompt_tokens == len(prompts[1].split())


def test_unchanged_when_everything_fits():
    f = make(max_model_len=10_000)
    convs = [chat_with(k) for k in range(4)]
    out = f.chat(convs, [0, 1, 2, 3])
    (prompts, _), = f.llm.calls
    assert prompts == [f.render(c) for c in convs] and all(c.trimmed == 0 for c in out)


if __name__ == "__main__":
    assert formalizers.CONTEXT_RESERVE == CONTEXT_RESERVE
    test_fit()
    test_chat_batch()
    test_unchanged_when_everything_fits()
    print("ok")
