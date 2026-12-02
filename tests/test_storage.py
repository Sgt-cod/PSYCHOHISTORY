import json, pytest
from engine import storage


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    for n, k in [("forecasts.json", "forecasts"), ("revisions.json", "revisions")]:
        (tmp_path / n).write_text(json.dumps({"schema_version": 1, k: []}))


def test_forecast_is_immutable():
    f = {"id": "F1", "probability": 0.6}
    storage.add_forecast(f)
    with pytest.raises(ValueError):
        storage.add_forecast({"id": "F1", "probability": 0.9})


def test_revision_keeps_original():
    storage.add_forecast({"id": "F1", "probability": 0.6})
    storage.add_revision("F1", 0.7, ["x"], "novo dado")
    storage.add_revision("F1", 0.5, ["y"], "outro dado")
    revs = storage.load("revisions.json")["revisions"]
    assert revs[1]["previous_probability"] == 0.7
    assert storage.load("forecasts.json")["forecasts"][0]["probability"] == 0.6
