"""Model adapter.

Cairn needs a model for two jobs, and they want different models:
  coder   writes the patch in the reference harness
  judge   reads a rule and a diff and says whether the change breaks the rule

Default provider is Cloudflare Workers AI: it has a free daily allowance, needs no card, and
speaks the OpenAI chat-completions shape, so OpenAI and Anthropic stay drop-in alternatives.

Environment
  CAIRN_LLM            cloudflare | openai | anthropic | none   (default: auto-detect)
  CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN
  OPENAI_API_KEY       optional OPENAI_BASE_URL
  ANTHROPIC_API_KEY
  CAIRN_CODER_MODEL, CAIRN_JUDGE_MODEL, CAIRN_MODEL
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

DEFAULT_CODER = "@cf/qwen/qwen2.5-coder-32b-instruct"
DEFAULT_JUDGE = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


class LLMError(RuntimeError):
    pass


class LLM:
    name = "none"
    model = ""
    last_usage: dict = {}

    def available(self) -> bool:
        return False

    def complete(self, system: str, user: str, max_tokens: int = 700) -> str:
        raise LLMError("no model configured")


class NoLLM(LLM):
    name = "none"


class _OpenAICompat(LLM):
    """Any endpoint that accepts POST {base}/chat/completions with a bearer token."""

    def __init__(self, base: str, key: str, model: str):
        self.base = base.rstrip("/")
        self.key = key
        self.model = model
        self.last_usage = {}

    def available(self) -> bool:
        return bool(self.key and self.model)

    def _post(self, url: str, body: dict, headers: dict) -> dict:
        data = json.dumps(body).encode()
        last = None
        for attempt in range(3):
            req = urllib.request.Request(url, data=data, method="POST")
            for k, v in headers.items():
                req.add_header(k, v)
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    return json.loads(r.read().decode())
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace")[:400]
                last = f"HTTP {exc.code}: {detail}"
                if exc.code in (408, 409, 425, 429, 500, 502, 503, 504):
                    time.sleep(2 + attempt * 4)
                    continue
                raise LLMError(last) from None
            except urllib.error.URLError as exc:
                last = f"network: {exc.reason}"
                time.sleep(2 + attempt * 4)
        raise LLMError(last or "request failed")

    def complete(self, system: str, user: str, max_tokens: int = 700) -> str:
        out = self._post(
            f"{self.base}/chat/completions",
            {
                "model": self.model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "max_tokens": max_tokens,
                "temperature": 0,
            },
            {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
        )
        self.last_usage = out.get("usage", {}) or {}
        try:
            return out["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError):
            raise LLMError(f"unexpected reply shape: {json.dumps(out)[:300]}") from None


class CloudflareLLM(_OpenAICompat):
    name = "cloudflare"

    def __init__(self, model: str = "", account: str | None = None, token: str | None = None):
        self.account = account or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        token = token if token is not None else (
            os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN") or "")
        base = f"https://api.cloudflare.com/client/v4/accounts/{self.account}/ai/v1"
        super().__init__(base, token, model)

    def available(self) -> bool:
        return bool(self.key and self.account and self.model)


class OpenAILLM(_OpenAICompat):
    name = "openai"

    def __init__(self, model: str = ""):
        super().__init__(os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
                         os.environ.get("OPENAI_API_KEY", ""), model)


class AnthropicLLM(LLM):
    name = "anthropic"

    def __init__(self, model: str = ""):
        self.key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model
        self.last_usage = {}

    def available(self) -> bool:
        return bool(self.key and self.model)

    def complete(self, system: str, user: str, max_tokens: int = 700) -> str:
        body = json.dumps({
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("x-api-key", self.key)
        req.add_header("anthropic-version", "2023-06-01")
        with urllib.request.urlopen(req, timeout=180) as r:
            out = json.loads(r.read().decode())
        usage = out.get("usage", {}) or {}
        self.last_usage = {"prompt_tokens": usage.get("input_tokens", 0),
                           "completion_tokens": usage.get("output_tokens", 0)}
        return "".join(block.get("text", "") for block in out.get("content", []))


def default_model(role: str) -> str:
    if role == "coder":
        return os.environ.get("CAIRN_CODER_MODEL") or os.environ.get("CAIRN_MODEL") or DEFAULT_CODER
    return os.environ.get("CAIRN_JUDGE_MODEL") or os.environ.get("CAIRN_MODEL") or DEFAULT_JUDGE


def get_llm(provider: str | None = None, model: str | None = None, role: str = "judge") -> LLM:
    provider = (provider or os.environ.get("CAIRN_LLM", "auto")).lower()
    model = model or default_model(role)
    if provider == "none":
        return NoLLM()
    if provider == "cloudflare":
        return CloudflareLLM(model)
    if provider == "openai":
        return OpenAILLM(model)
    if provider == "anthropic":
        return AnthropicLLM(model)
    # auto
    if os.environ.get("CLOUDFLARE_ACCOUNT_ID") and (os.environ.get("CLOUDFLARE_API_TOKEN")
                                                    or os.environ.get("CF_API_TOKEN")):
        return CloudflareLLM(model)
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAILLM(model)
    if os.environ.get("ANTHROPIC_API_KEY"):
        return AnthropicLLM(model)
    return NoLLM()


def list_models(account: str | None = None, token: str | None = None) -> list[dict]:
    """Text-generation models this Cloudflare account can call."""
    account = account or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
    token = token or os.environ.get("CLOUDFLARE_API_TOKEN") or os.environ.get("CF_API_TOKEN") or ""
    if not account or not token:
        raise LLMError("CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required")
    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/models/search?per_page=100"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as r:
        out = json.loads(r.read().decode())
    rows = out.get("result", []) or []
    return [{"name": m.get("name"), "task": (m.get("task") or {}).get("name")} for m in rows]
