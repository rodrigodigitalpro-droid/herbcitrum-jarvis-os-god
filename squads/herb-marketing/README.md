# HerbMarketing Squad — Conteúdo Orgânico HerbCitrum

Squad autônomo de marketing de conteúdo orgânico para **HerbCitrum**, calibrado para a persona **Claudinha**.

## O que este squad faz

Produz vídeos que vendem sem parecer propaganda. O pipeline completo vai do brief ao briefing
exportado para o Jarvis OS — com QA embutido que garante autenticidade em cada peça.

---

## 📡 Como os canais publicam HOJE

> Estado real da infraestrutura de publicação. Atualizado conforme integrações são implementadas.

| Canal | Modo | Como funciona |
|-------|------|---------------|
| **Instagram feed / Reels** | ✅ **Autopost automático** | Jarvis OS publica via Instagram Graph API assim que o conteúdo é aprovado (QA ≥ 75) e o autopost está ativado no dashboard. |
| **Instagram Stories** | 🔵 **Manual pelo CEO** | A app Meta NÃO tem permissão de Stories via API. O CEO pega o vídeo aprovado em `output/publicar_hoje/` e sobe direto no app. JARVIS pode sugerir quais cortes usar para Stories. |
| **Facebook Page** | 🔵 **Manual pelo CEO** | Sem permissão `pages_manage_posts`. CEO reaproveita o mesmo vídeo + legenda gerados para Instagram e posta na Página do Facebook manualmente. |
| **TikTok** | 🔵 **Manual pelo CEO** | Decisão estratégica: TikTok em modo manual indefinidamente (CAC 0, sem domínio próprio). CEO sobe o vídeo manualmente no app TikTok. O squad produz o vídeo já no formato ideal para TikTok (vertical, hook ≤ 3s, legenda curta). |

### Fluxo de publicação prático

```
Squad produz → Jarvis OS gera vídeo → Aprovado (QA ≥ 75)
       │
       ├─ Instagram feed/Reels → Jarvis OS publica automaticamente (quando autopost ativo)
       │
       ├─ Instagram Stories → CEO pega o mesmo arquivo e sobe no app (sugestão de corte pelo JARVIS)
       │
       ├─ Facebook Page → CEO reaproveita vídeo + legenda (mesmo arquivo, mesma cópia)
       │
       └─ TikTok → CEO sobe manualmente no app TikTok (arquivo já está no formato correto)
```

### O que JARVIS faz vs. o que o CEO faz

| Ação | JARVIS | CEO |
|------|--------|-----|
| Planejar, roteirizar, QA | ✅ Automático | — |
| Produzir o vídeo (Jarvis OS) | ✅ Automático | — |
| Publicar no Instagram feed | ✅ Automático (quando ativo) | — |
| Subir Stories no Instagram | — | ✅ Manual |
| Postar na Página do Facebook | — | ✅ Manual |
| Subir no TikTok | — | ✅ Manual |
| Sugerir cortes para Stories/TikTok | ✅ Pode indicar | — |

---

## 🚀 RODRIGO, COMO USAR ISSO HOJE?

### 1) Gerar um conteúdo completo

No Claude Code (neste projeto, jarvis-os-god):

```
@hm-orchestrator *produce inchaço
```

Substitua `inchaço` pela dor do dia:
- `inchaço` — barriga inchada, retenção
- `cansaço` — energia baixa, disposição
- `digestão` — intestino preso, desconforto
- `imunidade` — fica doente, resistência baixa
- `peso` — peso que não sai, estagnação

O squad vai executar automaticamente:
1. Clara valida a dor com a persona Claudinha
2. Sofia seleciona o melhor ângulo estratégico
3. Maya escreve 5 hooks e recomenda o melhor
4. Maya escreve o roteiro completo
5. Nico anota a direção visual
6. Lara escreve a legenda com CTA suave
7. Ana passa o QA — score mínimo 75/100

---

### 2) Fazer o handoff para o Jarvis OS

```
@hm-orchestrator *handoff-video inchaço
```

Este comando faz TUDO do passo 1 + exporta os arquivos no formato que o Jarvis lê:

