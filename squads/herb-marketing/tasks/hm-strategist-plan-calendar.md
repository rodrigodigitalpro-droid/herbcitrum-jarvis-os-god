---
id: hm-strategist-plan-calendar
name: "Planejar Calendário de Conteúdo"
agent: hm-strategist
squad: herb-marketing
version: "1.0.0"
trigger: "*plan-week | *plan-month | *calendar"

inputs:
  - periodo: "Semana ou mês"
  - volume: "Número de posts por semana (padrão: 5–7)"
  - plataformas: "Lista de plataformas ativas"

outputs:
  - calendario: "Tabela de conteúdo com dia, formato, dor, estágio, plataforma"

execution_mode: direct
---

# Task: Planejar Calendário de Conteúdo

## Mix Semanal Padrão

| Qtd | Tipo | Estágio | Objetivo |
|-----|------|---------|----------|
| 2–3 | Descoberta / Rotina / POV | Topo | Crescer audiência |
| 1–2 | Educativo / Resposta | Meio | Construir autoridade |
| 1 | Depoimento / Before-After | Fundo | Converter seguidoras |

## Output: Calendário Semanal

```
CALENDÁRIO SEMANAL — HERBCITRUM
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SEG │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
TER │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
QUA │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
QUI │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
SEX │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
SAB │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]
DOM │ [Formato] │ [Dor] │ [Plataforma] │ [Estágio]

Lógica do mix:
  [Justificativa das escolhas — por que essa sequência]

Próximo conteúdo a produzir:
  [Dia] — [Formato] — [Dor] — @hm-orchestrator *produce [tipo]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
