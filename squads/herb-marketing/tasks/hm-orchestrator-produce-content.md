---
id: hm-orchestrator-produce-content
name: "Produzir Conteúdo Completo"
agent: hm-orchestrator
squad: herb-marketing
version: "1.0.0"
trigger: "*produce {tipo}"

inputs:
  - tipo_conteudo: "Formato desejado (opcional — orquestrador decide se não fornecido)"
  - dor_foco: "Dor específica a abordar (opcional)"
  - plataforma: "Instagram / TikTok (padrão: Instagram)"

outputs:
  - roteiro_completo: "Roteiro com hook, desenvolvimento, prova, CTA"
  - notas_visuais: "Direção de câmera, luz, ambiente, produto"
  - copy_completa: "Legenda + CTA + hashtags"
  - qa_report: "Relatório de organic feel score"
  - pacote_publicacao: "Output consolidado pronto para uso"

pre_conditions:
  - "data/claudinha-persona.yaml está preenchido"
  - "data/herbcitrum-product.yaml tem campos obrigatórios preenchidos"

post_conditions:
  - "QA score >= 75 (APROVADO)"
  - "Output consolidado no formato padrão do orquestrador"

execution_mode: sequential
max_iterations: 2  # máximo de revisões por peça
---

# Task: Produzir Conteúdo Completo

## Descrição

Orquestra a produção end-to-end de um vídeo orgânico para HerbCitrum. Do brief ao pacote final pronto para publicação.

## Fluxo de Execução

### Passo 1 — Validação de Persona (hm-persona)
```
@hm-persona *validate {tipo_conteudo + dor_foco}
→ Confirma alinhamento com Claudinha
→ Sinaliza objeções que o roteiro deve antecipar
```

### Passo 2 — Brief Estratégico (hm-strategist)
```
@hm-strategist *select-angle {insights da persona}
→ Define: formato, estágio da jornada, dor foco, ângulo narrativo
→ Output: BRIEF ESTRATÉGICO completo
```

### Passo 3 — Roteiro (hm-scriptwriter)
```
@hm-scriptwriter *write-script {brief estratégico}
→ Escreve hook + desenvolvimento + prova + CTA
→ Output: ROTEIRO COMPLETO
```

### Passo 4 — Direção Visual (hm-director)
```
@hm-director *direct {roteiro}
→ Adiciona notas de câmera, luz, ambiente, produto
→ Output: NOTAS DE DIREÇÃO
```

### Passo 5 — Copy (hm-copywriter)
```
@hm-copywriter *write-caption {roteiro + notas visuais}
→ Escreve legenda + CTA + hashtags
→ Output: COPY COMPLETA
```

### Passo 6 — QA (hm-qa)
```
@hm-qa *validate {pacote completo}
→ Avalia 10 dimensões de organic feel
→ Output: QA REPORT com score e veredicto
```

### Passo 7 — Consolidação (hm-orchestrator)
```
SE QA APROVADO (≥75):
  → Consolida pacote final
  → Entrega ao operador

SE QA REVISAR (50–74):
  → Retorna ao agente com feedback específico
  → Máx. 2 iterações

SE QA REPROVAR (<50):
  → Recomeça do Passo 2
  → Diagnóstico ao operador
```

## Output Final Consolidado

```
╔══════════════════════════════════════════════════════╗
║        CONTEÚDO HERBCITRUM — PRONTO PARA PUBLICAR   ║
╠══════════════════════════════════════════════════════╣
║ Tipo: [formato]    Plataforma: [plataforma]          ║
║ QA Score: [XX/100] Dor: [dor_foco]                  ║
╠══════════════════════════════════════════════════════╣
║ 🎣 HOOK (0:00–0:03)                                  ║
║ [texto exato do hook]                                ║
╠══════════════════════════════════════════════════════╣
║ 📹 ROTEIRO COMPLETO                                  ║
║ [roteiro com timecodes]                              ║
╠══════════════════════════════════════════════════════╣
║ 🎬 DIREÇÃO VISUAL                                    ║
║ [notas de câmera, luz, ambiente]                     ║
╠══════════════════════════════════════════════════════╣
║ 📝 LEGENDA                                           ║
║ [legenda completa]                                   ║
╠══════════════════════════════════════════════════════╣
║ 🔗 CTA                                               ║
║ [call to action]                                     ║
╠══════════════════════════════════════════════════════╣
║ # HASHTAGS                                           ║
║ [hashtags]                                           ║
╚══════════════════════════════════════════════════════╝
```
