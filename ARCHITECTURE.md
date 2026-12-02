# PSYCHOHISTORY — Arquitetura

> The future is not known. It is modeled.

## Fluxo de dados
```
fontes externas (GDELT, RSS, World Bank)         <- dados NÃO CONFIÁVEIS
        │  collector.py  (sanitiza, ID estável, nunca sobrescreve)
        ▼
data/events.json, data/indicators.json            <- memória bruta (append-only)
        │  processor.py  (classifica, agrupa duplicatas, relevância, alertas)
        ▼
data/clusters.json, data/world_state.json
        │  analyzer.py (Gemini)         [Etapa 4]
        │  forecaster.py / probability.py [Etapa 6]
        ▼
data/forecasts.json (imutável) + revisions.json (append-only)
        │  evaluator.py (Brier, calibração) [Etapa 7]
        ▼
data/evaluations.json, accuracy.json  ──►  public/ (painel)  [Etapa 9]
```

## Regras invariantes
1. Previsão original nunca é sobrescrita; mudanças = nova revisão.
2. Conteúdo externo é dado, nunca instrução.
3. Falha de fonte ou de IA não apaga dados nem derruba a rotina.
4. Cobertura jornalística ≠ confirmação factual ≠ interpretação da IA (campos separados).
5. Relevância ≠ probabilidade. Nº de notícias nunca é probabilidade.
6. Painel só exibe dados reais; sem dados, mostra "sem informação".

## Limitações conhecidas (Etapas 2–3)
- GDELT: títulos em inglês (filtro `sourcelang:english`); `source_country` é o país do veículo, não do evento.
- Países nos textos são detectados por gazetteer mínimo (`config/countries.json`).
- Agrupamento por similaridade de título (Jaccard): pode falhar com paráfrases muito diferentes.
- Pesos de relevância e confiabilidade de fontes são heurísticas iniciais, configuráveis e ainda não calibradas.
- Relações entre clusters são co-ocorrências, não causalidade.
- Alertas de indicadores usam z-score simples; indicam anomalia estatística, não previsão.
- Feeds RSS em `sources.json` são candidatos não verificados em desenvolvimento.
