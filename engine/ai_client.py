"""Cliente de IA (Gemini via REST generateContent). Para trocar de modelo/provedor, reimplemente generate_json().

Segurança: a chave vem de variável de ambiente, vai em cabeçalho (nunca na URL) e nunca é registrada em logs.
Limites: contador diário de chamadas em data/ai_usage.json; espaçamento mínimo entre chamadas.
"""
import json
import os
import re
import time
from datetime import datetime, timezone

import requests

from . import storage, validation

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_last_call = [0.0]


class AIUnavailable(Exception):
    """Sem chave ou sem orçamento: operar em modo degradado."""


class AIError(Exception):
    """Falha da chamada ou saída inválida."""


def load_or(name, default):
    try:
        return storage.load(name)
    except FileNotFoundError:
        return default


def _today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def calls_today():
    return load_or("ai_usage.json", {"schema_version": 1, "days": {}})["days"].get(_today(), 0)


def _register_call():
    usage = load_or("ai_usage.json", {"schema_version": 1, "days": {}})
    usage["days"][_today()] = usage["days"].get(_today(), 0) + 1
    usage["days"] = dict(sorted(usage["days"].items())[-60:])
    storage.save("ai_usage.json", usage)


def build_body(prompt, schema, ai, legacy):
    gc = {"temperature": ai["temperature"], "maxOutputTokens": ai["max_output_tokens"]}
    if legacy:  # formato antigo: sem esquema no servidor; o esquema vai no prompt e é validado aqui
        gc["responseMimeType"] = "application/json"
        prompt += "\n\nResponda SOMENTE com JSON válido que siga exatamente este JSON Schema:\n" + json.dumps(schema)
    else:
        gc["responseFormat"] = {"text": {"mimeType": "application/json", "schema": schema}}
    return {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gc}


def extract_text(data):
    cands = data.get("candidates") or []
    if not cands:
        raise AIError("sem candidatos (resposta bloqueada ou vazia)")
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if not text.strip():
        raise AIError(f"resposta sem texto (finishReason={cands[0].get('finishReason')})")
    return text


def parse_json(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(t)
    except ValueError as e:
        raise AIError(f"JSON inválido: {str(e)[:80]}")


def _err_msg(r):
    try:
        return str(r.json()["error"]["message"])[:120]
    except Exception:
        return str(getattr(r, "text", ""))[:120]


def _model_state():
    return load_or("ai_usage.json", {"schema_version": 1, "days": {}}).get("model_state", {})


def _set_model_state(model, **kv):
    usage = load_or("ai_usage.json", {"schema_version": 1, "days": {}})
    usage.setdefault("model_state", {}).setdefault(model, {}).update(kv)
    storage.save("ai_usage.json", usage)


def _daily_quota_hit(status, msg):
    m = msg.lower()
    return status in (403, 404) or (status == 429 and ("perday" in m or "per day" in m or "daily" in m))


def generate_json(prompt, schema, settings, session=None, sleep=time.sleep):
    """Retorna (objeto_validado, modelo_usado). Levanta AIUnavailable ou AIError.
    Aprende por modelo: se o formato nativo der 400, passa a usar o legado direto (economiza cota);
    se o modelo estiver sem cota diária/indisponível, é pulado pelo resto do dia."""
    ai = settings["ai"]
    key = os.environ.get(ai["api_key_env"], "")
    if not key:
        raise AIUnavailable(f"variável {ai['api_key_env']} ausente")
    session = session or requests.Session()
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    errors = []
    for model in ai["models"]:
        ms = _model_state().get(model, {})
        if ms.get("unavailable_date") == _today():
            errors.append(f"{model}: sem cota/indisponível hoje")
            continue
        for legacy in ((True,) if ms.get("native") is False else (False, True)):
            if calls_today() >= settings["limits"]["max_gemini_calls_per_day"]:
                raise AIUnavailable("limite diário de chamadas atingido")
            wait = ai["seconds_between_calls"] - (time.monotonic() - _last_call[0])
            if wait > 0:
                sleep(wait)
            _register_call()
            _last_call[0] = time.monotonic()
            try:
                r = session.post(ENDPOINT.format(model=model), headers=headers,
                                 json=build_body(prompt, schema, ai, legacy), timeout=120)
            except requests.RequestException as e:
                errors.append(f"{model}: rede ({type(e).__name__})")
                break
            if r.status_code == 200:
                try:
                    obj = parse_json(extract_text(r.json()))
                    validation.validate(obj, schema)
                    return obj, model
                except (ValueError, AIError) as e:
                    errors.append(f"{model}: saída inválida ({str(e)[:90]})")
                    storage.append_log("WARNING", "ai_client", f"{model} legacy={legacy}: saída inválida {str(e)[:120]}")
                    break
            msg = _err_msg(r)
            storage.append_log("WARNING", "ai_client", f"tentativa falhou: {model} legacy={legacy} HTTP {r.status_code} {msg}")
            if r.status_code == 400 and not legacy:
                _set_model_state(model, native=False)  # lembra: este modelo não aceita o formato nativo
                continue
            errors.append(f"{model}: HTTP {r.status_code} {msg}")
            if _daily_quota_hit(r.status_code, msg):
                _set_model_state(model, unavailable_date=_today())
            if r.status_code == 429:
                sleep(30)
            break
    raise AIError("; ".join(errors)[:400])