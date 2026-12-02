import shutil
from pathlib import Path
import pytest
from engine import storage

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Cópia isolada dos JSONs INICIAIS VAZIOS (tests/initial_data), nunca dos dados reais coletados."""
    d = tmp_path / "data"
    shutil.copytree(REPO / "tests" / "initial_data", d)
    (d / "backups").mkdir()
    monkeypatch.setattr(storage, "DATA_DIR", d)
    return d


class FakeResp:
    def __init__(self, json_data=None, content=b"", status=200):
        self._json, self.content, self.status_code = json_data, content, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


class FakeSession:
    """Roteia por substring da URL: {'gdeltproject': resp, ...}. Valor Exception => levanta."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls.append((url, params))
        for key, val in self.routes.items():
            if key in url:
                if isinstance(val, Exception):
                    raise val
                if isinstance(val, list):  # sequência de respostas
                    return val.pop(0) if len(val) > 1 else val[0]
                return val
        raise RuntimeError("rota não mockada: " + url)
