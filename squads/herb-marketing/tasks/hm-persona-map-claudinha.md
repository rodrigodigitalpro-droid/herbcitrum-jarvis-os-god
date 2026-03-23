---
id: hm-persona-map-claudinha
name: "Mapear e Validar Persona Claudinha"
agent: hm-persona
squad: herb-marketing
version: "1.0.0"
trigger: "*validate {conteudo} | *map-persona"

inputs:
  - conteudo: "Roteiro, copy ou ideia a validar (opcional — se ausente, gera snapshot da persona)"

outputs:
  - validacao_persona: "Análise de alinhamento com Claudinha"
  - insights: "Objeções antecipadas e gatilhos identificados"

execution_mode: direct
---

# Task: Mapear e Validar Persona Claudinha

## Processo de Validação

1. Carregar `data/claudinha-persona.yaml`
2. Analisar o conteúdo sob o olhar da Claudinha
3. Identificar pontos de identificação e pontos de fricção
4. Antecipar objeções que podem surgir
5. Entregar validação com linguagem e ajustes sugeridos

## Output: Validação de Persona

```
VALIDAÇÃO DE PERSONA — CLAUDINHA
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ALINHAMENTO GERAL: [ALTO / MÉDIO / BAIXO]

Pontos de identificação:
  ✅ [elemento que ressoa com Claudinha]
  ✅ [elemento que ressoa]

Pontos de fricção:
  ⚠️ [elemento que pode gerar estranhamento]
  ⚠️ [elemento]

Objeções antecipadas:
  → [objeção] | Mitigação: [o que o roteiro deve fazer]
  → [objeção] | Mitigação: [o que o roteiro deve fazer]

Linguagem:
  Problemática: "[termo/frase]" → Substituir por: "[alternativa]"

Gatilho emocional identificado: [qual]
Confiança que vai gerar: [alta/média/baixa] | Motivo: [por que]

RECOMENDAÇÃO: [texto para o hm-strategist]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
