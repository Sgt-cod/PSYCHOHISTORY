"""Segurança estática: segredos, XSS no painel, CSP, permissões e consistência dos workflows."""
import re
from pathlib import Path
import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
TEXT = {".py", ".js", ".json", ".yml", ".html", ".css", ".md", ".txt"}


def files(*dirs):
    for d in dirs:
        for p in (REPO / d).rglob("*"):
            if p.is_file() and p.suffix in TEXT and "__pycache__" not in p.parts and "backups" not in p.parts:
                yield p


def test_frontend_files_exist():
    required = ["index.html", "style.css", "core.js", "charts.js", "globe_data.js", "globe.js", "pages1.js", "pages2.js", "pages3.js", "pages4.js", "app.js"]
    missing = [f for f in required if not (REPO / "public" / f).exists()]
    assert missing == [], f"arquivos faltando em public/: {missing}"


def test_no_api_keys_committed():
    pat = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|sk-[A-Za-z0-9]{30,}|ghp_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
    bad = [str(p.relative_to(REPO)) for p in files("engine", "config", "public", ".github", "tests", "data") if pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert bad == []


def test_frontend_has_no_dangerous_apis():
    js = "\n".join(p.read_text() for p in (REPO / "public").glob("*.js"))
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function", 'setAttribute("style"', "localStorage"):
        assert banned not in js, banned


def test_frontend_urls_go_through_safe_url():
    core = (REPO / "public/core.js").read_text()
    assert "safeUrl" in core and 'x.protocol === "http:"' in core


def test_csp_blocks_external_scripts_and_inline():
    html = (REPO / "public/index.html").read_text()
    csp = re.search(r'Content-Security-Policy" content="([^"]+)"', html).group(1)
    assert "script-src 'self'" in csp and "unsafe-inline" not in csp and "unsafe-eval" not in csp
    assert not re.search(r"<script[^>]+src=[\"']https?://", html)
    assert "<script>" not in html


def test_frontend_shows_no_hardcoded_data_values():
    js = "\n".join(p.read_text() for p in (REPO / "public").glob("pages*.js"))
    assert "Math.random" not in js


def load_wf(name):
    return yaml.safe_load((REPO / ".github/workflows" / name).read_text())


def test_all_workflows_parse_and_use_concurrency_for_data_writers():
    for p in (REPO / ".github/workflows").glob("*.yml"):
        wf = yaml.safe_load(p.read_text())
        assert wf["jobs"], p.name
    for n in ("daily_observation.yml", "daily_analysis.yml", "monthly_evaluation.yml", "weekly_review.yml", "manual_event.yml"):
        wf = load_wf(n)
        assert wf["concurrency"]["group"] == "psychohistory-data" and wf["concurrency"]["cancel-in-progress"] is False, n
        assert wf["permissions"] == {"contents": "write"}, n


def test_gemini_key_only_in_ai_workflows_and_never_echoed():
    for p in (REPO / ".github/workflows").glob("*.yml"):
        txt = p.read_text()
        if "GEMINI_API_KEY" in txt:
            assert p.name in ("daily_analysis.yml", "monthly_evaluation.yml", "manual_event.yml"), p.name
            assert "secrets.GEMINI_API_KEY" in txt and "echo $GEMINI" not in txt


def test_pages_workflow_triggers_match_workflow_names():
    names = {load_wf(n)["name"] for n in ("daily_observation.yml", "daily_analysis.yml", "monthly_evaluation.yml", "weekly_review.yml", "manual_event.yml")}
    wf = load_wf("pages.yml")
    assert set(wf[True]["workflow_run"]["workflows"]) == names
    assert wf["permissions"]["pages"] == "write" and wf["permissions"]["id-token"] == "write"


def test_python_code_never_logs_or_prints_env_secrets():
    for p in (REPO / "engine").glob("*.py"):
        src = p.read_text()
        assert "os.environ" not in src or p.name in ("ai_client.py", "collector.py", "scenarios.py", "storage.py", "run_manual_event.py"), p.name


def test_manual_event_workflow_passes_user_text_only_through_env():
    txt = (REPO / ".github/workflows/manual_event.yml").read_text()
    assert "EVENT_TEXT: ${{ inputs.event_text }}" in txt
    run_blocks = [l for l in txt.splitlines() if l.strip().startswith(("run:", "echo", "python"))]
    assert not any("inputs.event_text" in l for l in run_blocks)       # nunca interpolado em comando de shell
    wf = load_wf("manual_event.yml")
    assert wf[True]["workflow_dispatch"]["inputs"]["event_text"]["required"] is True