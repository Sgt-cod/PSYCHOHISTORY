"""DATA PROCESSOR — classificação, deduplicação por similaridade, relevância e alertas de indicadores.

Relevância mede IMPORTÂNCIA ESTIMADA do agrupamento de notícias. NÃO é probabilidade de ocorrência
e a quantidade de notícias não é usada como medida de probabilidade.
"""
import math
import re
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import storage

MODULE = "processor"
STOP = set("the a an of to in on for and or at by with from as is are was were be been it its this that after "
           "over into new says say amid about will has have had not but more than".split())


def tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 2}


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def _kw_match(kw, text):
    return re.search(r"\b" + re.escape(kw) + r"\b", text) is not None


def classify(text, topics):
    """Retorna (categoria_principal|None, {dimensão: [keywords encontradas]})."""
    low = text.lower()
    hits = {d: [k for k in cfg["keywords"] if _kw_match(k, low)] for d, cfg in topics["dimensions"].items()}
    hits = {d: k for d, k in hits.items() if k}
    if not hits:
        return None, {}
    best = max(hits, key=lambda d: len(hits[d]))
    return best, hits


def find_countries(text, gazetteer):
    """Uma única expressão regular com os nomes do mais longo ao mais curto: 'South Sudan' não marca também 'Sudan'."""
    rx = gazetteer.get("_re")
    if rx is None:
        names = sorted(gazetteer["countries"], key=len, reverse=True)
        rx = gazetteer["_re"] = re.compile(r"(?<!\w)(?:" + "|".join(re.escape(n) for n in names) + r")(?!\w)")
    found, regions = set(), set()
    for m in rx.finditer(text):
        iso, region = gazetteer["countries"][m.group(0)]
        found.add(iso)
        if region != "Other":
            regions.add(region)
    return found, regions


def source_reliability(domain, rel):
    for tier in ("institutional", "established_media"):
        for d, score in rel[tier].items():
            if domain == d or domain.endswith("." + d):
                return score, tier
    return rel["default"], "unrated"


def _dt(s):
    return datetime.fromisoformat(s)


def cluster_events(events, topics, threshold):
    """Agrupamento guloso por similaridade de título. ID do cluster = ID do evento mais antigo coletado."""
    clusters = []
    for e in sorted(events, key=lambda x: (x["collected_at"], x["id"])):
        tk = tokens(e["title"])
        placed = None
        for c in clusters:
            if jaccard(tk, c["_tokens"]) >= threshold:
                placed = c
                break
        if placed is None:
            placed = {"id": "CLU-" + e["id"][4:], "_tokens": tk, "events": []}
            clusters.append(placed)
        placed["events"].append(e)
    return clusters


def build_cluster_record(c, topics, gaz, rel, now, rel_cfg):
    evs = c["events"]
    text = " ".join(e["title"] + " " + e["summary"] for e in evs)
    cat, hits = classify(text, topics)
    if cat is None:
        hints = Counter(e["category_hint"] for e in evs if e["category_hint"])
        cat = hints.most_common(1)[0][0] if hints else "unclassified"
    countries, regions = find_countries(text, gaz)
    domains = sorted({e["domain"] for e in evs})
    rels = [source_reliability(d, rel) for d in domains]
    pubs = [e["published_at"] for e in evs if e["published_at"]]
    first_collected = min(e["collected_at"] for e in evs)
    keywords = sorted({k for ks in hits.values() for k in ks})
    return {
        "id": c["id"],
        "title": evs[0]["title"],
        "category": cat,
        "secondary_categories": sorted(d for d in hits if d != cat),
        "matched_keywords": keywords,
        "event_ids": [e["id"] for e in evs],
        "domains": domains,
        "n_articles": len(evs),
        "n_domains": len(domains),
        "countries_mentioned": sorted(countries),
        "regions": sorted(regions),
        "source_countries": sorted({e["metadata"].get("source_country") for e in evs if e["metadata"].get("source_country")}),
        "first_published": min(pubs) if pubs else None,
        "first_collected": first_collected,
        "last_collected": max(e["collected_at"] for e in evs),
        # cobertura jornalística != confirmação factual
        "evidence_level": "institutional_source" if any(t == "institutional" for _, t in rels) else "media_coverage",
        "factual_confirmation": "unverified",
        "_reliability": max((s for s, _ in rels), default=rel["default"]),
        "_impact_hits": sum(1 for t in rel_cfg["high_impact_terms"] if _kw_match(t, text.lower())),
    }