```
integrations/jarvis-os/inputs/hm-YYYYMMDD-inchaco-001/
├── briefing.txt        ← arquivo principal para o Jarvis
├── notas_visuais.txt   ← direção visual para o editor
├── legenda_cta.txt     ← legenda pronta para publicar
└── pacote.json         ← backup completo
```

O comando também:
- Atualiza `dashboard/state.json` com o status
- Escreve a notificação em `notifications/outbox.json`
- Exibe no terminal o passo a passo para rodar o Jarvis

---

### 3) Rodar o Jarvis OS para gerar o vídeo

Após o handoff, o terminal mostrará o comando exato. Em geral:

**Windows (cmd):**
```cmd
copy "integrations\jarvis-os\inputs\hm-20260320-inchaco-001\briefing.txt" "..\jarvis-os\squads\squad1_content\data\briefing.txt"
cd ..\jarvis-os\squads\squad1_content
python coo_jarvis.py
```

**bash / WSL:**
```bash
cp integrations/jarvis-os/inputs/hm-20260320-inchaco-001/briefing.txt \
   ../jarvis-os/squads/squad1_content/data/briefing.txt

cd ../jarvis-os/squads/squad1_content
python coo_jarvis.py
```

O Jarvis vai:
- Sofia (CMO) validar o briefing
- Marcus escrever o roteiro final para vídeo
- Diretor definir cenas
- QA aprovar
- Editor (Submagic) montar o vídeo

**Vídeo final em:** `jarvis-os/squads/squad1_content/output/publicar_hoje/`

---

### 4) Ver o status no dashboard

Abra o arquivo:
```
jarvis-os-god/dashboard/state.json
```

Cada conteúdo produzido aparece em `contents[]` com:
- `id` — identificador único
- `status` — planejado → roteirizado → qa_aprovado → enviado_jarvis → video_pronto → publicado
- `qa_score` — pontuação de autenticidade orgânica
- `dor_foco`, `tipo_conteudo`, `funil`
- `timeline` — horário de cada etapa

---

### 5) Conexões futuras (próximo passo)

#### WhatsApp / Telegram

Quando quiser notificações em tempo real:

1. Configure `config/notifications.yaml`:
   - **WhatsApp:** escolha Evolution API ou Z-API, preencha `webhook_url` e `whatsapp_number`
   - **Telegram:** crie um bot via @BotFather, preencha `bot_token` e `chat_id`

2. Mude `enabled: false` para `enabled: true` no canal desejado

3. Para disparar as notificações pendentes:
   ```bash
   python notifications/sender.py
   ```

#### Dashboard visual

Quando quiser uma tela de monitoramento:

1. Crie `dashboard/api.py` usando o esqueleto em `dashboard/README.md`
2. Instale FastAPI: `pip install fastapi uvicorn`
3. Rode: `uvicorn dashboard.api:app --reload`
4. Acesse: `http://localhost:8000/api/state`

---

## Comandos Disponíveis

```bash
# Produzir conteúdo completo (sem exportar para Jarvis)
@hm-orchestrator *produce {dor}

# Produzir + exportar para Jarvis OS em um comando só
@hm-orchestrator *handoff-video {dor}

# Planejar calendário semanal
@hm-orchestrator *calendar

# Gerar conteúdo rápido (só hook + legenda)
@hm-scriptwriter *write-hook {dor}

# Planejar semana estratégica
@hm-strategist *plan-week

# Validar peça específica
@hm-qa *validate {conteudo}

# Produzir batch (ex: 3 conteúdos de uma vez)
@hm-orchestrator *produce-batch 3
```

---

## 7 Agentes Especializados

| Agente | Persona | Papel |
|--------|---------|-------|
| `@hm-orchestrator` | Orion | Coordena tudo, consolida outputs e faz handoff |
| `@hm-persona` | Clara | Guardiã da Claudinha — valida alinhamento da dor |
| `@hm-strategist` | Sofia | Decide ângulo, formato e mix de funil |
| `@hm-scriptwriter` | Maya | Escreve hook + roteiro completo |
| `@hm-director` | Nico | Direção visual e notas de gravação |
| `@hm-copywriter` | Lara | Legenda, CTA orgânica e link da bio |
| `@hm-qa` | Ana | QA — 10 dimensões, score 0–100, mínimo 75 |

---

