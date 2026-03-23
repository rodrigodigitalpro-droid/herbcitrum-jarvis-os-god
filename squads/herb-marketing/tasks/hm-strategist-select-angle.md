---
id: hm-strategist-select-angle
name: "Selecionar Ângulo de Conteúdo"
agent: hm-strategist
squad: herb-marketing
version: "1.0.0"
trigger: "*select-angle {inputs}"

inputs:
  - tipo_desejado: "Formato desejado (opcional)"
  - dor_desejada: "Dor específica (opcional)"
  - historico_recente: "Últimos 3 formatos publicados (para evitar repetição)"

outputs:
  - brief_estrategico: "Brief completo para o hm-scriptwriter"

pre_conditions:
  - "Insights da persona validados pelo hm-persona"

post_conditions:
  - "Brief com: formato, jornada, dor, gatilho, ângulo, duração, plataforma, CTA direcional"

execution_mode: direct
---

# Task: Selecionar Ângulo de Conteúdo

## Processo de Seleção

1. Verificar histórico recente (evitar repetição de formato)
2. Identificar qual dor está sub-representada no mix atual
3. Identificar estágio da jornada mais necessário (topo/meio/fundo)
4. Selecionar formato mais adequado do `data/content-types.yaml`
5. Definir ângulo narrativo específico
6. Gerar brief completo

## Output: Brief Estratégico

```
BRIEF ESTRATÉGICO — [DATA]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Tipo de conteúdo:    [formato]
Estágio da jornada:  [descoberta/consideração/decisão]
Dor foco:            [dor específica]
Gatilho emocional:   [identificação/esperança/urgência/confiança]
Ângulo narrativo:    [descrição do ângulo — ex: "mulher que pensava que cansaço era normal"]
Duração alvo:        [X segundos]
Plataforma:          [Instagram Reels / TikTok]
Tom de referência:   [ex: "como contaria para uma amiga no zap"]
Resultado a destacar: [ex: "barriga mais leve em 5 dias"]
CTA direcional:      [ex: "link na bio para quem quiser tentar"]

Objeções a antecipar:
  - [objeção 1 identificada pelo hm-persona]
  - [objeção 2]

Contexto de mix:
  - Último formato publicado: [formato]
  - Dor mais recente: [dor]
  - Decisão: [por que este ângulo agora]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
