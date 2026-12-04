# PSYCHOHISTORY — Global Civilization Intelligence & Prediction System

> *The future is not known. It is modeled.*

Laboratório experimental de custo zero: observa o mundo, formula previsões probabilísticas verificáveis, preserva o
histórico, revisa probabilidades sem apagar o passado e audita a própria precisão (Brier Score). Não afirma conhecer o futuro.

## Status
- [x] Etapa 1 — Estrutura · [x] 2 — World Observer · [x] 3 — Data Processor · [x] 4 — Analytical Engine (Gemini)
- [x] Etapa 5 — Memória · [x] 6 — Prediction Engine · [x] 7 — Accuracy Engine · [x] 8 — Cenários
- [x] Etapa 9 — Command Center (painel) · [x] 10 — Automação · [x] 11 — Testes e validação

## Rotinas automáticas (GitHub Actions)
| Workflow | Quando | O que faz |
|---|---|---|
| Daily Observation | a cada 4 h | coleta GDELT (1 dimensão por rodada), RSS, World Bank; processa e agrupa |
| Daily Analysis | diário | análise por dimensão (Gemini), previsões estatísticas e da IA, revisões |
| Weekly Review | domingo | integridade, validação de JSON, backup, arquivamento, relatório semanal (+ mensal na 1ª semana) |
| Monthly Evaluation | dias 1 e 15 | resolve previsões vencidas, Brier/calibração, cenários (a cada 28 dias) |
| Deploy Dashboard | após cada rotina | publica o painel no GitHub Pages |

## Configuração
1. Secret `GEMINI_API_KEY` (Settings → Secrets and variables → Actions).
2. **Settings → Pages → Source: GitHub Actions** (necessário para o painel).
3. Para confirmar manualmente um resultado: edite `config/manual_resolutions.json` (yes/no exigem `source_url`).

## Testar localmente
```
pip install -r requirements.txt
pytest
```

Veja `ARCHITECTURE.md` (fluxo, regras invariantes, limitações).

## Limitações honestas
- Com poucas previsões avaliadas, o sistema declara "amostra insuficiente" em vez de afirmar precisão.
- Mapa do painel mostra bolhas em centroides aproximados, sem contornos de países.
- Índice de risco sistêmico é heurístico (atenção a eventos de alto impacto), não é probabilidade nem foi calibrado.
- Cobertura jornalística não é confirmação factual; relevância não é probabilidade.