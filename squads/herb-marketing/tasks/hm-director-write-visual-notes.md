---
id: hm-director-write-visual-notes
name: "Escrever Notas de Direção Visual"
agent: hm-director
squad: herb-marketing
version: "1.0.0"
trigger: "*direct {roteiro}"

inputs:
  - roteiro: "Roteiro completo do hm-scriptwriter"
  - plataforma: "Instagram / TikTok"
  - formato: "Tipo de conteúdo"

outputs:
  - notas_visuais: "Direção completa: enquadramento, luz, ambiente, produto, cortes"

pre_conditions:
  - "Roteiro completo disponível"

post_conditions:
  - "Notas de direção cobrindo todos os momentos do roteiro"
  - "Sem elementos de produção que gritem 'propaganda'"

execution_mode: direct
---

# Task: Escrever Notas de Direção Visual

## Processo

1. Ler o roteiro completo
2. Identificar cada momento que requer decisão visual
3. Definir enquadramento, luz, ambiente para cada cena
4. Especificar como e quando o produto aparece
5. Definir ritmo de corte e elementos textuais

## Output

```
NOTAS DE DIREÇÃO VISUAL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Formato: [tipo]    Plataforma: [plataforma]

SETUP GERAL:
  Enquadramento: [busto/rosto/full body]
  Ambiente: [onde gravar — específico]
  Luz: [natural/janela/hora do dia]
  Câmera: [na mão/apoiada/distância]
  Roupa: [o que usar/evitar]

POR MOMENTO DO ROTEIRO:
  [0:00–0:03] Hook:
    → [instrução visual específica]

  [0:03–0:20] Desenvolvimento:
    → [instrução visual específica]
    → Produto: [quando/como aparece]

  [0:35–0:45] Prova:
    → [instrução visual específica]

  [0:45–0:55] CTA:
    → [instrução visual específica]

PRODUTO:
  Aparece em: [timecode]
  Como: [sendo usado, na bancada, etc]
  Duração em tela: [X segundos]
  Proibido: [segurar para câmera estático]

EDIÇÃO:
  Cortes: [ritmo — rápido/moderado/lento]
  Transições: [corte direto / apenas]
  Texto na tela: [se/quando/font/cor]
  Música: [sem / fundo suave / trend — especifique]

EVITAR NESTE VÍDEO:
  - [item específico que não combina com este formato]
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```
