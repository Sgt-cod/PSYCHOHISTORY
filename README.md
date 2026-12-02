# PSYCHOHISTORY — Global Civilization Intelligence & Prediction System

> *The future is not known. It is modeled.*

Sistema experimental, de custo zero, que coleta eventos mundiais, gera previsões probabilísticas verificáveis,
preserva o histórico e audita a própria precisão (Brier Score). Não afirma conhecer o futuro.

## Status
- [x] Etapa 1 — Estrutura
- [x] Etapa 2 — World Observer
- [x] Etapa 3 — Data Processor
- [ ] Etapas 4–11

## Configuração
1. Crie o repositório no GitHub e envie estes arquivos.
2. Settings → Secrets and variables → Actions → crie `GEMINI_API_KEY` (chave gratuita do Google AI Studio).
3. Settings → Pages → Source: branch `main`, pasta `/public` (ou via Actions).

## Testar localmente
```
pip install -r requirements.txt
pytest
```

Veja `ARCHITECTURE.md` para fluxo de dados, regras invariantes e limitações.

## Rodar a observação
Actions → *Daily Observation* → Run workflow. Resultado no Job summary e em `data/`.
