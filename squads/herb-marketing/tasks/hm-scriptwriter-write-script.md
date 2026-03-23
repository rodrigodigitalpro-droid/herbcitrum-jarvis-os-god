---
id: hm-scriptwriter-write-script
name: "Escrever Roteiro Completo"
agent: hm-scriptwriter
squad: herb-marketing
version: "1.0.0"
trigger: "*write-script {brief}"

inputs:
  - brief_estrategico: "Output completo do hm-strategist"
  - hook_escolhido: "Hook aprovado do hm-scriptwriter-write-hook"

outputs:
  - roteiro_completo: "Roteiro com timecodes, tom e notas de interpretação"

pre_conditions:
  - "Brief estratégico disponível"
  - "Hook definido"

post_conditions:
  - "Roteiro com estrutura completa: hook + desenvolvimento + prova + CTA"
  - "Duração estimada compatível com plataforma"
  - "Produto mencionado no máximo 2x"
  - "Nenhuma promessa médica"

execution_mode: direct
---

# Task: Escrever Roteiro Completo

## Instruções de Execução

1. Leia o brief estratégico completo
2. Use o hook escolhido como abertura exata
3. Construa o desenvolvimento seguindo a estrutura da persona Claudinha
4. Adicione prova específica e real
5. Finalize com CTA suave

## Template de Roteiro

```
ROTEIRO COMPLETO — [TIPO] — HerbCitrum
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PLATAFORMA: [Instagram Reels / TikTok]
DURAÇÃO: [X–Y segundos]
DOR: [dor foco]
ÂNGULO: [ângulo narrativo]

───────────────────────────────────────
[0:00–0:03] HOOK
───────────────────────────────────────
[Texto exato — escrever como ela vai falar]
[Nota de interpretação: tom, expressão]

───────────────────────────────────────
[0:03–0:20] DESENVOLVIMENTO — Problema
───────────────────────────────────────
[A criadora descreve o problema que ela mesma vivia]
[Use detalhes específicos que a Claudinha reconhece]
[Nota: pode olhar levemente para o lado aqui, como quem lembra]

───────────────────────────────────────
[0:20–0:35] DESENVOLVIMENTO — Descoberta
───────────────────────────────────────
[Como ela encontrou o produto / o que mudou]
[O produto aparece aqui, 1x, de forma casual]
[Ex: "comecei a tomar o HerbCitrum, que é um suplemento herbal, e..."]

───────────────────────────────────────
[0:35–0:45] PROVA
───────────────────────────────────────
[Resultado específico com prazo real]
[Ex: "em uns 5 dias eu já sentia a diferença na barriga"]
[Nota: sem exagero, sem promessa médica]

───────────────────────────────────────
[0:45–0:55] CTA
───────────────────────────────────────
[CTA suave — de amiga, não de vendedor]
[Ex: "quem quiser tentar, deixei o link da bio"]

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NOTAS:
- Menções ao produto: [N] (máx. 2)
- Promessas médicas: NENHUMA
- Palavras de pressão: NENHUMA
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
