"""Esquemas e validações. Toda saída de IA passa por aqui antes de tocar a memória."""
import jsonschema

DIMENSIONS = ["economy", "geopolitics", "technology", "demography", "environment", "society"]
LEVELS = ["low", "medium", "high"]


def _strs(desc, n=8):
    return {"type": "array", "items": {"type": "string"}, "maxItems": n, "description": desc}


ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "description": "Resumo da situação, baseado só nos dados fornecidos."},
        "relevant_events": {"type": "array", "maxItems": 8, "items": {
            "type": "object",
            "properties": {"cluster_id": {"type": "string", "description": "ID exato fornecido nos dados."},
                           "why_relevant": {"type": "string"}},
            "required": ["cluster_id", "why_relevant"]}},
        "emerging_trends": _strs("Tendências emergentes apoiadas nos dados."),
        "stability_factors": _strs("Fatores de estabilidade."),
        "instability_factors": _strs("Fatores de instabilidade."),
        "possible_consequences": _strs("Possíveis consequências (hipóteses, não fatos)."),
        "cross_dimension_links": _strs("Relações com outras dimensões."),
        "uncertainties": _strs("Incertezas e limitações desta análise."),
        "insufficient_evidence": {"type": "boolean", "description": "true se os dados não bastam para analisar."},
    },
    "required": ["summary", "relevant_events", "emerging_trends", "stability_factors", "instability_factors",
                 "possible_consequences", "cross_dimension_links", "uncertainties", "insufficient_evidence"],
}

FORECAST_SCHEMA = {
    "type": "object",
    "properties": {
        "forecasts": {"type": "array", "maxItems": 3, "items": {
            "type": "object",
            "properties": {
                "description": {"type": "string", "description": "Evento objetivo e verificável, com limiar e fonte."},
                "category": {"type": "string", "enum": DIMENSIONS},
                "probability": {"type": "number", "minimum": 0, "maximum": 1},
                "horizon_days": {"type": "integer", "enum": [30, 90, 180, 365]},
                "resolution_criteria": {"type": "string", "description": "Critério objetivo para decidir SIM/NÃO."},
                "resolution_source": {"type": "string"},
                "indicators": _strs("Indicadores relacionados.", 6),
                "evidence_cluster_ids": _strs("IDs de agrupamentos fornecidos que sustentam a previsão.", 6),
                "assumptions": _strs("Premissas.", 6),
                "invalidating_factors": _strs("Fatores que invalidariam a previsão.", 6),
                "alternative_scenarios": _strs("Cenários alternativos.", 4),
                "analysis_confidence": {"type": "string", "enum": LEVELS},
                "data_quality": {"type": "string", "enum": LEVELS},
                "rarity": {"type": "string", "enum": ["common", "rare"], "description": "rare = evento historicamente muito pouco frequente."},
                "base_rate": {"type": "number", "minimum": 0, "maximum": 1, "description": "Taxa histórica de referência do tipo de evento no horizonte."},
                "base_rate_reasoning": {"type": "string"},
                "watch_id": {"type": "string", "description": "ID de pergunta monitorada, se a previsão for sobre ela."}},
            "required": ["description", "category", "probability", "horizon_days", "resolution_criteria",
                         "resolution_source", "indicators", "evidence_cluster_ids", "assumptions",
                         "invalidating_factors", "alternative_scenarios", "analysis_confidence", "data_quality"]}},
        "revisions": {"type": "array", "maxItems": 10, "items": {
            "type": "object",
            "properties": {"forecast_id": {"type": "string"}, "new_probability": {"type": "number", "minimum": 0, "maximum": 1},
                           "evidence_cluster_ids": _strs("IDs fornecidos que justificam a revisão.", 6),
                           "justification": {"type": "string"}},
            "required": ["forecast_id", "new_probability", "evidence_cluster_ids", "justification"]}},
        "notes": {"type": "string"},
    },
    "required": ["forecasts", "revisions", "notes"],
}


def validate(data, schema):
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as e:
        raise ValueError(e.message[:200])


def check_proposal(p, valid_ids, allowed_horizons):
    """Regras além do esquema. Retorna (ids_de_evidência_válidos, problemas)."""
    problems = []
    if len(p["description"].strip()) < 20:
        problems.append("descrição curta/vaga")
    if len(p["resolution_criteria"].strip()) < 30:
        problems.append("critério de resolução insuficiente")
    if p["horizon_days"] not in allowed_horizons:
        problems.append("horizonte não permitido")
    if not 0 <= p["probability"] <= 1:
        problems.append("probabilidade fora de [0,1]")
    br = p.get("base_rate")
    if p.get("rarity") == "rare" and br is None and not p.get("watch_id"):
        problems.append("evento raro sem taxa de referência (base_rate)")
    if br is not None and not 0.0005 <= br <= 0.95:
        problems.append("base_rate fora de [0,0005; 0,95]")
    ids = [i for i in p["evidence_cluster_ids"] if i in valid_ids]
    if not ids:
        problems.append("sem evidência válida (IDs inexistentes)")
    return ids, problems