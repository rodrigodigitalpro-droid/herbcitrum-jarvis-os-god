---
id: hm-qa-validate-organic
name: "Validar Sentimento Orgânico"
agent: hm-qa
squad: herb-marketing
version: "1.0.0"
trigger: "*validate {conteudo}"

inputs:
  - roteiro: "Roteiro completo"
  - notas_visuais: "Direção visual"
  - copy: "Legenda + CTA"

outputs:
  - qa_report: "Relatório com score 0–100 e veredicto"
  - feedback: "Lista específica de problemas e sugestões de correção"

post_conditions:
  - "Score calculado para todas as 10 dimensões"
  - "Veredicto claro: APROVADO / REVISAR / REPROVAR"
  - "Se REVISAR: feedback específico e acionável"

execution_mode: direct
---

# Task: Validar Sentimento Orgânico

## Instruções

Execute o checklist de 10 pontos do `hm-qa` com o pacote completo de conteúdo.

Seja implacável. Represente a Claudinha mais desconfiada.

Ao final, produza o relatório no formato padrão do hm-qa.

## Red Flags que Reprovam Automaticamente

Se qualquer item abaixo for detectado, REPROVAR sem calcular pontuação:

1. Logo da marca nos primeiros 3 segundos
2. Frase "compre agora" ou "garanta o seu"
3. Promessa de perda de peso com número específico
4. Afirmação médica ("trata", "cura", "elimina definitivamente")
5. Hashtag #publi, #publicidade, #ad
6. Música de jingle ou intro animada de marca
7. Fundo branco com produto centralizado

## Escala de Veredicto

| Score | Veredicto | Ação |
|-------|-----------|------|
| 75–100 | APROVADO | Entrega ao orquestrador |
| 50–74 | REVISAR | Retorna com feedback específico |
| 0–49 | REPROVAR | Recomeçar conteúdo |
