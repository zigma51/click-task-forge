"""Optional model-driven proposer: reads the repository, proposes NEW features, drafts instruction + reference edits + tests.

Everything the model produces is untrusted: it goes through exactly the same gates as the hand-written recipes
(anchor check, oracle, regression suite, baseline-fail, mutation, clarity, novelty). Failed candidates are sent back to
the model with the gate output for up to `max_repairs` attempts.

Providers (declare the one you use in TECHNICAL.md): gemini (GEMINI_API_KEY), groq (GROQ_API_KEY), anthropic (ANTHROPIC_API_KEY), stub (tests).
Keys are read from environment variables only.
"""
from __future__ import annotations

import ast
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .recipes.base import Edit, FeatureSpec

DEFAULT_MODELS = {"gemini": "gemini-2.5-pro", "anthropic": "claude-sonnet-5-5"}
FOCUS_FILES = ["src/click/core.py", "src/click/types.py", "src/click/termui.py", "src/click/parser.py", "src/click/formatting.py",
               "src/click/decorators.py", "src/click/utils.py", "src/click/shell_completion.py"]


class LLMError(RuntimeError):
    pass


# ------------------------------------------------------------------ providers
class HTTPFailure(LLMError):
    def __init__(self, code: int, body: str):
        super().__init__(f"HTTP {code}: {body[:400]}")
        self.code = code


TIMEOUT = int(os.environ.get("TASKFORGE_LLM_TIMEOUT", "600"))


def _post(url: str, payload: dict, headers: dict, timeout: int | None = None, retries: int = 3) -> dict:
    """POST JSON; transient 500/502/503/504 (and Groq-style short 429 waits) are retried with a growing pause."""
    for attempt in range(retries + 1):
        try:
            return _post_once(url, payload, headers, timeout)
        except HTTPFailure as exc:
            if attempt == retries or exc.code not in (500, 502, 503, 504, 429) or re.search(r"insufficient credit|payment_required", str(exc), re.I):
                raise
            wait = _retry_after(exc) if exc.code == 429 else 5 * 3 ** attempt
            if wait is None and exc.code == 429:
                wait = 15 * (attempt + 1)          # shared upstream pools give no hint: back off 15s, 30s, 45s
            if wait is None or wait > 90:
                raise
            print(f"[forge]   HTTP {exc.code}, retrying in {wait:.0f}s ({attempt + 1}/{retries})", flush=True)
            time.sleep(wait)
    raise AssertionError("unreachable")


def _retry_after(exc: "HTTPFailure") -> float | None:
    """Seconds suggested by the API body ('Please try again in 7.5s' / 'retry in 12s'); None when it gives none."""
    m = re.search(r"(?:try again|retry)[^0-9]{0,20}([0-9]+(?:\.[0-9]+)?)\s*(ms|s|m)\b", str(exc), re.I)
    if not m:
        return None
    v = float(m.group(1))
    return v / 1000 if m.group(2).lower() == "ms" else v * 60 if m.group(2).lower() == "m" else v + 1


def _post_once(url: str, payload: dict, headers: dict, timeout: int | None = None) -> dict:
    timeout = timeout or TIMEOUT
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise HTTPFailure(exc.code, exc.read().decode("utf-8", "replace")) from exc
    except (TimeoutError, OSError) as exc:
        if isinstance(exc, urllib.error.URLError) and not isinstance(exc.reason, TimeoutError):
            raise
        raise LLMError(f"request timed out after {timeout}s") from exc


def _get(url: str, headers: dict, timeout: int = 60) -> dict:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise HTTPFailure(exc.code, exc.read().decode("utf-8", "replace")) from exc


