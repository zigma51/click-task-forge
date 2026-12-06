import json
import os
from pathlib import Path

import pytest

from taskforge import llm
from taskforge.recipes.help_groups import HelpGroupsRecipe

CLICK = os.environ.get("CLICK_REPO")
BASE = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def _draft(spec, anchor_ok=True):
    edits = [{"file": e.file, "anchor": e.anchor if anchor_ok or i else "NOT IN THE FILE", "text": e.text, "mode": e.mode}
             for i, e in enumerate(spec.edits)]
    return json.dumps({"instruction": spec.instruction, "edits": edits, "test_source": spec.test_source,
                       "novelty_patterns": spec.novelty_patterns})


IDEAS = json.dumps({"ideas": [{"task_id": "Stub Help Headings", "title": "t", "subsystem": "help", "behaviours": ["x"],
                               "summary": "s", "symbols": [["src/click/core.py", "Command.format_options"]]}]})


def test_json_extraction_from_fenced_block():
    assert llm._json('```json\n{"a": 1}\n```') == {"a": 1}


def test_spec_from_json_rejects_incomplete():
    with pytest.raises(llm.LLMError):
        llm.spec_from_json({"task_id": "x"}, {"instruction": "short", "edits": [], "test_source": ""})


def test_provider_requires_key(monkeypatch):
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(llm.LLMError):
        llm.Gemini()


@pytest.mark.skipif(not CLICK, reason="set CLICK_REPO to a click clone")
def test_symbol_source_and_outline(tmp_path):
    from taskforge import analyzer
    from taskforge.repo import checkout
    root = checkout(CLICK, BASE, tmp_path / "w")
    assert "def format_options" in llm.symbol_source(root, "src/click/core.py", "Command.format_options")
    assert "src/click/core.py" in llm.inventory_outline(analyzer.inventory(root))


@pytest.mark.skipif(not CLICK, reason="set CLICK_REPO to a click clone")
def test_end_to_end_with_stub_and_repair(tmp_path):
    """Model answers: ideas, a draft with a broken anchor, then a repaired draft -> accepted after one repair."""
    from taskforge import pipeline
    spec = HelpGroupsRecipe().build(None)[0]
    stub = llm.Stub([IDEAS, _draft(spec, anchor_ok=False), _draft(spec)])
    rep = pipeline.run(Path(CLICK), BASE, tmp_path / "tasks", tmp_path / "work", count=1, python=os.environ.get("PYTHON", "python"),
                       mutants=10, provider=stub, llm_candidates=1, use_recipes=False)
    rec = rep["candidates"][0]
    assert rec["origin"] == "llm" and rec["repairs"] == 1 and rec["accepted"]
    assert "anchor" in stub.prompts[-1]          # the gate failure was fed back to the model
    assert rep["selected"] == ["stub-help-headings"]
    assert (tmp_path / "tasks" / "stub-help-headings" / "task.toml").exists()


def test_gemini_model_picker_prefers_newest_stable_pro():
    models = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-pro-exp", "gemini-2.5-flash-image", "gemini-3-pro-preview", "gemini-2.5-pro-tts", "text-embedding-004"]
    assert llm.Gemini.pick(models) == "gemini-2.5-pro"
    assert llm.Gemini.ranked(["gemini-2.5-flash", "gemini-omni-1.2-flash", "gemini-3.8-flash", "gemini-3.5-flash"])[0] == "gemini-3.8-flash"
    assert llm.Gemini.ranked(models)[:2] == ["gemini-2.5-pro", "gemini-2.5-flash"]
    assert llm.Gemini.pick(["gemini-2.5-flash", "gemini-2.0-flash"]) == "gemini-2.5-flash"
    assert llm.Gemini.pick(["text-embedding-004"]) is None


