import json
from datetime import datetime, timezone
import pytest
from engine import ai_client, analyzer, storage

NOW = datetime(2026, 6, 10, 12, tzinfo=timezone.utc)
ANALYSIS = {"summary": "Resumo.", "relevant_events": [{"cluster_id": "CLU-a", "why_relevant": "x"},
            {"cluster_id": "CLU-INVENTADO", "why_relevant": "y"}], "emerging_trends": ["t"], "stability_factors": [],
            "instability_factors": ["i"], "possible_consequences": [], "cross_dimension_links": [],
            "uncertainties": ["u"], "insufficient_evidence": False}


class Resp:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._b, self.text = status, body, text

    def json(self):
        if self._b is None:
            raise ValueError()
        return self._b


def gem(obj):
    return Resp(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}, "finishReason": "STOP"}]})


class PostSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json})
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "SEGREDO123")


def cluster(i, cat="economy"):
    return {"id": f"CLU-{i}", "title": f"Titulo {i}", "category": cat, "secondary_categories": [], "relevance": 0.5,
            "n_articles": 2, "domains": ["a.com"], "countries_mentioned": [], "evidence_level": "media_coverage",
            "first_collected": NOW.isoformat(), "event_ids": [f"EVT-{i}"]}


def seed_clusters(data_dir):
    d = storage.load("clusters.json"); d["clusters"] = [cluster("a")]; storage.save("clusters.json", d)


def test_no_key_is_unavailable(data_dir, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ai_client.AIUnavailable):
        ai_client.generate_json("p", {}, storage.load_config("settings.json"), PostSession([gem({})]))


def test_success_key_in_header_not_url(data_dir, key):
    s = PostSession([gem({"a": 1})])
    obj, model = ai_client.generate_json("p", {"type": "object"}, storage.load_config("settings.json"), s, sleep=lambda x: None)
    assert obj == {"a": 1} and model == "gemini-3.5-flash"
    assert "SEGREDO123" not in s.calls[0]["url"] and s.calls[0]["headers"]["x-goog-api-key"] == "SEGREDO123"
    assert "responseFormat" in s.calls[0]["json"]["generationConfig"]


def test_400_falls_back_to_legacy_format(data_dir, key):
    s = PostSession([Resp(400, {"error": {"message": "bad"}}), gem({"a": 1})])
    obj, _ = ai_client.generate_json("p", {"type": "object"}, storage.load_config("settings.json"), s, sleep=lambda x: None)
    assert "responseMimeType" in s.calls[1]["json"]["generationConfig"] and obj == {"a": 1}


def test_429_falls_back_to_next_model(data_dir, key):
    waits = []
    s = PostSession([Resp(429, {"error": {"message": "quota"}}), gem({"a": 1})])
    obj, model = ai_client.generate_json("p", {"type": "object"}, storage.load_config("settings.json"), s, sleep=waits.append)
    assert model == "gemini-3.1-flash-lite" and 30 in waits


def test_invalid_output_raises_without_leaking_key(data_dir, key):
    s = PostSession([Resp(200, {"candidates": [{"content": {"parts": [{"text": "isto nao e json"}]}}]})])
    with pytest.raises(ai_client.AIError) as e:
        ai_client.generate_json("p", {"type": "object"}, storage.load_config("settings.json"), s, sleep=lambda x: None)
    assert "SEGREDO123" not in str(e.value)


def test_daily_budget_enforced(data_dir, key):
    st = storage.load_config("settings.json"); st["limits"]["max_gemini_calls_per_day"] = 0
    with pytest.raises(ai_client.AIUnavailable):
        ai_client.generate_json("p", {}, st, PostSession([gem({})]), sleep=lambda x: None)


def test_analyzer_ok_drops_invented_ids_and_is_idempotent(data_dir, key):
    seed_clusters(data_dir)
    s = PostSession([gem(ANALYSIS)])
    st = analyzer.run(s, sleep=lambda x: None, now=NOW)
    assert st["ok"] == 1 and st["degraded"] == 5          # só 'economy' tinha dados
    rec = next(a for a in storage.load("analyses.json")["analyses"] if a["status"] == "ok")
    assert [e["cluster_id"] for e in rec["relevant_events"]] == ["CLU-a"] and rec["dropped_event_ids"] == ["CLU-INVENTADO"]
    n_calls = len(s.calls)
    analyzer.run(s, sleep=lambda x: None, now=NOW)
    assert len(s.calls) == n_calls                        # não gasta cota de novo


def test_degraded_without_key_then_replaced_when_ai_returns(data_dir, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    seed_clusters(data_dir)
    st = analyzer.run(PostSession([gem(ANALYSIS)]), sleep=lambda x: None, now=NOW)
    assert st["degraded"] == 6 and st["ok"] == 0
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    analyzer.run(PostSession([gem(ANALYSIS)]), sleep=lambda x: None, now=NOW)
    docs = storage.load("analyses.json")["analyses"]
    assert len(docs) == 6 and sum(a["status"] == "ok" for a in docs) == 1


def test_native_400_is_remembered_and_daily_quota_skips_model(data_dir, key):
    st = storage.load_config("settings.json")
    s = PostSession([Resp(400, {"error": {"message": "bad"}}), gem({"a": 1}), gem({"a": 2})])
    ai_client.generate_json("p", {"type": "object"}, st, s, sleep=lambda x: None)
    n = len(s.calls)
    ai_client.generate_json("p", {"type": "object"}, st, s, sleep=lambda x: None)
    assert len(s.calls) == n + 1 and "responseMimeType" in s.calls[-1]["json"]["generationConfig"]   # direto no legado
    s2 = PostSession([Resp(429, {"error": {"message": "Quota exceeded: GenerateRequestsPerDay"}}), gem({"a": 1})])
    _, model = ai_client.generate_json("p", {"type": "object"}, st, s2, sleep=lambda x: None)
    assert model == "gemini-3.1-flash-lite"
    s3 = PostSession([gem({"a": 1})])
    ai_client.generate_json("p", {"type": "object"}, st, s3, sleep=lambda x: None)
    assert "gemini-3.5-flash" not in s3.calls[0]["url"]            # pulado no resto do dia