## Workflows Disponíveis

| Workflow | Trigger | Uso |
|----------|---------|-----|
| `content-production` | `*produce {dor}` | Pipeline completo de conteúdo |
| `handoff-jarvis` | `*handoff-video {dor}` | Produção + exportação para Jarvis OS |
| `rapid-content` | `*write-hook {dor}` | Hook + legenda rápida |
| `content-calendar` | `*calendar` | Calendário semanal/mensal |

---

## Mix de Funil Recomendado

| Funil | % | Tipos de Conteúdo |
|-------|---|-------------------|
| Topo (descoberta) | 40% | storytelling, educativo, descoberta, pov |
| Meio (confiança) | 30% | before/after emocional, depoimento, bastidor |
| Fundo (ativação) | 30% | rotina matinal, oferta leve, resposta comentário |

---

## Persona Claudinha — Resumo Rápido

Mulher brasileira, 35–52 anos, classe C/D, rotina puxada, 2–4h de celular/dia.
Cansada de promessas que não cumprem. Compra pela **confiança** e **identificação**.
Para de assistir em 3 segundos se o hook não a pegar.

**Dores principais:** Inchaço, cansaço, digestão lenta, imunidade baixa, peso estagnado.

**Compra quando:** Se identifica, confia na criadora, o processo é simples, o preço faz sentido.

**O produto:** HerbCitrum — 1 cápsula/dia — suplemento herbal natural
**Link:** https://pagamentonaentrega.replit.app/
**Pagamento:** antecipado, na entrega ou pay after delivery

---

## Regras de Ouro do Conteúdo Orgânico

1. Os primeiros 3 segundos decidem tudo. Hook na alma da Claudinha.
2. 80% valor, 20% produto — nunca inverter essa proporção.
3. Nunca pareça anúncio. Pareça uma amiga contando uma descoberta.
4. Produto aparece no máximo 2× no vídeo.
5. CTA é convite, não pressão: "deixo no link da bio" > "compre agora".
6. Ambiente real (cozinha, quarto, banheiro) > estúdio, laboratório, academia.
7. Resultado específico + prazo real > promessa genérica.
8. Uma mensagem por vídeo. Sem lista de benefícios.

### Proibições visuais absolutas

- ❌ Homem praticando boxe, esporte radical, musculação
- ❌ Laboratório estéril, científico
- ❌ Fundo branco com produto centralizado
- ❌ Modelo perfeita em biquíni como resultado
- ❌ Jingle, intro animada ou trilha de anúncio
- ❌ Logo do produto nos primeiros 3 segundos

---

## Estrutura de Arquivos

```
squads/herb-marketing/
├── squad.yaml
├── README.md                    ← este arquivo
├── agents/                      # 7 agentes (Orion, Clara, Sofia, Maya, Nico, Lara, Ana)
├── tasks/                       # 10 tasks (inclui handoff-video)
├── workflows/                   # 4 workflows (inclui handoff-jarvis)
├── checklists/                  # 2 checklists (organic-feel + script-quality)
├── templates/                   # 3 templates (script, caption, jarvis-briefing)
├── data/                        # Claudinha, HerbCitrum, Content Types (com funil)
└── config/                      # Padrões e tech stack

integrations/
└── jarvis-os/
    ├── README.md                ← como fazer o handoff
    └── inputs/                  ← briefings exportados pelo squad

dashboard/
├── state.json                   ← estado de todos os conteúdos
└── README.md                    ← arquitetura e próximos passos

config/
└── notifications.yaml           ← configuração WhatsApp/Telegram

notifications/
├── outbox.json                  ← fila de notificações
└── sender.py                    ← script para enviar (conectar ao bot)
```

---

## QA Gate

Todo conteúdo passa pelo `hm-qa` (Ana) antes de sair. **Score mínimo: 75/100.**

Red flags reprovam automaticamente sem pontuação:
- Logo da marca nos primeiros 3s
- "Compre agora" / "Garanta o seu"
- Promessa médica ou número de emagrecimento
- #publi #publicidade #ad
- Homem, laboratório ou esporte de elite no visual

---

*Squad criado com AIOX God Mode v3.0 | Synkra AIOX | v2.0 — com integração Jarvis OS, Dashboard e Notificações*
