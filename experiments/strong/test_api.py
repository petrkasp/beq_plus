"""The openai backend against a local fake API: streaming, rate limits, broken answers, resuming.

Run from the repo root:  python -m pytest experiments/strong/test_api.py
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import openai
import pytest

from experiments.e2.generate import postprocess
from experiments.e2.models import CONFIGS
from experiments.e3 import formalizers
from experiments.e3.formalizers import BrokenStream, OpenAIFormalizer, chat_cached

CFG = CONFIGS["gpt-oss-120b"]
ANSWER = "```lean4\ntheorem x : True := by sorry\n```"


@pytest.fixture
def api(monkeypatch):
    """A fake API. `api.plan` lists what happens to the next requests ("ok" once it is empty)."""
    monkeypatch.setattr(formalizers.time, "sleep", lambda s: None)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with server.lock:
                server.requests.append(body)
                kind = server.plan.pop(0) if server.plan else "ok"
            if isinstance(kind, int):
                self.send_response(kind)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"error": {"message": "no"}}')
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            piece = lambda delta, end=None: {"id": "1", "object": "chat.completion.chunk", "created": 0,  # noqa: E731
                                             "model": "m", "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
            parts = [piece({"role": "assistant", "reasoning_content": "theorem draft"})]
            if kind == "cut":  # the token limit is hit while reasoning
                parts.append(piece({}, "length"))
            else:
                parts.append(piece({"content": ANSWER}))
                if kind == "ok":
                    parts.append(piece({}, "stop"))
            parts.append({**piece({}), "choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 9, "total_tokens": 16}})
            for p in parts:
                self.wfile.write(f"data: {json.dumps(p)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.lock, server.plan, server.requests = threading.Lock(), [], []
    server.url = f"http://127.0.0.1:{server.server_port}/v1"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def model(api, **kw):
    return OpenAIFormalizer(CFG, api.url, "gpt-oss-120b", concurrency=1, stream=True, **kw)


CONV = [{"role": "user", "content": "hi"}]


def test_streamed_answer_and_request(api):
    c = model(api).chat([CONV], [5])[0]
    assert postprocess(CFG, c.text, c.finish_reason)["prediction"] == "theorem x : True :="
    assert (c.finish_reason, c.prompt_tokens, c.completion_tokens) == ("stop", 7, 9)
    r = api.requests[0]
    assert (r["seed"], r["temperature"], r["reasoning_effort"]) == (5, 1.0, "medium") and "top_k" not in r


def test_answer_cut_while_reasoning_has_no_prediction(api):
    api.plan = ["cut"]
    c = model(api).chat([CONV], [0])[0]
    pp = postprocess(CFG, c.text, c.finish_reason)
    assert pp["prediction"] is None and pp["truncated"]


def test_rate_limit_and_broken_stream_are_retried(api):
    api.plan = [429, 503, "broken"]
    assert model(api, max_retries=3).chat([CONV], [0])[0].finish_reason == "stop"
    assert len(api.requests) == 4


def test_failures_raise_instead_of_counting_as_answers(api):
    api.plan = ["broken", "broken"]
    with pytest.raises(BrokenStream):
        model(api, max_retries=1).chat([CONV], [0])
    api.plan = [401]
    with pytest.raises(openai.AuthenticationError):
        model(api, max_retries=5).chat([CONV], [0])
    assert len(api.requests) == 3  # a refused key is not retried


def test_answers_before_an_outage_are_kept(api, tmp_path):
    cache = str(tmp_path / "gen.jsonl")
    api.plan = ["ok", "ok", 401]
    run = lambda: chat_cached(lambda: model(api), [CONV] * 4, [0, 1, 2, 3], cache)  # noqa: E731
    with pytest.raises(openai.AuthenticationError):
        run()
    stored = len(open(cache).read().splitlines())
    assert stored == 2
    n = len(api.requests)
    api.plan = []
    assert [c.finish_reason for c in run()] == ["stop"] * 4 and len(api.requests) == n + 2