class Provider:
    name = "base"

    def complete(self, system: str, prompt: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class Gemini(Provider):
    name = "gemini"

    def __init__(self, model: str | None = None):
        self.key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.key:
            raise LLMError("set GEMINI_API_KEY")
        self.model = model or os.environ.get("TASKFORGE_MODEL") or DEFAULT_MODELS["gemini"]

    def _call(self, body: dict) -> dict:
        return _post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent", body,
                     {"x-goog-api-key": self.key})

    def available_models(self) -> list[str]:
        out = _get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", {"x-goog-api-key": self.key})
        return [m["name"].split("/", 1)[1] for m in out.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]

    @staticmethod
    def _version(name: str) -> tuple:
        return tuple(int(x) for x in re.findall(r"\d+", name.split("-flash")[0].split("-pro")[0].split("-lite")[0]))

    @classmethod
    def ranked(cls, models: list[str]) -> list[str]:
        """Usable text models, best first: stable pro, stable flash (newest version first), '-latest' aliases, previews, lite."""
        text = [m for m in models if m.startswith("gemini-") and not re.search(r"image|audio|tts|embed|live|vision|nano|banana|customtools|omni|robotics|computer", m)]
        stable = [m for m in text if not re.search(r"preview|exp|latest|lite", m)]
        newest = lambda ms: sorted(ms, key=cls._version, reverse=True)  # noqa: E731
        order = (newest(m for m in stable if "-pro" in m) + newest(m for m in stable if "-flash" in m)
                 + sorted(m for m in text if "latest" in m and "lite" not in m)
                 + newest(m for m in text if "preview" in m and "lite" not in m) + newest(m for m in text if "lite" in m))
        seen: list[str] = []
        for m in order:
            if m not in seen:
                seen.append(m)
        return seen

    @classmethod
    def pick(cls, models: list[str]) -> str | None:
        r = cls.ranked(models)
        return r[0] if r else None

    def complete(self, system: str, prompt: str) -> str:
        t0 = time.time()
        print(f"[forge]   -> {self.model} ({len(prompt)} chars) ...", flush=True)
        try:
            return self._complete(system, prompt)
        finally:
            print(f"[forge]   <- {self.model} after {time.time() - t0:.0f}s", flush=True)

    def _complete(self, system: str, prompt: str) -> str:
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json", "maxOutputTokens": 16000,
                                     "thinkingConfig": {"thinkingLevel": os.environ.get("TASKFORGE_THINKING", "low")}}}
        try:
            try:
                out = self._call(body)
            except HTTPFailure as bad:
                if bad.code != 400 or "thinking" not in str(bad).lower():
                    raise
                print("[forge] model rejects thinkingConfig; retrying without it", flush=True)
                body["generationConfig"].pop("thinkingConfig")
                out = self._call(body)
        except HTTPFailure as first:
            if first.code not in (404, 429):
                raise
            print(f"[forge] model {self.model!r} failed ({first}); trying other models of this key", flush=True)
            tried = [self.model]
            for alt in self.ranked(self.available_models())[:10]:
                if alt in tried:
                    continue
                tried.append(alt)
                self.model = alt
                try:
                    out = self._call(body)
                    print(f"[forge] using model {alt!r}", flush=True)
                    break
                except HTTPFailure as exc:
                    print(f"[forge]   {alt!r}: {exc}", flush=True)
                    if exc.code not in (404, 429):
                        raise
            else:
                raise LLMError(f"no Gemini model worked for this key (404 = retired/unavailable, 429 = free-tier quota); tried {tried}. "
                               "Wait for the quota to reset, enable billing for the key, or pass --llm-model.") from first
        try:
            return "".join(p["text"] for p in out["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError) as exc:
            raise LLMError(f"unexpected Gemini response: {str(out)[:300]}") from exc


class Groq(Provider):
    """Groq's OpenAI-compatible endpoint (GROQ_API_KEY). Free tiers have small tokens-per-minute limits; 429s are retried."""
    name = "groq"
    BASE = "https://api.groq.com/openai/v1"
    KEYENV = "GROQ_API_KEY"
    EXTRA_HEADERS: dict = {}
    DEFAULT_TPM, DEFAULT_LINES = 8000, 60
    LENGTH_RETRY_CAP = 8000
    PREFERRED = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "qwen/qwen3-32b", "openai/gpt-oss-20b", "llama-3.1-8b-instant"]

    def __init__(self, model: str | None = None):
        self.key = os.environ.get(self.KEYENV)
        if not self.key:
            raise LLMError(f"set {self.KEYENV}")
        self.BASE = os.environ.get("TASKFORGE_BASE_URL", self.BASE).rstrip("/")   # override for gateways with several endpoints
        self.model = model or os.environ.get("TASKFORGE_MODEL") or self.PREFERRED[0]
        self.max_tokens = int(os.environ.get("TASKFORGE_MAX_TOKENS", "6000"))
        self.tpm = int(os.environ.get("TASKFORGE_TPM", str(self.DEFAULT_TPM)))          # tokens-per-minute limit of the key's tier (prompt + max_tokens must fit)
        self.context_lines = int(os.environ.get("TASKFORGE_CONTEXT_LINES", str(self.DEFAULT_LINES)))
        self.context_symbols = 3

    def extra_body(self) -> dict:
        """Reasoning models: keep thinking short so the JSON fits in max_tokens."""
        if "gpt-oss" in self.model or "qwen3" in self.model:
            return {"reasoning_effort": os.environ.get("TASKFORGE_REASONING", "low")}
        return {}

    def room(self, system: str, prompt: str) -> int:
        """Output tokens that still fit under the per-request token limit after the prompt."""
        est = int((len(system) + len(prompt)) / 3.0) + 150
        room = min(self.max_tokens, self.tpm - est - 100)
        if room < 1800:
            raise LLMError(f"prompt (~{est} tokens) leaves only {room} output tokens under the {self.tpm} TPM limit; "
                           "set TASKFORGE_CONTEXT_LINES lower or TASKFORGE_TPM higher if your tier allows")
        return room

    def _call(self, system: str, prompt: str, json_mode: bool = True, max_tokens: int | None = None) -> dict:
        body = {"model": self.model, "temperature": 0.3, "max_tokens": max_tokens or self.max_tokens,
                **({"response_format": {"type": "json_object"}} if json_mode else {}),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        body.update(self.extra_body())
        return _post(f"{self.BASE}/chat/completions", body,
                     {"authorization": f"Bearer {self.key}", "user-agent": "click-task-forge/0.1", **self.EXTRA_HEADERS})

    def available_models(self) -> list[str]:
        out = _get(f"{self.BASE}/models", {"authorization": f"Bearer {self.key}", "user-agent": "click-task-forge/0.1", **self.EXTRA_HEADERS})
        return self.usable([m["id"] for m in out.get("data", []) if not re.search(r"whisper|tts|guard|embed|distil|vision-preview", m["id"])])

    def usable(self, ids: list[str]) -> list[str]:
        return ids

    def model_info(self) -> list[dict]:
        out = _get(f"{self.BASE}/models", {"authorization": f"Bearer {self.key}", "user-agent": "click-task-forge/0.1", **self.EXTRA_HEADERS})
        return out.get("data", [])

    @staticmethod
    def score(info: dict) -> float:
        """Heuristic suitability for writing code + tests as JSON: size, coder/reasoning bias, long context, JSON-mode support."""
        mid = info["id"].lower()
        m = re.findall(r"(\d+(?:\.\d+)?)b", mid)
        size = max((float(x) for x in m), default=30.0)
        sc = min(size, 700) ** 0.5 * 3                      # bigger is better, with diminishing returns
        sc += 12 if "coder" in mid else 0
        sc += 6 if re.search(r"gpt-oss|deepseek|qwen3|glm|kimi|minimax|llama-3\.[1-9]|mistral-large|gemini", mid) else 0
        sc -= 15 if re.search(r"vl|vision|image|audio|guard|embed|tts|nano|mini|tiny|lite|small", mid) else 0
        sc += min(info.get("context_length") or 0, 200000) / 40000
        params = info.get("supported_parameters") or []
        sc += 4 if "response_format" in params or "structured_outputs" in params else 0
        return sc

    def rank_models(self) -> list[tuple[float, str]]:
        infos = [i for i in self.model_info() if i["id"] in set(self.usable([x["id"] for x in self.model_info()]))
                 and (i.get("context_length") is None or i.get("context_length") >= 16000)]
        return sorted(((self.score(i), i["id"]) for i in infos), reverse=True)

    def probe(self, model: str) -> tuple[bool, float, str]:
        """One tiny JSON request: does the model answer, with valid JSON, and how fast?"""
        old, self.model = self.model, model
        t0 = time.time()
        try:
            reply = self.complete("Answer with JSON only.", 'Return {"sum": 17+25, "words": ["alpha","beta"]} with the sum computed.')
            ok = _json(reply).get("sum") == 42
            return ok, time.time() - t0, "" if ok else "wrong answer"
        except Exception as exc:  # noqa: BLE001 - a probe failure just disqualifies the model
            return False, time.time() - t0, str(exc)[:120]
        finally:
            self.model = old

    def auto_select(self, top: int = 5) -> str:
        """Rank the key's models, probe the best few, and return the highest-scoring one that answers correctly in time."""
        ranked = self.rank_models()
        if not ranked:
            raise LLMError("no models found for this key")
        print(f"[forge] {len(ranked)} candidate models; probing the top {min(top, len(ranked))}", flush=True)
        for score, mid in ranked[:top]:
            ok, secs, why = self.probe(mid)
            print(f"[forge]   {mid:<55} score {score:5.1f}  {'ok' if ok else 'FAIL'} {secs:5.1f}s {why}", flush=True)
            if ok and secs < 90:
                self.model = mid
                return mid
        raise LLMError("none of the top models answered a probe; pass --llm-model explicitly")

    def complete(self, system: str, prompt: str) -> str:
        t0 = time.time()
        print(f"[forge]   -> {self.model} via {self.BASE.split('/')[2]} ({len(prompt)} chars) ...", flush=True)
        try:
            room = self.room(system, prompt)
            try:
                try:
                    out = self._call(system, prompt, max_tokens=room)
                except HTTPFailure as bad:
                    # Groq's strict JSON mode rejects replies that are not valid JSON (typically cut off at max_tokens):
                    # retry the SAME model without JSON mode and with more room; _json() strips fences.
                    if bad.code == 400 and re.search(r"generate JSON|json_validate|failed_generation", str(bad)):
                        more = min(int(room * 1.4), self.tpm - int((len(system) + len(prompt)) / 3.0) - 250)
                        print(f"[forge] invalid JSON from {self.model}; retrying without JSON mode, max_tokens={more}", flush=True)
                        out = self._call(system, prompt, json_mode=False, max_tokens=more)
                    else:
                        raise
            except HTTPFailure as first:
                if first.code not in (400, 404) or not re.search(r"model|decommission|access", str(first), re.I):
                    raise
                avail = self.available_models()
                alts = [m for m in self.PREFERRED if m in avail and m != self.model] or [m for m in avail if m != self.model][:3]
                if not alts:
                    raise
                print(f"[forge] model {self.model!r} failed ({str(first)[:160]}); using {alts[0]!r}", flush=True)
                self.model = alts[0]
                out = self._call(system, prompt, max_tokens=room)
            choice = out["choices"][0]
            if choice.get("finish_reason") == "length" and self.LENGTH_RETRY_CAP > room:
                bigger = min(room * 2, self.LENGTH_RETRY_CAP)
                print(f"[forge] reply cut off at {room} tokens; retrying once with {bigger}", flush=True)
                out = self._call(system, prompt, max_tokens=bigger)
                choice = out["choices"][0]
            text = choice["message"].get("content") or ""
            if not text.strip():
                raise LLMError(f"empty reply (finish_reason={choice.get('finish_reason')}); raise TASKFORGE_MAX_TOKENS or lower TASKFORGE_REASONING")
            return text
        except (KeyError, IndexError) as exc:
            raise LLMError(f"unexpected Groq response: {str(out)[:300]}") from exc
        finally:
            print(f"[forge]   <- {self.model} after {time.time() - t0:.0f}s", flush=True)


class OpenRouter(Groq):
    """OpenRouter (OPENROUTER_API_KEY). Defaults to free ':free' models: no tight tokens-per-minute cap, but a daily request cap
    (about 50/day without credits) and shared, sometimes slow capacity; model availability changes, so unknown models fall back to
    whatever free model the API lists."""
    name = "openrouter"
    BASE = "https://openrouter.ai/api/v1"
    KEYENV = "OPENROUTER_API_KEY"
    EXTRA_HEADERS = {"HTTP-Referer": "https://github.com/zigma51/click-task-forge", "X-Title": "click-task-forge"}
    DEFAULT_TPM, DEFAULT_LINES = 60000, 140
    LENGTH_RETRY_CAP = 24000
    PREFERRED = ["openai/gpt-oss-120b:free", "qwen/qwen3-coder:free", "deepseek/deepseek-chat-v3.1:free", "z-ai/glm-4.5-air:free",
                 "meta-llama/llama-3.3-70b-instruct:free", "openai/gpt-oss-20b:free"]

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.model = model or os.environ.get("TASKFORGE_MODEL") or self.PREFERRED[0]
        self.max_tokens = int(os.environ.get("TASKFORGE_MAX_TOKENS", "12000"))
        self.context_symbols = 5

    def extra_body(self) -> dict:
        # OpenRouter's unified reasoning control: spend few tokens thinking so the JSON is not cut off
        return {"reasoning": {"effort": os.environ.get("TASKFORGE_REASONING", "low")}}

    def complete(self, system: str, prompt: str) -> str:
        """Like Groq.complete, but when a free model stays rate-limited upstream, move on to the next best free model."""
        tried = [self.model]
        while True:
            try:
                return super().complete(system, prompt)
            except HTTPFailure as exc:
                if exc.code != 429 or len(tried) >= 4:
                    raise
                nxt = next((m for _, m in self.rank_models() if m not in tried), None)
                if not nxt:
                    raise
                print(f"[forge] {self.model} still rate-limited ({str(exc)[:90]}...); switching to {nxt}", flush=True)
                self.model = nxt
                tried.append(nxt)

    def usable(self, ids: list[str]) -> list[str]:
        free = [i for i in ids if i.endswith(":free")]
        rank = {m: n for n, m in enumerate(self.PREFERRED)}
        return sorted(free, key=lambda m: (rank.get(m, 99), m))


class BazaarLink(OpenRouter):
    """BazaarLink (https://bazaarlink.ai, key `sk-bl-...` in BAZAARLINK_API_KEY): OpenRouter-style OpenAI-compatible gateway at
    https://api.bazaarlink.ai/v1. Docs: free tier (< $5 credits) is 20 requests/minute; `auto:free` routes to free models; how free
    models are named is not visible in the docs, so ids ending in ':free' or containing 'free' are treated as free."""
    name = "bazaarlink"
    BASE = "https://api.bazaarlink.ai/v1"
    KEYENV = "BAZAARLINK_API_KEY"
    EXTRA_HEADERS: dict = {}
    PREFERRED = ["auto:free"]

    def extra_body(self) -> dict:
        return {}

    def usable(self, ids: list[str]) -> list[str]:
        free = [i for i in ids if re.search(r"free", i)]
        pool = free or [i for i in ids if not re.search(r"image|embed|whisper|tts|audio", i)]
        return sorted(pool, key=lambda m: (m != "auto:free", m))

    def complete(self, system: str, prompt: str) -> str:
        return Groq.complete(self, system, prompt)   # no automatic model switching: a 429 means the 20 RPM limit, so just wait


class AICredits(Groq):
    """AICredits (https://aicredits.in, key `sk-...` in AICREDITS_API_KEY, INR wallet): OpenAI-compatible
    /v1/chat/completions; model ids look like provider/model-name."""
    name = "aicredits"
    BASE = "https://api.aicredits.in/v1"
    KEYENV = "AICREDITS_API_KEY"
    DEFAULT_TPM, DEFAULT_LINES = 200000, 140
    LENGTH_RETRY_CAP = 24000
    PREFERRED = ["anthropic/claude-sonnet-5.5", "deepseek/deepseek-v4.1-flash", "google/gemini-3.8-flash"]

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.model = model or os.environ.get("TASKFORGE_MODEL") or self.PREFERRED[0]
        self.max_tokens = int(os.environ.get("TASKFORGE_MAX_TOKENS", "12000"))
        self.context_symbols = 5

    def extra_body(self) -> dict:
        return {}


class Bynara(Groq):
    """Bynara router (https://router.bynara.id, key `sk-nry-...` in BYNARA_API_KEY): OpenAI-compatible /v1/chat/completions.
    Model aliases come from GET /v1/models; the docs name deepseek-v4-flash/pro, kimi-k2.5 and gemini aliases but do not say which are free."""
    name = "bynara"
    BASE = "https://router.bynara.id/v1"
    KEYENV = "BYNARA_API_KEY"
    DEFAULT_TPM, DEFAULT_LINES = 100000, 140
    LENGTH_RETRY_CAP = 24000
    PREFERRED = ["deepseek-v4-pro", "kimi-k2.5", "deepseek-v4-flash", "gemini-3.1-pro", "gemini-flash"]

    def __init__(self, model: str | None = None):
        super().__init__(model)
        self.model = model or os.environ.get("TASKFORGE_MODEL") or self.PREFERRED[0]
        self.max_tokens = int(os.environ.get("TASKFORGE_MAX_TOKENS", "12000"))
        self.context_symbols = 5

    def extra_body(self) -> dict:
        return {}

    def usable(self, ids: list[str]) -> list[str]:
        return [i for i in ids if not re.search(r"whisper|speech|tts|stt|audio|embed|image", i)]

    @staticmethod
    def score(info: dict) -> float:
        mid = info["id"].lower()
        sc = 10.0 + (12 if "pro" in mid else 0) + (8 if re.search(r"deepseek|kimi|glm|qwen|gemini", mid) else 0)
        sc -= 10 if re.search(r"mini|nano|lite|tiny|small", mid) else 0
        return sc + (4 if "flash" in mid else 0)


class Anthropic(Provider):
    name = "anthropic"

    def __init__(self, model: str | None = None):
        self.key = os.environ.get("ANTHROPIC_API_KEY")
        if not self.key:
            raise LLMError("set ANTHROPIC_API_KEY")
        self.model = model or os.environ.get("TASKFORGE_MODEL") or DEFAULT_MODELS["anthropic"]

    def complete(self, system: str, prompt: str) -> str:
        out = _post("https://api.anthropic.com/v1/messages",
                    {"model": self.model, "max_tokens": 16000, "system": system, "messages": [{"role": "user", "content": prompt}]},
                    {"x-api-key": self.key, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in out.get("content", []))


class Stub(Provider):
    """Replays canned answers (tests / offline demos). `answers` is a list consumed in order."""
    name = "stub"

    def __init__(self, answers: list[str]):
        self.answers = list(answers)
        self.prompts: list[str] = []

    def complete(self, system: str, prompt: str) -> str:
        self.prompts.append(prompt)
        if not self.answers:
            raise LLMError("stub exhausted")
        return self.answers.pop(0)


def make_provider(name: str, model: str | None = None) -> Provider:
    return {"gemini": Gemini, "groq": Groq, "openrouter": OpenRouter, "bynara": Bynara, "bazaarlink": BazaarLink, "aicredits": AICredits, "anthropic": Anthropic}[name](model)


# ------------------------------------------------------------------ repository context
def symbol_source(root: Path, file: str, symbol: str, max_lines: int = 160) -> str:
    """Source of `Class.method` / `Class` / `function` (first max_lines lines) located with ast."""
    text = (root / file).read_text()
    tree = ast.parse(text)
    parts = symbol.split(".")
    nodes = tree.body
    node = None
    for part in parts:
        node = next((n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == part), None)
        if node is None:
            return ""
        nodes = getattr(node, "body", [])
    seg = ast.get_source_segment(text, node) or ""
    return "\n".join(seg.splitlines()[:max_lines])


def inventory_outline(inv: set[tuple[str, str]]) -> str:
    lines = []
    for f in FOCUS_FILES:
        syms = sorted(s for (ff, s) in inv if ff == f and not s.split(".")[-1].startswith("_"))
        if syms:
            lines.append(f"{f}: " + ", ".join(syms[:140]))
    return "\n".join(lines)


SYSTEM = """You are a senior maintainer of pallets/click designing evaluation tasks for AI coding agents.
You propose NEW FEATURES (never bug fixes) that do not exist in click at the given commit or upstream, are realistic for the
library, and are testable with pytest without network access. Answer with JSON only."""

PROPOSE = """Repository: pallets/click at commit {base}. Existing outline of public symbols:

{outline}

Features already chosen or exist (do NOT repeat or rename them): {taken}

Propose {n} distinct feature ideas. They must differ in behaviour, rules and interactions (not wording), touch different parts of
the code, and each must be implementable in roughly 20-120 changed lines. Return JSON:
{{"ideas": [{{"task_id": "kebab-case", "title": "...", "subsystem": "types|parameters|commands|help|prompts|completion|other",
"behaviours": ["short tags"], "summary": "2-3 sentences", "symbols": [["src/click/core.py", "Class.method"], ...]}}]}}
`symbols` lists the existing code the change must touch (at most 5)."""

DRAFT = """Feature to implement in click at commit {base}:
{idea}

Source of the symbols it touches (exact text, use it for anchors):
{sources}

Write the complete task. Return JSON with keys:
- "instruction": the requirement document (markdown) the solving agent will see. State the exact API, every behaviour and edge case the
  tests check, exact error messages/wording, and the constraints "all existing tests must keep passing" and "do not change
  to_info_dict() output" if relevant. It is the ONLY thing the solver sees, so every assertion in the tests must follow from it.
- "edits": the reference implementation as anchored text edits: [{{"file": "...", "anchor": "...", "text": "...", "mode": "after|before|replace"}}].
  Each anchor must occur EXACTLY ONCE in that file at this commit (copy it verbatim from the sources above, include enough lines to be unique).
  Do not import heavy modules at module level (click has a light-imports test).
- "test_source": a pytest file (uses `import click` and click.testing.CliRunner; at least 12 tests; covers defaults, edge cases, error
  messages, interactions with existing options; must NOT need network). Tests must fail before the edits and pass after.
- "novelty_patterns": 1-3 regexes that match the new feature's identifiers and must not occur in current click.
JSON only."""

REPAIR = """Your previous draft of task "{task_id}" failed the automatic gates:
{reasons}

Previous JSON:
{previous}

Fix the problem(s) and return the full corrected JSON (same keys). Anchors must occur exactly once; keep tests deterministic."""


def _json(text: str) -> dict:
    """Parse a model reply: plain JSON, a fenced block, or the outermost {...} inside prose. Errors show a preview of the reply."""
    text = (text or "").strip()
    tries = [text]
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        tries.append(m.group(1).strip())
    if "{" in text and "}" in text:
        tries.append(text[text.index("{"): text.rindex("}") + 1])
    err = None
    for t in tries:
        try:
            return json.loads(t)
        except json.JSONDecodeError as exc:
            err = exc
    raise LLMError(f"reply is not valid JSON ({err}); starts with: {text[:200]!r} ... ends with: {text[-120:]!r}")


def spec_from_json(idea: dict, data: dict) -> FeatureSpec:
    edits = [Edit(e["file"], e["anchor"], e["text"], e.get("mode", "after")) for e in data["edits"]]
    for key in ("instruction", "test_source"):
        if not isinstance(data.get(key), str) or len(data[key]) < 50:
            raise LLMError(f"missing {key}")
    if not edits:
        raise LLMError("no edits")
    task_id = re.sub(r"[^a-z0-9-]+", "-", idea["task_id"].lower()).strip("-")
    return FeatureSpec(task_id=task_id, title=idea.get("title", task_id), recipe="llm-" + idea.get("subsystem", "other"),
                       subsystem=idea.get("subsystem", "other"), behaviours=list(idea.get("behaviours", [])),
                       instruction=data["instruction"], edits=edits, test_source=data["test_source"],
                       novelty_patterns=list(data.get("novelty_patterns") or []), difficulty=idea.get("difficulty", "medium"),
                       origin="llm", params={"idea": idea.get("summary", ""), "symbols": idea.get("symbols", [])})


class LLMProposer:
    def __init__(self, provider: Provider, root: Path, inventory: set[tuple[str, str]], base: str, taken: list[str]):
        self.p, self.root, self.inv, self.base, self.taken = provider, root, inventory, base, taken

    def ideas(self, n: int) -> list[dict]:
        out = self.p.complete(SYSTEM, PROPOSE.format(base=self.base, outline=inventory_outline(self.inv), taken=", ".join(self.taken), n=n))
        return _json(out)["ideas"][:n]

    def draft(self, idea: dict) -> FeatureSpec:
        sources = []
        for f, sym in idea.get("symbols", [])[:getattr(self.p, "context_symbols", 5)]:
            src = symbol_source(self.root, f, sym, getattr(self.p, "context_lines", 160))
            if src:
                sources.append(f"### {f} :: {sym}\n{src}")
        out = self.p.complete(SYSTEM, DRAFT.format(base=self.base, idea=json.dumps(idea), sources="\n\n".join(sources) or "(none found)"))
        spec = spec_from_json(idea, _json(out))
        spec.params["raw"] = out
        return spec

    def repair(self, spec: FeatureSpec, reasons: list[str]) -> FeatureSpec:
        out = self.p.complete(SYSTEM, REPAIR.format(task_id=spec.task_id, reasons="\n".join(f"- {r}" for r in reasons)[:3000],
                                                    previous=spec.params.get("raw", "")[:12000]))
        new = spec_from_json({"task_id": spec.task_id, "title": spec.title, "subsystem": spec.subsystem,
                              "behaviours": spec.behaviours, **{"summary": spec.params.get("idea", "")}}, _json(out))
        new.params["raw"], new.params["idea"], new.params["symbols"] = out, spec.params.get("idea"), spec.params.get("symbols")
        return new
