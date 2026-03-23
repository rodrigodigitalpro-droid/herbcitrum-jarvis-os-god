# Dashboard HerbCitrum — Documentação

## Visão Geral

O `state.json` é o coração do monitoramento. Cada conteúdo produzido pelo squad
`herb-marketing` registra sua entrada aqui, e os status evoluem conforme o pipeline avança.

## Schema de um conteúdo em `contents[]`

```json
{
  "id": "hm-20260320-inchaco-001",
  "data_criacao": "2026-03-20T14:30:00",
  "dor_foco": "inchaço",
  "tipo_conteudo": "storytelling",
  "funil": "topo",
  "plataforma_alvo": "Instagram Reels",
  "status": "publicado",
  "qa_score": 82,
  "briefing_path": "integrations/jarvis-os/inputs/hm-20260320-inchaco-001/briefing.txt",
  "timeline": {
    "planejado": "2026-03-20T10:00:00",
    "roteirizado": "2026-03-20T11:30:00",
    "qa_aprovado": "2026-03-20T12:00:00",
    "enviado_jarvis": "2026-03-20T12:05:00",
    "video_pronto": "2026-03-20T14:00:00",
    "publicado": null
  },
  "jarvis_output": {
    "video_path": null,
    "post_id": null
  },
  "metricas": {
    "views": 0,
    "saves": 0,
    "shares": 0,
    "clicks_bio": 0,
    "_coletado_em": null
  }
}
```

## Ciclo de Status

```
planejado
   ↓
roteirizado
   ↓
qa_aprovado
   ↓
enviado_jarvis        ← herb-marketing termina aqui
   ↓
video_pronto          ← jarvis-os entrega aqui
   ↓
publicado             ← nico_publicador.py ou manual
```

## Status do Pipeline (summary.pipeline_status)

| Valor | Significado |
|-------|-------------|
| `verde` | Funcionando normalmente |
| `amarelo` | Avisos — verificar logs |
| `vermelho` | Bloqueado — intervenção necessária |

## Como atualizar o dashboard manualmente

Abra `dashboard/state.json` e:

1. Adicione uma entrada em `contents[]`
2. Atualize `summary.hoje.*` com os contadores
3. Atualize `_last_updated` com a data/hora atual

## Arquitetura sugerida para dashboard visual

### Opção A — Simples (recomendada para começar)

```
dashboard/state.json
       ↓
dashboard/api.py          ← FastAPI servindo o JSON em /api/state
       ↓
dashboard/index.html      ← HTML simples com Chart.js
```

**Implementação estimada:** 2h de trabalho, sem dependências externas

### Opção B — Intermediária

```
dashboard/state.json
       ↓
dashboard/api.py          ← FastAPI
       ↓
Retool / Grafana / Metabase (self-hosted ou cloud gratuito)
```

**Vantagem:** Dashboard bonito sem escrever frontend

### Opção C — Integrada com jarvis-os

Sincronizar `dashboard/state.json` com
`jarvis-os/squads/squad1_content/data/dashboard_state.json`
usando um script de merge que roda após cada produção.

## Como expor via API (fundação)

```python
# dashboard/api.py — esqueleto pronto para usar
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import json, os

app = FastAPI(title="HerbCitrum Dashboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATE_PATH = os.path.join(os.path.dirname(__file__), "state.json")

@app.get("/api/state")
def get_state():
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

@app.get("/api/contents")
def get_contents():
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)
    return state.get("contents", [])

@app.get("/api/summary")
def get_summary():
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        state = json.load(f)
    return state.get("summary", {})

# Para rodar: uvicorn dashboard.api:app --reload --port 8000
```

## Próximos passos sugeridos

1. [ ] Criar `dashboard/api.py` com o esqueleto acima
2. [ ] Criar `dashboard/index.html` com tabela + contadores
3. [ ] Conectar métricas reais do Instagram via Graph API
4. [ ] Criar webhook para atualizar status quando jarvis-os finalizar vídeo
5. [ ] Integrar notificação WhatsApp/Telegram quando vídeo ficar pronto
