"""MARKETS — probabilidades implícitas de mercados preditivos (Kalshi e Polymarket) como REFERÊNCIA externa.

Só dados públicos de leitura (sem chave). Mercado não é verdade: liquidez baixa, viés de azarão e manipulação existem;
por isso só entram mercados líquidos, com horizonte convertido e peso limitado. Conteúdo externo = dado não confiável.
"""
import json
import time
from datetime import datetime, timezone

import requests

from . import ai_client, probability, storage
from .collector import UA, sanitize

MODULE = "markets"
KALSHI = "https://external-api.kalshi.com/trade-api/v2"
POLY = "https://gamma-api.polymarket.com"


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _jl(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except ValueError:
            return []
    return x if isinstance(x, list) else []


def _days_until(iso, now):
    try:
        d = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return (d - now).total_seconds() / 86400
    except ValueError:
        return None


def kalshi_prob(m):
    bid, ask, last = _f(m.get("yes_bid_dollars")), _f(m.get("yes_ask_dollars")), _f(m.get("last_price_dollars"))
    if bid and ask and ask >= bid and ask - bid <= 0.10:
        return (bid + ask) / 2
    return last if last else None


def fetch_kalshi(session, max_pages, sleep):
    out, cursor = [], None
    for _ in range(max_pages):
        params = {"status": "open", "with_nested_markets": "true", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        r = session.get(f"{KALSHI}/events", params=params, timeout=40, headers=UA)
        r.raise_for_status()
        data = r.json()
        for e in data.get("events") or []:
            for m in e.get("markets") or []:
                p = kalshi_prob(m)
                if p is None or m.get("market_type") == "scalar":
                    continue
                sub = m.get("yes_sub_title") or ""
                out.append({"source": "kalshi", "market_id": m.get("ticker"), "title": sanitize(f"{e.get('title', '')} — {sub}" if sub else e.get("title", ""), 240),
                            "url": f"https://kalshi.com/markets/{str(e.get('series_ticker', '')).lower()}", "probability": round(p, 4),
                            "volume": _f(m.get("volume_fp")) or 0.0, "volume_24h": _f(m.get("volume_24h_fp")) or 0.0, "close_time": m.get("close_time")})
        cursor = data.get("cursor")
        if not cursor:
            break
        sleep(0.4)
    return out


def fetch_polymarket(session, queries, sleep):
    out, seen = [], set()
    for q in queries:
        r = session.get(f"{POLY}/public-search", params={"q": q, "limit_per_type": 10}, timeout=40, headers=UA)
        r.raise_for_status()
        data = r.json()
        for e in (data.get("events") if isinstance(data, dict) else None) or []:
            for m in e.get("markets") or []:
                if m.get("closed") or m.get("active") is False:
                    continue
                outs, prices = _jl(m.get("outcomes")), _jl(m.get("outcomePrices"))
                if "Yes" not in outs or len(prices) != len(outs):
                    continue  # só mercados binários Sim/Não
                p = _f(prices[outs.index("Yes")])
                mid = str(m.get("conditionId") or m.get("id") or m.get("slug"))
                if p is None or mid in seen:
                    continue
                seen.add(mid)
                title = sanitize(m.get("question") or e.get("title") or "", 240)
                out.append({"source": "polymarket", "market_id": mid, "title": title, "url": f"https://polymarket.com/event/{e.get('slug', '')}",
                            "probability": round(p, 4), "volume": _f(m.get("volumeNum") or m.get("volume")) or 0.0, "volume_24h": 0.0, "close_time": m.get("endDate")})
        sleep(0.4)
    return out


def matches(q, rec):
    t = rec["title"].lower()
    if not all(w.lower() in t for w in q.get("include", [])):
        return False
    if q.get("any") and not any(w.lower() in t for w in q["any"]):
        return False
    return not any(w.lower() in t for w in q.get("exclude", []))


def run(session=None, sleep=time.sleep, now=None):
    try:
        wl = storage.load_config("watchlist.json")
    except FileNotFoundError:
        return {"status": "skipped", "reason": "sem watchlist.json"}
    st, now = wl["settings"], now or datetime.now(timezone.utc)
    session = session or requests.Session()
    recs, errors = [], []
    if st.get("kalshi_enabled"):
        try:
            recs += fetch_kalshi(session, st["kalshi_max_pages"], sleep)
        except Exception as e:
            errors.append(f"kalshi: {str(e)[:150]}")
    if st.get("polymarket_enabled"):
        try:
            recs += fetch_polymarket(session, sorted({x for q in wl["questions"] for x in q.get("polymarket_queries", [])}), sleep)
        except Exception as e:
            errors.append(f"polymarket: {str(e)[:150]}")
    doc = ai_client.load_or("markets.json", {"schema_version": 1, "watch": {}, "history": [], "errors": []})
    day = now.strftime("%Y-%m-%d")
    hist = {(h["date"], h["source"], h["market_id"]): h for h in doc["history"]}
    lo, hi = st["market_window_days"]
    n_match = 0
    for q in wl["questions"]:
        ms = []
        for r in recs:
            d = _days_until(r["close_time"], now)
            if not matches(q, r) or d is None or not lo <= d <= hi:
                continue
            liquid = r["volume"] >= st["min_volume"].get(r["source"], 0)
            ms.append({**r, "liquid": liquid, "days_to_close": round(d, 1), "fetched_at": now.isoformat(timespec="seconds")})
            hist[(day, r["source"], r["market_id"])] = {"date": day, "watch_id": q["id"], "source": r["source"], "market_id": r["market_id"],
                                                         "probability": r["probability"], "volume": r["volume"]}
        ms.sort(key=lambda x: -x["volume"])
        n_match += len(ms)
        doc["watch"][q["id"]] = {"label": q["label"], "category": q["category"], "rarity": q.get("rarity"), "base_rate": q.get("base_rate"),
                                 "resolution_criteria": q["resolution_criteria"], "matches": ms[:8]}
    doc.update(updated_at=now.isoformat(timespec="seconds"), errors=errors, history=sorted(hist.values(), key=lambda h: (h["date"], h["market_id"]))[-20000:])
    storage.save("markets.json", doc)
    out = {"markets_scanned": len(recs), "matched": n_match, "errors": errors}
    storage.append_log("WARNING" if errors else "INFO", MODULE, "mercados atualizados", out)
    return out


def aggregate(matches, target_days, now):
    """Por fonte usa o mercado líquido de maior volume; converte o horizonte (risco constante); média igual entre fontes."""
    best = {}
    for m in matches:
        if not m.get("liquid"):
            continue
        d = _days_until(m["close_time"], now)
        p = probability.rescale_horizon(m["probability"], d, target_days) if d else None
        if p is not None and (m["source"] not in best or m["volume"] > best[m["source"]]["volume"]):
            best[m["source"]] = {**m, "p_adjusted": p}
    if not best:
        return None
    p = sum(b["p_adjusted"] for b in best.values()) / len(best)
    return p, [{"source": b["source"], "title": b["title"], "url": b["url"], "probability": b["probability"], "p_adjusted": round(b["p_adjusted"], 4),
                "volume": b["volume"], "close_time": b["close_time"]} for b in best.values()]


def reference_probability(watch_id, target_days, now=None):
    """Probabilidade de mercado para uma pergunta do watchlist, no horizonte do nosso evento. Retorna (p, referências) ou None."""
    now = now or datetime.now(timezone.utc)
    w = ai_client.load_or("markets.json", {"watch": {}})["watch"].get(watch_id)
    return aggregate(w["matches"], target_days, now) if w else None