def test_gemini_404_falls_back(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    g = llm.Gemini("gemini-old")
    calls = []

    def fake_call(body):
        calls.append(g.model)
        if g.model == "gemini-old":
            raise llm.HTTPFailure(404, "not found")
        return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    monkeypatch.setattr(g, "_call", fake_call)
    monkeypatch.setattr(g, "available_models", lambda: ["gemini-2.5-flash", "gemini-9-pro"])
    assert g.complete("s", "p") == "{}" and calls == ["gemini-old", "gemini-9-pro"]


def test_gemini_skips_listed_but_failing_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    g = llm.Gemini("gemini-2.5-pro")

    def fake_call(body):
        if g.model == "gemini-2.5-pro":
            raise llm.HTTPFailure(404, "listed but not callable")
        return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    monkeypatch.setattr(g, "_call", fake_call)
    monkeypatch.setattr(g, "available_models", lambda: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-3.5-flash"])
    assert g.complete("s", "p") == "{}" and g.model == "gemini-3.5-flash"  # newest stable flash first


def test_gemini_quota_429_tries_next_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    g = llm.Gemini("gemini-2.5-pro")

    def fake_call(body):
        if g.model != "gemini-3.5-flash":
            raise llm.HTTPFailure(429 if g.model != "gemini-2.5-pro" else 404, "quota")
        return {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    monkeypatch.setattr(g, "_call", fake_call)
    monkeypatch.setattr(g, "available_models", lambda: ["gemini-2.5-pro", "gemini-3.8-flash", "gemini-3.5-flash"])
    assert g.complete("s", "p") == "{}" and g.model == "gemini-3.5-flash"


def test_dotenv_loads_without_overriding(tmp_path, monkeypatch):
    from taskforge.dotenv import load_dotenv
    (tmp_path / ".env").write_text("# c\nGEMINI_API_KEY=\"abc\"\nexport TASKFORGE_MODEL=m1\nEXISTING=file\nEMPTY=\n")
    monkeypatch.setenv("EXISTING", "real")
    for k in ("GEMINI_API_KEY", "TASKFORGE_MODEL", "EMPTY"):
        monkeypatch.setenv(k, "x")      # registers the variable with monkeypatch so it is restored (removed) after the test
        monkeypatch.delenv(k)
    assert load_dotenv(tmp_path) == [tmp_path / ".env"]
    assert os.environ["GEMINI_API_KEY"] == "abc" and os.environ["TASKFORGE_MODEL"] == "m1"
    assert os.environ["EXISTING"] == "real" and "EMPTY" not in os.environ


def test_groq_requires_key_and_parses(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(llm.LLMError):
        llm.Groq()
    monkeypatch.setenv("GROQ_API_KEY", "k")
    g = llm.make_provider("groq")
    monkeypatch.setattr(g, "_call", lambda s, p, **kw: {"choices": [{"message": {"content": "{\"ok\": 1}"}}]})
    assert g.complete("s", "p") == '{"ok": 1}'


def test_groq_model_fallback(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    g = llm.Groq("gone-model")

    def call(s, p, **kw):
        if g.model == "gone-model":
            raise llm.HTTPFailure(404, "model_not_found")
        return {"choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr(g, "_call", call)
    monkeypatch.setattr(g, "available_models", lambda: ["llama-3.3-70b-versatile", "other"])
    assert g.complete("s", "p") == "{}" and g.model == "llama-3.3-70b-versatile"


def test_retry_after_parsing():
    assert llm._retry_after(llm.HTTPFailure(429, "Please try again in 7.5s.")) == 8.5
    assert llm._retry_after(llm.HTTPFailure(429, "try again in 500ms")) == 0.5
    assert llm._retry_after(llm.HTTPFailure(429, "quota exceeded")) is None


def test_transient_503_is_retried(monkeypatch):
    calls = []

    def once(url, payload, headers, timeout=None):
        calls.append(1)
        if len(calls) < 3:
            raise llm.HTTPFailure(503, "busy")
        return {"ok": True}

    monkeypatch.setattr(llm, "_post_once", once)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert llm._post("u", {}, {}) == {"ok": True} and len(calls) == 3


def test_groq_json_failure_retries_same_model_without_json_mode(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    g = llm.Groq("openai/gpt-oss-120b")
    seen = []

    def call(s, p, json_mode=True, max_tokens=None):
        seen.append((g.model, json_mode, max_tokens))
        if json_mode:
            raise llm.HTTPFailure(400, "Failed to generate JSON. See 'failed_generation'")
        return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}

    monkeypatch.setattr(g, "_call", call)
    assert g.complete("s", "p") == "{}"
    assert [x[:2] for x in seen] == [("openai/gpt-oss-120b", True), ("openai/gpt-oss-120b", False)]


def test_json_extracts_from_prose_and_reports_preview():
    assert llm._json('Sure! Here it is:\n{"a": {"b": 2}}\nHope that helps') == {"a": {"b": 2}}
    with pytest.raises(llm.LLMError, match="starts with"):
        llm._json("I cannot do that")


def test_groq_output_budget_respects_tpm(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    g = llm.Groq()
    small = g.room("s" * 500, "p" * 6000)
    assert 1800 <= small <= 6000 and small + (6500 / 3.0) < 8000
    with pytest.raises(llm.LLMError, match="TPM"):
        g.room("s", "p" * 20000)


def test_openrouter_defaults_and_free_filter(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(llm.LLMError, match="OPENROUTER_API_KEY"):
        llm.OpenRouter()
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    o = llm.make_provider("openrouter")
    assert o.model.endswith(":free") and o.tpm >= 60000 and o.context_symbols == 5
    ids = ["anthropic/claude-x", "foo/bar:free", "qwen/qwen3-coder:free", "openai/gpt-oss-120b:free"]
    assert o.usable(ids) == ["openai/gpt-oss-120b:free", "qwen/qwen3-coder:free", "foo/bar:free"]
    assert o.room("s", "p" * 9000) == 12000


def test_model_scoring_prefers_big_coder_models(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    o = llm.OpenRouter()
    big = o.score({"id": "qwen/qwen3-coder-480b-a35b:free", "context_length": 262144, "supported_parameters": ["response_format"]})
    mid = o.score({"id": "meta-llama/llama-3.3-70b-instruct:free", "context_length": 131072, "supported_parameters": []})
    small = o.score({"id": "google/gemma-3-4b-it:free", "context_length": 32000, "supported_parameters": []})
    vision = o.score({"id": "qwen/qwen2.5-vl-72b-instruct:free", "context_length": 32000, "supported_parameters": []})
    assert big > mid > small and mid > vision


def test_auto_select_skips_failing_probe(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    o = llm.OpenRouter()
    monkeypatch.setattr(o, "rank_models", lambda: [(50.0, "a:free"), (40.0, "b:free")])

    def probe(m):
        return (m == "b:free", 3.0, "" if m == "b:free" else "429")

    monkeypatch.setattr(o, "probe", probe)
    assert o.auto_select() == "b:free" and o.model == "b:free"


def test_truncated_reply_is_retried_with_more_room(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    o = llm.OpenRouter()
    sizes = []

    def call(s, p, json_mode=True, max_tokens=None):
        sizes.append(max_tokens)
        done = len(sizes) > 1
        return {"choices": [{"message": {"content": "{}" if done else '{"a": "cut'}, "finish_reason": "stop" if done else "length"}]}

    monkeypatch.setattr(o, "_call", call)
    assert o.complete("s", "p") == "{}" and sizes[1] == 2 * sizes[0]
    assert o.extra_body()["reasoning"]["effort"] == "low"


def test_openrouter_switches_model_when_rate_limited(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    o = llm.OpenRouter("a:free")

    def call(s, p, json_mode=True, max_tokens=None):
        if o.model == "a:free":
            raise llm.HTTPFailure(429, "shared pool")
        return {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}

    monkeypatch.setattr(o, "_call", call)
    monkeypatch.setattr(o, "rank_models", lambda: [(9.0, "a:free"), (8.0, "b:free")])
    assert o.complete("s", "p") == "{}" and o.model == "b:free"


def test_bynara_provider(monkeypatch):
    monkeypatch.delenv("BYNARA_API_KEY", raising=False)
    with pytest.raises(llm.LLMError, match="BYNARA_API_KEY"):
        llm.Bynara()
    monkeypatch.setenv("BYNARA_API_KEY", "sk-nry-x")
    b = llm.make_provider("bynara")
    assert b.BASE == "https://router.bynara.id/v1" and b.model == "deepseek-v4-pro" and b.extra_body() == {}
    assert b.usable(["deepseek-v4-pro", "whisper-large", "kimi-k2.5"]) == ["deepseek-v4-pro", "kimi-k2.5"]
    assert b.score({"id": "deepseek-v4-pro"}) > b.score({"id": "deepseek-v4-flash"}) > b.score({"id": "tiny-mini"})


def test_insufficient_credits_is_not_retried(monkeypatch):
    calls = []

    def once(url, payload, headers, timeout=None):
        calls.append(1)
        raise llm.HTTPFailure(429, '{"error":{"message":"Insufficient credits. Please topup"}}')

    monkeypatch.setattr(llm, "_post_once", once)
    monkeypatch.setattr(llm.time, "sleep", lambda s: pytest.fail("must not wait"))
    with pytest.raises(llm.HTTPFailure):
        llm._post("u", {}, {})
    assert len(calls) == 1


def test_bazaarlink_provider(monkeypatch):
    monkeypatch.delenv("BAZAARLINK_API_KEY", raising=False)
    with pytest.raises(llm.LLMError, match="BAZAARLINK_API_KEY"):
        llm.BazaarLink()
    monkeypatch.setenv("BAZAARLINK_API_KEY", "sk-bl-x")
    b = llm.make_provider("bazaarlink")
    assert b.BASE == "https://api.bazaarlink.ai/v1" and b.model == "auto:free" and b.extra_body() == {}
    assert b.usable(["openai/gpt-5.4-mini", "qwen/qwen3-coder:free", "auto:free"]) == ["auto:free", "qwen/qwen3-coder:free"]
    assert b.usable(["openai/gpt-5.4-mini", "x/y-embed"]) == ["openai/gpt-5.4-mini"]


def test_base_url_override(monkeypatch):
    monkeypatch.setenv("BAZAARLINK_API_KEY", "k")
    monkeypatch.setenv("TASKFORGE_BASE_URL", "https://bazaarlink.ai/api/v1/")
    assert llm.BazaarLink().BASE == "https://bazaarlink.ai/api/v1"
