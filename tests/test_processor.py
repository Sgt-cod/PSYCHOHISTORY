from datetime import datetime, timezone, timedelta
from engine import processor, storage, collector

NOW = datetime(2026, 6, 10, tzinfo=timezone.utc)


def ev(i, title, domain="example.com", days_ago=0, hint="geopolitics", sc=None):
    t = (NOW - timedelta(days=days_ago)).isoformat(timespec="seconds")
    e = collector.make_event(collector="gdelt", category_hint=hint, title=title, summary="", source=domain,
                             url=f"https://{domain}/{i}", published_at=t, collected_at=t,
                             metadata={"source_country": sc})
    return e


def test_similarity_and_classification():
    topics = storage.load_config("topics.json")
    assert processor.jaccard(processor.tokens("Russia faces new sanctions over war"),
                             processor.tokens("New sanctions on Russia over the war")) > 0.5
    cat, hits = processor.classify("Central bank raises interest rates as inflation climbs", topics)
    assert cat == "economy" and "inflation" in hits["economy"]
    assert processor.classify("Cat photo contest results", topics) == (None, {})


def test_pipeline_dedup_relevance_and_state(data_dir):
    events = [
        ev(1, "Russia faces new sanctions over Ukraine war", "bbc.co.uk", sc="United Kingdom"),
        ev(2, "New sanctions on Russia over Ukraine war", "apnews.com", sc="United States"),
        ev(3, "Russia sanctions Ukraine war escalate", "news.un.org"),
        ev(4, "Local bakery wins award", "example.org", days_ago=20),
    ]
    doc = storage.load("events.json"); doc["events"] = events; storage.save("events.json", doc)
    stats = processor.process(now=NOW)
    clusters = storage.load("clusters.json")["clusters"]
    big = max(clusters, key=lambda c: c["n_articles"])
    assert big["n_articles"] >= 2 and stats["duplicates_merged"] >= 1
    assert {"RUS", "UKR"} <= set(big["countries_mentioned"])
    assert 0 <= big["relevance"] <= 1
    assert big["factual_confirmation"] == "unverified"   # cobertura != confirmação
    bakery = next(c for c in clusters if "bakery" in c["title"].lower())
    assert bakery["relevance"] < big["relevance"]
    assert storage.load("world_state.json")["status"] == "observing"
    ids_before = {c["id"] for c in clusters}
    processor.process(now=NOW)                            # idempotente: IDs estáveis
    assert {c["id"] for c in storage.load("clusters.json")["clusters"]} == ids_before


def test_indicator_alert_uses_changes_not_levels():
    cfg = storage.load_config("relevance.json")
    # população crescente e regular: NÃO deve alertar
    pop = [{"date": str(2000 + i), "value": 1000 + 10 * i + (i % 2)} for i in range(20)]
    # PIB estável com choque no último ano: deve alertar
    gdp = [{"date": str(2000 + i), "value": 3.0 + (i % 2) * 0.2} for i in range(15)] + [{"date": "2015", "value": -8.0}]
    ind = {"series": {"POP": {"label": "pop", "countries": {"WLD": pop}}, "GDP": {"label": "gdp", "countries": {"WLD": gdp}}}}
    alerts = processor.indicator_alerts(ind, cfg)
    assert [a["indicator"] for a in alerts] == ["GDP"]
