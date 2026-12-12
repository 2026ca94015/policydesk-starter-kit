"""Language-model backends (Design Document v2.0 §8.2): Ollama with a small local model by default;
any OpenAI-compatible hosted API permitted. Each returns a Generation with the numbers the cost log needs."""
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass
class Generation:
    text: str
    model: str          # rate-card label written to the cost log: local | small | large
    tokens_in: int = 0
    tokens_out: int = 0
    local_secs: float = 0.0


class LLMError(RuntimeError):
    pass


def _post(url, payload, headers=None, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise LLMError(f"{url} returned HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise LLMError(f"Could not reach {url}: {e}") from e


class Ollama:
    def __init__(self, c):
        self.host, self.model = c.get("host", "http://localhost:11434").rstrip("/"), c["model"]
        self.temperature, self.timeout = c.get("temperature", 0.0), c.get("timeout_secs", 120)

    def generate(self, prompt, chunks, question):
        t0 = time.perf_counter()
        r = _post(f"{self.host}/api/generate", {"model": self.model, "prompt": prompt, "stream": False,
                                                 "options": {"temperature": self.temperature}}, timeout=self.timeout)
        wall = time.perf_counter() - t0
        secs = r.get("total_duration", 0) / 1e9 or wall
        return Generation(r.get("response", "").strip(), "local", r.get("prompt_eval_count", 0), r.get("eval_count", 0), secs)

    def ping(self):
        req = urllib.request.Request(f"{self.host}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as r:
            return [m.get("name", "") for m in json.loads(r.read().decode()).get("models", [])]


class OpenAICompatible:
    def __init__(self, c):
        self.base, self.model = c.get("base_url", "https://api.openai.com/v1").rstrip("/"), c["model"]
        self.key_env, self.size = c.get("api_key_env", "POLICYDESK_API_KEY"), c.get("size_class", "small")
        self.temperature, self.timeout = c.get("temperature", 0.0), c.get("timeout_secs", 120)

    def generate(self, prompt, chunks, question):
        key = os.environ.get(self.key_env)
        if not key:
            raise LLMError(f"Environment variable {self.key_env} is not set.")
        r = _post(f"{self.base}/chat/completions", {"model": self.model, "temperature": self.temperature,
                                                   "messages": [{"role": "user", "content": prompt}]},
                  headers={"Authorization": f"Bearer {key}"}, timeout=self.timeout)
        u = r.get("usage", {})
        return Generation(r["choices"][0]["message"]["content"].strip(), self.size, u.get("prompt_tokens", 0), u.get("completion_tokens", 0), 0.0)


def make_llm(cfg):
    c = cfg["llm"]
    kind = c.get("backend", "ollama")
    if kind == "ollama":
        return Ollama(c)
    if kind == "openai":
        return OpenAICompatible(c)
    raise SystemExit(f"Unknown llm backend '{kind}' in config.toml")
