---
id: hm-copywriter-write-caption
name: "Escrever Legenda e CTA"
agent: hm-copywriter
squad: herb-marketing
version: "1.0.0"
trigger: "*write-caption {roteiro}"

inputs:
  - roteiro: "Roteiro completo"
  - notas_visuais: "Notas de direção"
  - plataforma: "Instagram / TikTok"

outputs:
  - legenda_completa: "Legenda pronta para publicar"
  - cta_principal: "CTA principal"
  - cta_alternativo: "Variação para teste"
  - hashtags: "Lista de 5–8 hashtags"

post_conditions:
  - "Legenda sem palavras de pressão de venda"
  - "CTA suave de amiga, não de vendedor"
  - "Sem hashtags de publicidade"

execution_mode: direct
---

# Task: Escrever Legenda e CTA

## Output

```
COPY COMPLETA — [TIPO] — [PLATAFORMA]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LEGENDA:
[Linha 1 — gancho]

[Corpo da legenda — 2–4 linhas que complementam o vídeo]

[CTA suave — 1 linha]

[Hashtags]

──────────────────────────────────────
CTA ALTERNATIVO: [variação]

TEXTO NA TELA (se no vídeo):
  [texto exato + timecode + posição]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
