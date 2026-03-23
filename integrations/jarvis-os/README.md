# Integração: herb-marketing → Jarvis OS

Esta pasta é o **ponto de handoff** entre o squad `herb-marketing` (jarvis-os-god)
e o pipeline de produção de vídeo `jarvis-os`.

## Como funciona

```
jarvis-os-god/                         jarvis-os/
squad herb-marketing                   squads/squad1_content/
       │                                      │
       │  @hm-orchestrator *handoff-video     │
       │  ─────────────────────────────>      │
       │                                      │
       ▼                                      ▼
integrations/jarvis-os/inputs/         data/briefing.txt
  {content_id}/                        (copiado manualmente ou por script)
  ├── briefing.txt   ──────────────>   cmo_briefing.py (Sofia valida)
  ├── notas_visuais.txt               diretor_cenas.py (usa como referência)
  ├── legenda_cta.txt                 publicador.py (usa na legenda)
  └── pacote.json                     (backup completo para automação)
```

## Estrutura de pastas

```
integrations/
└── jarvis-os/
    ├── README.md         ← este arquivo
    ├── inputs/           ← briefings gerados pelo herb-marketing
    │   └── {content_id}/
    │       ├── briefing.txt
    │       ├── notas_visuais.txt
    │       ├── legenda_cta.txt
    │       └── pacote.json
    └── errors.log        ← erros de escrita (se houver)
```

## Formato do content_id

```
hm-{YYYYMMDD}-{dor-slug}-{seq}
Exemplos:
  hm-20260320-inchaco-001
  hm-20260320-cansaco-002
  hm-20260321-digestao-001
```

## Passo a passo para gerar um vídeo (Rodrigo)

### Passo 1 — Produzir conteúdo com herb-marketing

No Claude Code (jarvis-os-god):
```
@hm-orchestrator *handoff-video inchaço
```
Aguarde o pipeline concluir. O briefing será salvo em:
```
integrations/jarvis-os/inputs/hm-{data}-inchaco-{seq}/briefing.txt
```

### Passo 2 — Copiar briefing para o Jarvis OS

No terminal (Windows):
```cmd
copy "integrations\jarvis-os\inputs\hm-20260320-inchaco-001\briefing.txt" ^
     "..\jarvis-os\squads\squad1_content\data\briefing.txt"
```

No terminal (bash/WSL):
```bash
cp integrations/jarvis-os/inputs/hm-20260320-inchaco-001/briefing.txt \
   ../jarvis-os/squads/squad1_content/data/briefing.txt
```

### Passo 3 — Rodar o Jarvis OS

```bash
cd ../jarvis-os/squads/squad1_content
python coo_jarvis.py
```

O Jarvis vai:
1. Sofia (cmo_briefing.py) validar o briefing
2. Marcus (roteirista.py) escrever o roteiro final
3. Diretor (diretor_cenas.py) definir as cenas
4. QA aprovar
5. Editor (Submagic) montar o vídeo
6. CMO Video validar o resultado final

### Passo 4 — Vídeo pronto em:

```
jarvis-os/squads/squad1_content/output/publicar_hoje/
```

## Automação futura (próximo passo)

Criar um script `scripts/sync-to-jarvis.sh` que:
1. Observa a pasta `integrations/jarvis-os/inputs/` por novos arquivos
2. Copia automaticamente o `briefing.txt` mais recente para o jarvis-os
3. Dispara `python coo_jarvis.py` automaticamente
4. Atualiza `dashboard/state.json` com status "video_gerado"

## Proposta de ajuste mínimo no jarvis-os (AGUARDANDO CONFIRMAÇÃO)

> ⚠️ Não aplicar sem aprovação do Rodrigo.

**Proposta:** Adicionar suporte a leitura de `notas_visuais.txt` no `diretor_cenas.py`.

Atualmente o `diretor_cenas.py` gera as notas visuais via AI a partir do briefing.
Com o handoff, as notas visuais já vêm prontas do herb-marketing (Nico, o diretor visual).

**Mudança proposta** (1 linha em diretor_cenas.py):
```python
# Adicionar ANTES da chamada ao Gemini:
ARQUIVO_NOTAS_EXTERNAS = "data/notas_visuais_externas.txt"
if os.path.exists(ARQUIVO_NOTAS_EXTERNAS):
    with open(ARQUIVO_NOTAS_EXTERNAS, "r", encoding="utf-8") as f:
        notas_externas = f.read().strip()
    # Injetar notas_externas no prompt do Gemini como contexto adicional
```

**Impacto:** Zero quebra no fluxo atual. Se o arquivo não existir, comportamento idêntico.

**Status:** ✅ Aplicado em `diretor_cenas.py`

**Passo adicional no handoff:** copiar também as notas visuais:
```bash
cp integrations/jarvis-os/inputs/{content_id}/notas_visuais.txt \
   ../jarvis-os/squads/squad1_content/data/notas_visuais_externas.txt
```
Se o arquivo não estiver presente no `data/`, o `diretor_cenas.py` gera as notas normalmente.
