---
id: hm-orchestrator-handoff-video
name: "Handoff para Jarvis OS"
agent: hm-orchestrator
squad: herb-marketing
version: "1.0.0"
trigger: "@hm-orchestrator *handoff-video {dor}"
description: >
  Pipeline completo de produção + exportação de briefing no formato Jarvis OS.
  Executa o content-production workflow interno e, ao final, salva os artefatos
  na pasta de integração para que o coo_jarvis.py possa consumir.

inputs:
  - dor_foco: "Dor ou tema central do conteúdo (ex: inchaço, cansaço, digestão)"

outputs:
  - briefing_jarvis: "integrations/jarvis-os/inputs/{content_id}/briefing.txt"
  - notas_visuais: "integrations/jarvis-os/inputs/{content_id}/notas_visuais.txt"
  - legenda_cta: "integrations/jarvis-os/inputs/{content_id}/legenda_cta.txt"
  - pacote_completo: "integrations/jarvis-os/inputs/{content_id}/pacote.json"

pre_conditions:
  - "data/claudinha-persona.yaml existe e está carregado"
  - "data/herbcitrum-product.yaml existe com link_bio preenchido"
  - "Pasta integrations/jarvis-os/inputs/ existe ou pode ser criada"

post_conditions:
  - "briefing.txt salvo no formato exato do jarvis-os (campos 1–10 + ESTRUTURA)"
  - "dashboard/state.json atualizado com status 'enviado_jarvis'"
  - "notifications/outbox.json recebe evento HANDOFF_READY"

error_handling:
  on_qa_fail: "Não exportar — reprovar e notificar operador"
  on_write_error: "Logar erro em integrations/jarvis-os/errors.log"
---

# Task: Handoff para Jarvis OS

**Agente responsável:** Orion (@hm-orchestrator)
**Acionamento:** `@hm-orchestrator *handoff-video {dor}`

## O que esta task faz

Executa o pipeline completo de produção de conteúdo (content-production workflow),
e ao final exporta os artefatos no formato que o **Jarvis OS** consome.

O Jarvis OS lê `data/briefing.txt` dentro da pasta `squads/squad1_content/`.
Esta task grava o briefing em `integrations/jarvis-os/inputs/{content_id}/briefing.txt`
para que o operador (Rodrigo) copie manualmente **ou** um script de integração
mova automaticamente.

## Passos de Execução

### Passo 1 — Executar Content Production
Disparar o workflow `content-production` com a `dor_foco` informada.
Aguardar todos os 8 phases completarem com QA ≥ 75.

### Passo 2 — Gerar ID do Conteúdo
```
content_id = "hm-{YYYYMMDD}-{dor_foco_slug}-{seq}"
Exemplo: hm-20260320-inchaco-001
```

### Passo 3 — Montar briefing.txt no formato Jarvis OS

Usar o template `jarvis-briefing-template.md` preenchendo:

| Campo | Fonte |
|-------|-------|
| ID | content_id gerado |
| Tema | brief_estrategico.tema |
| Objetivo | brief_estrategico.objetivo |
| Tom de voz | "Empático, como uma amiga contando uma descoberta real" |
| Formato de Saída | "Vídeo Curto" |
| Viralização | brief_estrategico.tipo_viralizacao |
| Objetivo de Negócio | brief_estrategico.objetivo_negocio |
| Emoção Principal | brief_estrategico.emocao_principal |
| Hook Sugerido | hook_recomendado |
| Estrutura Roteiro | roteiro_completo (convertido para bullet points) |
| Notas Visuais | notas_visuais |
| Legenda CTA | copy_completa |

### Passo 4 — Salvar arquivos de integração

```
integrations/jarvis-os/inputs/{content_id}/
├── briefing.txt          ← arquivo principal que jarvis-os lê
├── notas_visuais.txt     ← direção visual para o editor
├── legenda_cta.txt       ← legenda pronta para publicação
└── pacote.json           ← todos os campos em JSON (para automação futura)
```

### Passo 5 — Atualizar Dashboard

Registrar no `dashboard/state.json`:
```json
{
  "id": "hm-20260320-inchaco-001",
  "data": "2026-03-20",
  "dor_foco": "inchaço",
  "tipo_conteudo": "storytelling",
  "funil": "topo",
  "status": "enviado_jarvis",
  "qa_score": 82,
  "briefing_path": "integrations/jarvis-os/inputs/hm-20260320-inchaco-001/briefing.txt"
}
```

### Passo 6 — Disparar Notificação

Escrever em `notifications/outbox.json`:
```json
{
  "evento": "HANDOFF_READY",
  "timestamp": "2026-03-20T14:30:00",
  "content_id": "hm-20260320-inchaco-001",
  "dor_foco": "inchaço",
  "qa_score": 82,
  "mensagem": "✅ Conteúdo pronto! ID: hm-20260320-inchaco-001 | Dor: inchaço | QA: 82/100\nBriefing em: integrations/jarvis-os/inputs/hm-20260320-inchaco-001/\n\nPróximo passo: copie briefing.txt para jarvis-os/squads/squad1_content/data/ e rode python coo_jarvis.py"
}
```

### Passo 7 — Instruir operador

Exibir ao operador (Rodrigo):

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
✅ HANDOFF PRONTO — {content_id}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
QA Score: {qa_score}/100
Dor foco: {dor_foco}
Tipo: {tipo_conteudo}

📁 Arquivos em:
  jarvis-os-god/integrations/jarvis-os/inputs/{content_id}/

▶ Para gerar o vídeo agora:
  1. Copie o briefing para o Jarvis OS:
     cp integrations/jarvis-os/inputs/{content_id}/briefing.txt \
        ../jarvis-os/squads/squad1_content/data/briefing.txt

  2. Rode o Jarvis OS:
     cd ../jarvis-os/squads/squad1_content
     python coo_jarvis.py

  3. O vídeo ficará em:
     jarvis-os/squads/squad1_content/output/publicar_hoje/
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

## Gates de Qualidade

| Gate | Condição | On Fail |
|------|----------|---------|
| QA Mínimo | score ≥ 75 | Não exportar, reportar ao operador |
| Campos obrigatórios | Todos os 10 campos do briefing preenchidos | Solicitar completar |
| Sem red flags | Nenhuma red flag ativa no QA | REPROVAR automático |

## Dependências

- Workflow: `content-production.yaml`
- Template: `jarvis-briefing-template.md`
- Tasks internas: todas as tasks do content-production
- Arquivos de saída: `dashboard/state.json`, `notifications/outbox.json`
