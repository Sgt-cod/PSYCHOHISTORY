import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def test_all_data_and_config_json_load_with_schema_version():
    for folder in ("data", "config"):
        for p in (REPO / folder).glob("*.json"):
            d = json.loads(p.read_text(encoding="utf-8"))
            assert d.get("schema_version") == 1, p.name


def test_topics_cover_all_dimensions():
    s = json.loads((REPO / "config/settings.json").read_text())
    t = json.loads((REPO / "config/topics.json").read_text())
    assert set(s["dimensions"]) == set(t["dimensions"])


def test_relevance_weights_sum_to_one():
    w = json.loads((REPO / "config/relevance.json").read_text())["weights"]
    assert abs(sum(w.values()) - 1.0) < 1e-9
