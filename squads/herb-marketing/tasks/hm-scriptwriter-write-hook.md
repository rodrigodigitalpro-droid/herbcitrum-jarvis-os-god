---
id: hm-scriptwriter-write-hook
name: "Escrever Hook de Vídeo"
agent: hm-scriptwriter
squad: herb-marketing
version: "1.0.0"
trigger: "*write-hook {dor|ângulo}"

inputs:
  - dor_foco: "Dor principal a endereçar (inchaço, cansaço, digestão, imunidade)"
  - angulo: "Ângulo narrativo definido pelo hm-strategist"
  - formato: "Tipo de conteúdo (descoberta, rotina, pov, etc)"

outputs:
  - hooks: "5 opções de hook rankeadas por potencial"
  - hook_recomendado: "O hook escolhido com justificativa"

pre_conditions:
  - "Brief estratégico do hm-strategist disponível"
  - "Dor foco definida"

post_conditions:
  - "5 hooks gerados"
  - "Hook recomendado indicado com justificativa"

execution_mode: direct
---

# Task: Escrever Hook de Vídeo

## O que é um Hook de Alto Impacto

Um hook é a primeira frase falada nos primeiros 3 segundos. Ela determina se a Claudinha continua assistindo ou faz scroll.

## Critérios de um Hook Forte

| Critério | Peso |
|----------|------|
| Endereça a dor diretamente | Alto |
| Cria curiosidade irresistível | Alto |
| Usa linguagem da Claudinha | Alto |
| Não menciona o produto | Obrigatório |
| Cabe em 1 frase (máx. 12 palavras) | Recomendado |

## Tipos de Hook por Mecanismo

### Identificação Direta
"Você também sente [dor específica] toda manhã?"
"Se você [situação problemática], esse vídeo é pra você"

### Ruptura de Crença
"Eu achei por anos que [problema] era normal. Não era."
"Ninguém me disse que [solução simples] existia"

### Curiosidade Urgente
"Eu não sabia que [problema] tinha uma causa tão simples"
"Descobri algo que mudou como eu me sinto por dentro"

### Resultado Específico
"Em [X dias] minha [problema] sumiu. Vou te contar como"
"Algo que uso toda manhã mudou meu [resultado] completamente"

## Output Esperado

```
HOOKS — [DOR] — [FORMATO]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. [hook] — Mecanismo: [tipo] — Força: [8/10]
2. [hook] — Mecanismo: [tipo] — Força: [7/10]
3. [hook] — Mecanismo: [tipo] — Força: [7/10]
4. [hook] — Mecanismo: [tipo] — Força: [6/10]
5. [hook] — Mecanismo: [tipo] — Força: [6/10]

✅ RECOMENDADO: Hook #[N]
Justificativa: [por que este hook é o mais forte para Claudinha + formato]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