def score_relevance(rec, now, history_kw_counts, rel_cfg):
    w = rel_cfg["weights"]
    age_days = max(0.0, (now - _dt(rec["first_collected"])).total_seconds() / 86400)
    comp = {
        "impact": min(1.0, rec["_impact_hits"] / 2),
        "breadth": min(1.0, (len(rec["countries_mentioned"]) + len(rec["regions"])) / 6),
        "reliability": rec["_reliability"],
        "novelty": 1 / (1 + age_days / 3),
        "trend_link": min(1.0, (sum(history_kw_counts.get(k, 0) for k in rec["matched_keywords"]) /
                                max(1, len(rec["matched_keywords"]))) / 5) if rec["matched_keywords"] else 0.0,
        "coverage": min(1.0, rec["n_domains"] / 5),
    }
    comp = {k: round(v, 3) for k, v in comp.items()}
    return round(sum(w[k] * comp[k] for k in w), 3), comp


def find_relations(clusters, top_n=200, max_rel=300):
    """Co-ocorrência (países ou palavras-chave compartilhados). NÃO implica causalidade."""
    top = sorted(clusters, key=lambda c: -c["relevance"])[:top_n]
    rels = []
    for i, a in enumerate(top):
        for b in top[i + 1:]:
            sc = set(a["countries_mentioned"]) & set(b["countries_mentioned"])
            sk = set(a["matched_keywords"]) & set(b["matched_keywords"])
            if len(sc) >= 2 or len(sk) >= 3:
                rels.append({"a": a["id"], "b": b["id"], "kind": "co-occurrence",
                             "shared_countries": sorted(sc), "shared_keywords": sorted(sk),
                             "weight": len(sc) + len(sk)})
    return sorted(rels, key=lambda r: -r["weight"])[:max_rel]


def indicator_alerts(indicators, rel_cfg):
    """Sinaliza variação mais recente muito fora do padrão histórico de variações (z-score das diferenças).
    Usa diferenças e não níveis para não marcar séries com tendência (ex.: população). Sinal estatístico, não previsão."""
    alerts = []
    for code, entry in indicators["series"].items():
        for country, pts in entry["countries"].items():
            vals = [p["value"] for p in pts]
            if len(vals) < rel_cfg["min_points_for_alert"]:
                continue
            diffs = [b - a for a, b in zip(vals, vals[1:])]
            hist, last = diffs[:-1], diffs[-1]
            sd = statistics.pstdev(hist)
            if sd == 0:
                continue
            z = (last - statistics.mean(hist)) / sd
            if abs(z) >= rel_cfg["indicator_alert_zscore"]:
                alerts.append({"indicator": code, "label": entry["label"], "country": country,
                               "date": pts[-1]["date"], "value": vals[-1], "previous": vals[-2],
                               "change": round(last, 4), "zscore": round(z, 2)})
    return alerts


def process(now=None):
    settings = storage.load_config("settings.json")
    topics = storage.load_config("topics.json")
    rel_cfg = storage.load_config("relevance.json")
    rel = storage.load_config("source_reliability.json")
    gaz = storage.load_config("countries.json")
    now = now or datetime.now(timezone.utc)

    events = storage.load("events.json")["events"]
    start = now - timedelta(days=settings["limits"]["max_history_days_processed"])
    window = [e for e in events if _dt(e["collected_at"]) >= start]
    window_ids = {e["id"] for e in window}
    old = storage.load("clusters.json")["clusters"]
    kept = [c for c in old if not (set(c["event_ids"]) & window_ids)]

    raw = cluster_events(window, topics, rel_cfg["cluster_similarity"])
    recs = [build_cluster_record(c, topics, gaz, rel, now, rel_cfg) for c in raw]

    older = [c for c in kept + recs if _dt(c["first_collected"]) < now - timedelta(days=3)]
    hist = Counter(k for c in older for k in c["matched_keywords"])
    for r in recs:
        r["relevance"], r["relevance_components"] = score_relevance(r, now, hist, rel_cfg)
        r.pop("_reliability"); r.pop("_impact_hits")

    all_clusters = kept + recs
    storage.save("clusters.json", {"schema_version": 1, "generated_at": now.isoformat(timespec="seconds"),
                                   "clusters": all_clusters, "relations": find_relations(recs)})

    indicators = storage.load("indicators.json")
    alerts = indicator_alerts(indicators, rel_cfg)
    state = storage.load("world_state.json")
    state.update({"status": "observing", "last_update": storage.now_iso(), "events_monitored": len(events),
                  "clusters": len(all_clusters), "indicator_alerts": alerts})
    storage.save("world_state.json", state)
    stats = {"events": len(events), "clusters": len(all_clusters), "new_or_rebuilt": len(recs),
             "duplicates_merged": len(window) - len(recs), "indicator_alerts": len(alerts)}
    storage.append_log("INFO", MODULE, "processamento concluído", stats)
    return stats