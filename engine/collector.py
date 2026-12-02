"""WORLD OBSERVER — coleta de notícias (GDELT, RSS) e indicadores (World Bank).

Todo conteúdo externo é tratado como DADO NÃO CONFIÁVEL: é sanitizado e nunca interpretado como instrução.
Falha de uma fonte não interrompe as demais e nunca apaga dados anteriores.
"""
import hashlib
import html
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

import feedparser
import requests

from . import storage

MODULE = "collector"
UA = {"User-Agent": "PSYCHOHISTORY/0.1 (open research project)"}
GDELT_PAUSE_SECONDS = 12  # GDELT pede no máx. 1 requisição a cada 5 s
GDELT_RETRY_WAITS = (60,)  # espera (s) antes de cada nova tentativa após HTTP 429 (sobrescrito por settings)
TAG_RE = re.compile(r"<[^>]+>")
CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def sanitize(text, max_len=500):
    if not text:
        return ""
    t = html.unescape(str(text))
    t = TAG_RE.sub(" ", t)
    t = CTRL_RE.sub("", t)
    return re.sub(r"\s+", " ", t).strip()[:max_len]


def canonical_url(url):
    try:
        p = urlparse(str(url).strip())
    except ValueError:
        return None
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return None
    q = [(k, v) for k, v in parse_qsl(p.query)
         if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")]
    return urlunparse((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", "", urlencode(q), ""))


def domain_of(url):
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


def make_event(*, collector, category_hint, title, summary, source, url, published_at, collected_at, metadata=None):
    cu = canonical_url(url or "")
    title = sanitize(title, 300)
    if not cu or not title:
        return None
    meta = {sanitize(k, 40): sanitize(v, 100) for k, v in (metadata or {}).items() if v}
    return {
        "id": "EVT-" + hashlib.sha1(cu.encode()).hexdigest()[:16],
        "collector": collector,
        "category_hint": category_hint,
        "title": title,
        "summary": sanitize(summary, 600),
        "source": sanitize(source, 120),
        "domain": domain_of(cu),
        "url": cu,
        "published_at": published_at,  # data ORIGINAL; None se a fonte não informou (não inventamos)
        "collected_at": collected_at,
        "metadata": meta,
    }


# ---------------------------------------------------------------- GDELT
def parse_gdelt_date(s):
    try:
        return datetime.strptime(s, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        return None


def build_gdelt_query(keywords, lang="english"):
    terms = " OR ".join(f'"{k}"' if " " in k else k for k in keywords)
    return f"({terms}) sourcelang:{lang}"


def fetch_gdelt(dimension, keywords, doc_api, max_records, collected_at, session, timespan="12h", sleep=time.sleep, retry_waits=GDELT_RETRY_WAITS, diag=None):
    params = {"query": build_gdelt_query(keywords), "mode": "artlist", "format": "json",
              "maxrecords": int(max_records), "timespan": timespan, "sort": "datedesc"}
    r = session.get(doc_api, params=params, timeout=45, headers=UA)
    for wait in retry_waits:  # HTTP 429: espera e tenta de novo
        if r.status_code != 429:
            break
        sleep(wait)
        r = session.get(doc_api, params=params, timeout=45, headers=UA)
    r.raise_for_status()
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError("GDELT retornou resposta não-JSON (possível limite de uso ou erro de consulta)")
    out = []
    if diag is not None and not (data.get("articles") if isinstance(data, dict) else None):
        # resposta vazia: guarda diagnóstico para o log (GDELT às vezes responde {} sem erro HTTP)
        diag["note"] = sanitize(f"HTTP {r.status_code}; chaves={list(data)[:5] if isinstance(data, dict) else type(data).__name__}; "
                                f"timespan={timespan}; texto={getattr(r, 'text', '')[:150]}", 300)
    for a in data.get("articles", []) or []:
        ev = make_event(collector="gdelt", category_hint=dimension, title=a.get("title"), summary="",
                        source=a.get("domain"), url=a.get("url"), published_at=parse_gdelt_date(a.get("seendate")),
                        collected_at=collected_at,
                        metadata={"source_country": a.get("sourcecountry"), "language": a.get("language")})
        if ev:
            out.append(ev)
    return out


# ---------------------------------------------------------------- RSS
def parse_feed(content, feed_cfg, collected_at, limit):
    parsed = feedparser.parse(content)
    out = []
    for entry in parsed.entries[:limit]:
        pub = None
        tp = entry.get("published_parsed") or entry.get("updated_parsed")
        if tp:
            pub = datetime(*tp[:6], tzinfo=timezone.utc).isoformat(timespec="seconds")
        ev = make_event(collector="rss", category_hint=feed_cfg.get("category_hint"), title=entry.get("title"),
                        summary=entry.get("summary", ""), source=feed_cfg["name"], url=entry.get("link"),
                        published_at=pub, collected_at=collected_at)
        if ev:
            out.append(ev)
    return out


def fetch_rss(feed_cfg, collected_at, session, limit):
    r = session.get(feed_cfg["url"], timeout=30, headers=UA)
    r.raise_for_status()
    return parse_feed(r.content, feed_cfg, collected_at, limit)


# ---------------------------------------------------------------- World Bank
def fetch_worldbank(base_url, code, country, start_year, end_year, session):
    url = f"{base_url}/country/{country}/indicator/{code}"
    r = session.get(url, params={"format": "json", "per_page": 200, "date": f"{start_year}:{end_year}"},
                    timeout=45, headers=UA)
    r.raise_for_status()
    payload = r.json()
    if not isinstance(payload, list) or len(payload) < 2 or not payload[1]:
        return []
    pts = [{"date": str(row["date"]), "value": row["value"]} for row in payload[1] if row.get("value") is not None]
    return sorted(pts, key=lambda p: p["date"])


def merge_indicator(entry, country, new_points, fetched_at):
    """Atualiza a série e registra REVISÕES de valores já publicados (o World Bank revisa dados)."""
    old = {p["date"]: p["value"] for p in entry["countries"].get(country, [])}
    for p in new_points:
        if p["date"] in old and old[p["date"]] != p["value"]:
            entry["revisions_log"].append({"country": country, "date": p["date"], "old": old[p["date"]],
                                           "new": p["value"], "detected_at": fetched_at})
    entry["countries"][country] = new_points


# ---------------------------------------------------------------- orquestração
def pick_dimensions(dims, slot, per_run, override=None):
    """Rodízio determinístico: cada execução cobre `per_run` dimensões; em len(dims)/per_run execuções cobre todas."""
    if override:
        return [d for d in dims if d[0] == override]
    n = len(dims)
    start = (slot * per_run) % n
    return [dims[(start + i) % n] for i in range(per_run)]


def collect_news(settings, topics, sources, session, sleep, collected_at, slot=0):
    g = settings["gdelt"]
    budget = settings["limits"]["max_news_per_run"]
    events, report = [], []
    dims = list(topics["dimensions"].items())
    if sources["gdelt"]["enabled"]:
        chosen = pick_dimensions(dims, slot, g["dimensions_per_run"], os.environ.get("PSY_GDELT_DIMENSION"))
        per_dim = max(1, min(250, g["max_records_per_run"] // max(1, len(chosen))))
        for i, (dim, cfg) in enumerate(chosen):
            if i:
                sleep(GDELT_PAUSE_SECONDS)
            try:
                diag = {}
                ev = fetch_gdelt(dim, cfg["keywords"], sources["gdelt"]["doc_api"], per_dim, collected_at, session,
                                 timespan=g["timespan"], sleep=sleep, retry_waits=tuple(g["retry_waits"]), diag=diag)
                events += ev
                report.append({"source": f"gdelt:{dim}", "ok": True, "n": len(ev), **diag})
            except Exception as e:  # tolerância a falhas: segue para a próxima fonte
                report.append({"source": f"gdelt:{dim}", "ok": False, "error": str(e)[:200]})
    if sources["rss"]["enabled"]:
        for feed in sources["rss"]["feeds"]:
            remaining = max(0, budget - len(events))
            if remaining == 0:
                break
            try:
                ev = fetch_rss(feed, collected_at, session, min(remaining, 50))
                events += ev
                report.append({"source": f"rss:{feed['name']}", "ok": True, "n": len(ev)})
            except Exception as e:
                report.append({"source": f"rss:{feed['name']}", "ok": False, "error": str(e)[:200]})
    return events, report


def collect_indicators(settings, sources, session, fetched_at):
    wb = sources["world_bank"]
    report = []
    if not wb["enabled"]:
        return report
    doc = storage.load("indicators.json")
    end_year = datetime.now(timezone.utc).year
    for code, label in wb["indicators"].items():
        entry = doc["series"].setdefault(code, {"label": label, "countries": {}, "revisions_log": []})
        entry["last_fetched"] = fetched_at
        for country in wb["countries"]:
            try:
                pts = fetch_worldbank(wb["base_url"], code, country, wb["start_year"], end_year, session)
                if pts:
                    merge_indicator(entry, country, pts, fetched_at)
                report.append({"source": f"worldbank:{code}:{country}", "ok": True, "n": len(pts)})
            except Exception as e:
                report.append({"source": f"worldbank:{code}:{country}", "ok": False, "error": str(e)[:200]})
    storage.save("indicators.json", doc)
    return report


def run(session=None, sleep=time.sleep, slot=None):
    settings = storage.load_config("settings.json")
    topics = storage.load_config("topics.json")
    sources = storage.load_config("sources.json")
    session = session or requests.Session()
    collected_at = storage.now_iso()

    g = settings["gdelt"]
    if slot is None:
        slot = int(time.time() // (g["slot_hours"] * 3600))
    events, report = collect_news(settings, topics, sources, session, sleep, collected_at, slot)
    if slot % g["indicators_every_n_slots"] == 0 or os.environ.get("PSY_FORCE_INDICATORS"):
        report += collect_indicators(settings, sources, session, collected_at)

    doc = storage.load("events.json")
    known = {e["id"] for e in doc["events"]}
    new = []
    for e in events:
        if e["id"] not in known:  # nunca sobrescreve registro existente
            known.add(e["id"])
            new.append(e)
    doc["events"].extend(new)
    storage.save("events.json", doc)

    failed = [r for r in report if not r["ok"]]
    stats = {"slot": slot, "collected": len(events), "new_events": len(new), "sources_ok": len(report) - len(failed),
             "sources_failed": len(failed)}
    storage.append_log("WARNING" if failed else "INFO", MODULE, "coleta concluída", {**stats, "failures": failed[:20]})
    return stats, report
