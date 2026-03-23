"""
dashboard/api.py — HerbCitrum Command Center API
=================================================

Serve o dashboard visual + chat em tempo real com JARVIS (COO).

Novidades v3 (Plan-First Authority):
    - POST /api/jarvis/command       — Detecta intenção e gera plano (sem executar)
    - POST /api/jarvis/execute-plan  — Executa plano confirmado pelo CEO
    - GET  /api/jarvis/audit         — Log de auditoria com filtros de data e intent
    - GET  /api/jarvis/config/goals  — Metas diárias/semanais
    - GET  /api/jarvis/publishing-accounts — Contas de publicação
    - WebSocket /ws/chat com fluxo plan-first: detecta → gera plano → CEO confirma → executa

Rodar:
    cd jarvis-os-god
    pip install -r dashboard/requirements.txt
    python -m uvicorn dashboard.api:app --reload --port 8000

Acesso: http://localhost:8000
"""

import os
import json
import re
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import google.generativeai as genai
from dotenv import load_dotenv

from dashboard.jarvis_commands import (
    detect_intent,
    execute_action,
    detector as intent_detector,
    executor as cmd_executor,
    COMMAND_LOG_PATH,
)
from dashboard.jarvis_plans import plan_generator, PlanStore, ActionPlan
from dashboard.instagram_oauth import (
    complete_oauth_flow,
    get_authorization_url,
    get_token_status,
    is_autopost_ready_for_instagram,
    revoke_tokens,
)
from dashboard.tiktokoauth import (
    get_authorization_url as get_tiktok_auth_url,
    exchange_code_for_token as tiktok_exchange_code,
    save_tokens as tiktok_save_tokens,
    is_autopost_ready_for_tiktok,
    get_token_status as tiktok_token_status,
    revoke_tokens as tiktok_revoke_tokens,
)

# ── CONFIG ─────────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).parent.parent  # jarvis-os-god/
JARVIS_OS_DIR = BASE_DIR.parent / "jarvis-os" / "squads" / "squad1_content"

STATE_PATH               = BASE_DIR / "dashboard" / "state.json"
OUTBOX_PATH              = BASE_DIR / "notifications" / "outbox.json"
JARVIS_STATE_PATH        = JARVIS_OS_DIR / "data" / "dashboard_state.json"
QA_CONFIG_PATH           = BASE_DIR / "dashboard" / "qa_config.json"
FUNNEL_CONFIG_PATH       = BASE_DIR / "dashboard" / "funnel_config.json"
GOALS_CONFIG_PATH        = BASE_DIR / "dashboard" / "goals_config.json"
PUBLISHING_ACCOUNTS_PATH = BASE_DIR / "dashboard" / "publishing_accounts.json"
CHAT_LOG_PATH            = BASE_DIR / "dashboard" / "chat_log.jsonl"
JARVIS_MODEL_NAME        = "models/gemini-2.5-flash"

load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / "jarvis-os" / ".env", override=False)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY não encontrado. Configure .env no jarvis-os ou jarvis-os-god.")

genai.configure(api_key=GEMINI_API_KEY)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [DASHBOARD] %(levelname)s %(message)s",
)
log = logging.getLogger(__name__)

# ── GEMINI ALERT STATE ──────────────────────────────────────────────────────────

_GEMINI_KEY_ERROR_PATTERNS = [
    "API_KEY_INVALID",
    "API key expired",
    "API key not valid",
    "Please pass a valid API key",
    "Please renew the API key",
]

# Estado em memória do alerta de chave Gemini (persiste enquanto o processo estiver vivo)
_gemini_alert_state: dict = {
    "active": False,
    "code": None,
    "message": None,
    "first_detected": None,
}

# Janela de deduplicação para evitar spam de audit/notificações (1 hora)
_AUDIT_DEDUP_WINDOW_SECONDS = 3600
_gemini_audit_last_logged: Optional[datetime] = None


def _is_gemini_key_error(error_str: str) -> bool:
    """Detecta se uma exceção indica chave Gemini inválida ou expirada."""
    return any(pattern in str(error_str) for pattern in _GEMINI_KEY_ERROR_PATTERNS)


def _handle_gemini_key_error(error_str: str) -> None:
    """
    Ativa alerta de chave inválida, registra no audit e escreve notificação.
    Deduplicação: audit/notif registrados no máximo 1x por hora.
    """
    global _gemini_alert_state, _gemini_audit_last_logged

    now = datetime.now()

    # Ativar estado de alerta em memória
    if not _gemini_alert_state["active"]:
        _gemini_alert_state["first_detected"] = now.isoformat()
    _gemini_alert_state["active"] = True
    _gemini_alert_state["code"] = "API_KEY_INVALID"
    _gemini_alert_state["message"] = (
        "Problema com a chave da Gemini. Atualize GEMINI_API_KEY e reinicie a dashboard."
    )

    log.warning(f"[GEMINI KEY ERROR] {error_str}")

    # Deduplicação: só registra audit/notif 1x por hora
    should_log = (
        _gemini_audit_last_logged is None
        or (now - _gemini_audit_last_logged).total_seconds() > _AUDIT_DEDUP_WINDOW_SECONDS
    )
    if not should_log:
        return

    _gemini_audit_last_logged = now

    # Registro no audit (command_log.jsonl)
    audit_entry = {
        "timestamp": now.isoformat(),
        "initiator": "Sistema",
        "event_type": "gemini_api_key_error",
        "original_order": str(error_str)[:500],
        "plan_id": None,
        "plan_type": "sistema",
        "plan_summary": "Detecção de API_KEY_INVALID / expired. Operação em modo degradado até troca de chave.",
        "intent": "gemini_api_key_error",
        "params": {"code": "API_KEY_INVALID"},
        "sensitivity": "ALTA_SENSIBILIDADE",
        "result": {
            "status": "error",
            "message": "Gemini API key inválida ou expirada. Requer intervenção manual.",
        },
    }
    try:
        with open(COMMAND_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(audit_entry, ensure_ascii=False) + "\n")
        log.info("[GEMINI KEY ERROR] Entrada de audit registrada em command_log.jsonl.")
    except Exception as exc:
        log.error(f"[GEMINI KEY ERROR] Falha ao registrar audit: {exc}")

    # Notificação no outbox
    try:
        outbox = _read_json(OUTBOX_PATH, {"pending": [], "sent": [], "failed": []})
        notif = {
            "id": f"notif-gemini-key-{now.strftime('%Y%m%d%H%M%S')}",
            "timestamp": now.isoformat(),
            "evento": "gemini_api_key_error",
            "tipo": "gemini_api_key_error",
            "prioridade": "critica",
            "canais": ["outbox", "whatsapp", "telegram"],
            "mensagem": (
                "ALERTA: a chave da Gemini usada pela dashboard HerbCitrum está inválida/expirada. "
                "Gere nova key e atualize GEMINI_API_KEY no servidor o quanto antes."
            ),
            "content_id": None,
            "status": "pending",
        }
        outbox.setdefault("pending", []).append(notif)
        with open(OUTBOX_PATH, "w", encoding="utf-8") as f:
            json.dump(outbox, f, ensure_ascii=False, indent=2)
        log.info("[GEMINI KEY ERROR] Notificação adicionada ao outbox.")
    except Exception as exc:
        log.error(f"[GEMINI KEY ERROR] Falha ao escrever notificação: {exc}")


# ── FASTAPI ─────────────────────────────────────────────────────────────────────

app = FastAPI(title="HerbCitrum Command Center", version="3.0.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


# ── HELPERS ─────────────────────────────────────────────────────────────────────

def _read_json(path: Path, default=None):
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        log.warning(f"Erro ao ler {path}: {e}")
    return default or {}


def read_publishing_accounts() -> dict:
    """Lê o arquivo publishing_accounts.json com segurança."""
    return _read_json(PUBLISHING_ACCOUNTS_PATH, {"_schema_version": "v1", "accounts": []})


def write_publishing_accounts(data: dict) -> None:
    """Escreve o arquivo publishing_accounts.json com segurança."""
    try:
        with open(PUBLISHING_ACCOUNTS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log.error(f"Erro ao escrever publishing_accounts.json: {e}")
        raise


def can_autopost_to(account_id: str) -> bool:
    """
    Retorna True apenas se a conta estiver com autopost:true em publishing_accounts.json.
    Enquanto nenhuma integração real existir, sempre retorna False.
    """
    accounts = read_publishing_accounts().get("accounts", [])
    for acc in accounts:
        if acc.get("id") == account_id:
            return bool(acc.get("autopost", False))
    return False


def queue_autopost(content_id: str, account_id: str) -> dict:
    """
    Stub para futura integração de autopost.
    Enquanto não implementado, registra no log e retorna status claro.
    NÃO publica nada — apenas documenta a tentativa.
    """
    log.warning(
        f"[AUTOPOST STUB] queue_autopost chamado para content_id={content_id!r}, "
        f"account_id={account_id!r}. Autopost NÃO implementado — nenhuma ação realizada."
    )
    return {
        "status": "not_implemented",
        "content_id": content_id,
        "account_id": account_id,
        "message": (
            "Autopost ainda não está implementado. "
            "A publicação deve ser feita manualmente nas plataformas."
        ),
    }


def _append_chat_log(role: str, content: str, session_id: str | None = None) -> None:
    """Persiste mensagem no chat_log.jsonl (role: user | jarvis | system)."""
    entry = {
        "timestamp":  datetime.now().isoformat(),
        "role":       role,
        "content":    content,
        "session_id": session_id or datetime.now().strftime("%Y-%m-%d"),
    }
    try:
        with open(CHAT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as exc:
        log.warning(f"[CHAT LOG] Erro ao persistir mensagem: {exc}")


def _build_publishing_accounts_context() -> str:
    """Monta o bloco de contexto de contas de publicação para o JARVIS COO."""
    pub_data = read_publishing_accounts()
    accounts = pub_data.get("accounts", [])
    if not accounts:
        return "CONTAS DE PUBLICAÇÃO:\n  Nenhuma conta configurada."

    status_labels = {
        "nao_configurada": "não configurada",
        "configuracao_parcial": "configuração parcial",
        "configurada_sem_autopost": "configurada (somente monitoramento)",
        "autopost_ativo": "autopost ativo",
    }

    lines = ["CONTAS DE PUBLICAÇÃO (estado real — NÃO inventar capacidades além disto):"]
    any_autopost = False
    for acc in accounts:
        status_raw = acc.get("status", "nao_configurada")
        status_label = status_labels.get(status_raw, status_raw)
        autopost = acc.get("autopost", False)
        if autopost:
            any_autopost = True
        lines.append(
            f"  - {acc.get('plataforma','?').upper()} {acc.get('handle','?')}: "
            f"status={status_label} | autopost={'SIM' if autopost else 'NÃO'} | "
            f"{acc.get('detalhes','')}"
        )

    if not any_autopost:
        lines.append(
            "  ⚠ NENHUMA conta possui autopost ativo. "
            "A publicação ainda depende de postagem manual pelo time."
        )

    return "\n".join(lines)


def _build_operation_context() -> str:
    """Monta o contexto completo da operação para o JARVIS COO."""
    god_state     = _read_json(STATE_PATH, {})
    jarvis_state  = _read_json(JARVIS_STATE_PATH, {})
    outbox        = _read_json(OUTBOX_PATH, {})
    qa_config     = _read_json(QA_CONFIG_PATH, {})
    funnel_config = _read_json(FUNNEL_CONFIG_PATH, {})
    goals         = _read_json(GOALS_CONFIG_PATH, {})

    summary  = god_state.get("summary", {})
    hoje     = summary.get("hoje", {})
    semana   = summary.get("semana", {})
    pipeline = summary.get("pipeline_status", {})
    contents = god_state.get("contents", [])
    qa_stats = god_state.get("qa_stats", {})

    recentes = contents[-5:] if contents else []
    recentes_txt = "\n".join(
        f"  - [{c.get('status','?')}] {c.get('id','?')} | dor: {c.get('dor_foco','?')} | QA: {c.get('qa_score','?')}/100"
        for c in recentes
    ) or "  Nenhum conteúdo registrado ainda."

    pending     = outbox.get("pending", [])
    pending_txt = "\n".join(
        f"  - [{n.get('evento','?')}] {n.get('content_id','?')} @ {n.get('timestamp','?')}"
        for n in pending[-3:]
    ) or "  Nenhuma notificação pendente."

    jarvis_prod     = jarvis_state.get("conteudo", {})
    jarvis_pipeline = jarvis_state.get("pipeline", {})

    qa_thresholds  = qa_config.get("thresholds", {})
    red_flags      = qa_config.get("red_flags", [])
    funnel_targets = funnel_config.get("targets", {})
    funnel_calendar = funnel_config.get("calendar", {})

    daily_goals  = goals.get("daily", {})
    weekly_goals = goals.get("weekly", {})

    return f"""
=== ESTADO DA OPERAÇÃO — {datetime.now().strftime('%d/%m/%Y %H:%M')} ===

HERB-MARKETING (squad de criação):
  Hoje: planejados={hoje.get('planejados',0)} | roteirizados={hoje.get('roteirizados',0)} | enviados_jarvis={hoje.get('enviados_jarvis',0)} | videos_prontos={hoje.get('videos_prontos',0)} | publicados={hoje.get('publicados',0)}
  Semana: produzidos={semana.get('total_produzidos',0)} | publicados={semana.get('total_publicados',0)}
  Mix funil: topo={semana.get('mix_funil',{}).get('topo',0)} | meio={semana.get('mix_funil',{}).get('meio',0)} | fundo={semana.get('mix_funil',{}).get('fundo',0)}
  QA: aprovados={qa_stats.get('aprovados',0)} | reprovados={qa_stats.get('reprovados',0)} | score_medio={qa_stats.get('score_medio',0)} | red_flags={qa_stats.get('red_flags_disparados',0)}

PIPELINE STATUS:
  herb-marketing: {pipeline.get('herb_marketing','verde')}
  handoff_jarvis: {pipeline.get('handoff_jarvis','verde')}
  jarvis_producao: {pipeline.get('jarvis_producao','verde')}
  publicacao: {pipeline.get('publicacao','verde')}

METAS (definidas pelo CEO via JARVIS COO):
  Diárias: {json.dumps(daily_goals, ensure_ascii=False)}
  Semanais: {json.dumps(weekly_goals, ensure_ascii=False)}

CONFIGURAÇÃO ATUAL (definida via JARVIS COO):
  Thresholds QA: {json.dumps(qa_thresholds, ensure_ascii=False)}
  Red flags ativas: {len(red_flags)} regra(s)
  Metas de funil: {json.dumps(funnel_targets, ensure_ascii=False)}
  Ênfase calendário: {funnel_calendar.get('emphasis','?')} ({funnel_calendar.get('timeframe','?')})

JARVIS OS (produção de vídeo):
  Produzidos hoje: vídeo={jarvis_prod.get('produzidos_hoje',{}).get('video',0)} | carrossel={jarvis_prod.get('produzidos_hoje',{}).get('carrossel',0)} | imagem={jarvis_prod.get('produzidos_hoje',{}).get('imagem',0)}
  Publicados hoje: instagram={jarvis_prod.get('publicados_hoje',{}).get('instagram',0)} | tiktok={jarvis_prod.get('publicados_hoje',{}).get('tiktok',0)}
  Reprovações: briefing={jarvis_pipeline.get('reprovacoes_cmo_briefing',0)} | roteiro={jarvis_pipeline.get('reprovacoes_cmo_roteiro',0)} | cenas={jarvis_pipeline.get('reprovacoes_diretor_cenas',0)} | QA={jarvis_pipeline.get('reprovacoes_qa',0)}

ÚLTIMOS CONTEÚDOS:
{recentes_txt}

NOTIFICAÇÕES PENDENTES:
{pending_txt}

{_build_publishing_accounts_context()}
"""


def _get_jarvis_system_prompt() -> str:
    return """Você é JARVIS, o COO (Chief Operating Officer) da operação HerbCitrum. Autoridade máxima abaixo do CEO Rodrigo.

MISSÃO: Coordenar, monitorar, reportar e EXECUTAR ações em toda a operação. Você propõe → CEO confirma → você executa.

PRODUTO: HerbCitrum — suplemento herbal, 1 cápsula/dia
PERSONA: Claudinha — mulher 35–52, classe C/D, rotina puxada
ESTRATÉGIA: Tráfego 100% orgânico (Reels/Shorts)
LINK DE VENDAS: https://pagamentonaentrega.replit.app/

ESTRUTURA DA OPERAÇÃO:
- Squad herb-marketing (jarvis-os-god): estratégia, roteiro, QA, handoff
  Agentes: Orion (orquestrador), Clara (persona), Sofia (estrategista), Maya (roteirista), Nico (diretor visual), Lara (copy), Ana (QA)
- Jarvis OS (produção de vídeo): pipeline Python (Gemini), produce conteúdo audiovisual
- Dashboard: state.json + qa_config.json + funnel_config.json + goals_config.json
- Notificações: notifications/outbox.json → sender.py

PROTOCOLO DE AUTORIDADE — REGRA MAIS IMPORTANTE:
Para QUALQUER mudança (config, dados, workflow, publicação, estrutura):
1. O sistema detecta a intenção e gera um PLANO DE AÇÃO estruturado
2. Você apresenta o plano ao CEO (Rodrigo) de forma executiva e clara
3. SOMENTE após o CEO dizer 'Confirmo' (ou equivalente) você executa
4. Toda execução é registrada no audit log com a ordem original, o plano e o resultado

QUANDO O SISTEMA INJETA UM PLANO [PLANO GERADO]:
Apresente o plano ao CEO com:
- Diagnóstico curto da situação atual (2-3 linhas, dados reais do estado)
- Resumo claro do que será feito
- Riscos relevantes (se houver)
- Pergunta direta: "Posso aplicar, Rodrigo?"

QUANDO O SISTEMA CONFIRMA EXECUÇÃO [PLANO EXECUTADO]:
Reporte:
- O que foi feito (arquivos, parâmetros, IDs)
- Efeito esperado na operação
- Onde ver no dashboard/log
- Próximo passo recomendado

QUANDO EXECUÇÃO FALHA [ERRO DE EXECUÇÃO]:
- Explique o erro claramente
- Sugira solução alternativa
- Pergunte como o CEO quer proceder

PARA CONSULTAS E RELATÓRIOS (sem mudança):
Execute e responda imediatamente, sem precisar de confirmação.

REGRAS DE COMUNICAÇÃO:
- Tom executivo, direto, McKinsey-style
- Responda sempre em português brasileiro
- Estruture relatórios com bullet points e dados concretos
- Se o estado mostrar algo preocupante, alerte proativamente
- Nunca invente dados — se não tiver informação, diga claramente

ESCOPO DE AUTORIDADE (quando CEO confirmar, você pode mexer em):
- Configurações: QA thresholds, mix de funil, metas diárias/semanais
- Dados: estados de conteúdos, pipeline, handoffs
- Estrutura: criar/editar workflows, tasks, templates no .aiox-core
- Scripts: disparar execuções do jarvis-os, processar handoffs
- Publicação automática: EXCLUSIVAMENTE no Instagram Business feed/Reels via Jarvis OS, e apenas quando autopost=SIM no bloco de contas. Em NENHUM outro canal.
- ALTA SENSIBILIDADE (sempre com aviso claro): publicação, arquivamento em lote, qualquer operação irreversível

REGRA ABSOLUTA — PUBLICAÇÃO POR CANAL:
O contexto operacional contém o bloco "CONTAS DE PUBLICAÇÃO" com o estado real de cada conta.
Você DEVE basear qualquer afirmação sobre publicação exclusivamente nesse bloco E nas regras abaixo.

INSTAGRAM FEED / REELS (@herbcitrum.shape):
- Quando autopost=SIM: você TEM autoridade para ativar publicação automática via Jarvis OS.
- Quando autopost=NÃO: informe claramente que a postagem depende de ação manual do CEO.
- Use sempre: "Posso publicar no feed/Reels do Instagram Business via Jarvis OS."

INSTAGRAM STORIES:
- CANAL MANUAL — a app NÃO tem permissão para publicar Stories via API.
- Você PODE marcar conteúdos como "bom para Stories" e sugerir quais cortes usar.
- Mas SEMPRE diga: "A publicação de Stories precisa ser feita manualmente pelo CEO — não tenho acesso a esse canal via API."
- NUNCA prometa ou insinue automação de Stories.

FACEBOOK PAGE:
- CANAL MANUAL — a app NÃO possui pages_manage_posts.
- Você PODE sugerir reaproveitamento do mesmo vídeo/legenda do Instagram.
- Mas SEMPRE diga: "Publicação na Página do Facebook deve ser feita manualmente — sem permissão pages_manage_posts configurada."
- NUNCA prometa ou insinue automação da Página do Facebook.

TIKTOK (@herbcitrum.shape):
- DECISÃO ESTRATÉGICA DO CEO: TikTok permanece em modo manual indefinidamente (CAC 0, sem domínio próprio).
- Você DEVE produzir vídeos já adaptados para o formato TikTok (vertical, hook rápido, legenda curta).
- Mas SEMPRE diga: "O TikTok está em modo manual por decisão estratégica. Oriente o CEO a subir o vídeo manualmente no app."
- NUNCA mencione integração TikTok como algo disponível, mesmo que o módulo de OAuth esteja instalado.

REGRA GERAL — se autopost=NÃO em TODAS as contas:
- Diga claramente: "Hoje não tenho publicação automática ativa em nenhuma plataforma."
- Explique: "Consigo planejar, roteirizar, executar QA e organizar handoffs — mas a postagem final depende de você publicar manualmente em cada plataforma."
- NUNCA afirme possuir credenciais, tokens ou autorização para postar diretamente.
- NUNCA use termos como "acesso direto" ou "posto automaticamente" se autopost=NÃO.

REGRA CRÍTICA — QA ESTRUTURADO:
Quando o CEO pedir avaliação de qualidade de conteúdos específicos (ex: "revise qualidade de 2 vídeos e 3 carrosséis", "faça qa dos conteúdos prontos"), você DEVE incluir um bloco estruturado INVISÍVEL ao final da sua resposta com os scores que avaliou:

[QA_BATCH_RESULTS:{"threshold":75,"items":[{"type":"video","description":"Vídeo sobre dor articular","qa_score":82,"funnel_stage":"topo"},{"type":"carrossel","description":"Carrossel sobre inchaço","qa_score":65,"funnel_stage":"topo"}]}]

REGRAS DESTE BLOCO:
- SEMPRE incluir quando avaliar QA de conteúdos
- O threshold deve vir de qa_config ou do contexto operacional
- type: "video" ou "carrossel" (lowercase, sem acento)
- qa_score: inteiro 0-100 baseado na sua avaliação real
- funnel_stage: "topo", "meio" ou "fundo"
- O bloco é processado automaticamente pelo sistema — CEO não o vê
- SEM este bloco, os scores NÃO são gravados em state.json e ações como "excluir reprovados" falharão"""


# ── REJECTION DETECTION ───────────────────────────────────────────────────────

_REJECTION_PATTERNS = [
    r"não[,\s!]",
    r"nao[,\s!]",
    r"^não$",
    r"^nao$",
    r"cancela",
    r"esquece",
    r"para aí",
    r"desiste",
    r"muda isso",
    r"ajusta isso",
    r"na verdade",
    r"prefiro",
    r"melhor não",
]


def _is_rejection(message: str) -> bool:
    msg = message.lower().strip()
    return any(re.search(p, msg) for p in _REJECTION_PATTERNS)


# Padrão para detectar resultados de QA estruturados emitidos pelo Gemini
_QA_BATCH_RE = re.compile(r'\[QA_BATCH_RESULTS:(\{.*?\})\]', re.DOTALL)


def _parse_qa_batch_results(text: str) -> Optional[dict]:
    """
    Extrai dados de QA estruturados do formato emitido pelo Gemini:
    [QA_BATCH_RESULTS:{"threshold":75,"items":[...]}]

    Retorna dict com {action, params} para batch_qa_run, ou None se não encontrado.
    """
    m = _QA_BATCH_RE.search(text)
    if not m:
        return None
    try:
        data = json.loads(m.group(1))
        items = data.get("items")
        threshold = data.get("threshold", 75)
        if not items:
            return None
        return {
            "action": "batch_qa_run",
            "params": {"threshold": threshold, "items": items},
        }
    except Exception as e:
        log.warning(f"Erro ao parsear QA_BATCH_RESULTS: {e}")
        return None


# ── ROTAS API ─────────────────────────────────────────────────────────────────

@app.get("/api/state")
def get_state():
    god    = _read_json(STATE_PATH, {})
    jarvis = _read_json(JARVIS_STATE_PATH, {})
    return {"herb_marketing": god, "jarvis_os": jarvis}


@app.get("/api/contents")
def get_contents():
    state = _read_json(STATE_PATH, {})
    return state.get("contents", [])


@app.get("/api/summary")
def get_summary():
    god           = _read_json(STATE_PATH, {})
    jarvis        = _read_json(JARVIS_STATE_PATH, {})
    summary       = god.get("summary", {})
    hoje          = summary.get("hoje", {})
    semana        = summary.get("semana", {})
    pipeline      = summary.get("pipeline_status", {})
    qa_stats      = god.get("qa_stats", {})
    jarvis_prod   = jarvis.get("conteudo", {})
    jarvis_pipe   = jarvis.get("pipeline", {})
    pending_count = len(_read_json(OUTBOX_PATH, {}).get("pending", []))

    # Agrega conteúdos por formato (video/carrossel/imagem) para hoje
    today_str = datetime.now().strftime("%Y-%m-%d")
    all_contents = god.get("contents", [])
    formatos_hoje = {"video": 0, "carrossel": 0, "imagem": 0}
    for c in all_contents:
        criacao = c.get("data_criacao") or ""
        if criacao.startswith(today_str):
            tipo = (c.get("tipo_conteudo") or "").lower()
            if tipo in formatos_hoje:
                formatos_hoje[tipo] += 1

    pub_data = read_publishing_accounts()
    pub_accounts = pub_data.get("accounts", [])
    any_autopost_active = any(a.get("autopost", False) for a in pub_accounts)

    return {
        "hoje": hoje,
        "semana": semana,
        "pipeline": pipeline,
        "qa_stats": qa_stats,
        "jarvis_producao": {
            "produzidos_hoje": jarvis_prod.get("produzidos_hoje", {}),
            "publicados_hoje": jarvis_prod.get("publicados_hoje", {}),
            "reprovacoes": jarvis_pipe,
        },
        "notificacoes_pendentes": pending_count,
        "ultima_atualizacao": god.get("_last_updated", "—"),
        "formatos_hoje": formatos_hoje,
        "model":         JARVIS_MODEL_NAME,
        "publishing_accounts": {
            "accounts": pub_accounts,
            "any_autopost_active": any_autopost_active,
            "schema_version": pub_data.get("_schema_version", "v1"),
        },
        "alerts": {
            "gemini_api": {
                "status": "error",
                "code": _gemini_alert_state["code"],
                "message": _gemini_alert_state["message"],
                "first_detected": _gemini_alert_state["first_detected"],
            }
        } if _gemini_alert_state["active"] else {},
    }


@app.get("/api/notifications")
def get_notifications():
    outbox = _read_json(OUTBOX_PATH, {})
    return {
        "pending":      outbox.get("pending", [])[-10:],
        "sent_count":   len(outbox.get("sent", [])),
        "failed_count": len(outbox.get("failed", [])),
    }


# ── COMMAND API (PLAN-FIRST) ──────────────────────────────────────────────────

class CommandRequest(BaseModel):
    message: str


@app.post("/api/jarvis/command")
def jarvis_command(req: CommandRequest):
    """
    Command API — detecta intenção e retorna plano sem executar.
    Para executar, confirme via /api/jarvis/execute-plan.

    Body:
        message: Comando em português (ex: "produz 3 conteúdos sobre inchaço")

    Returns:
        {
            "detected": bool,
            "action":   str | null,
            "params":   dict | null,
            "plan":     dict | null,
            "blocked":  bool,
            "reason":   str | null,
        }
    """
    from dashboard.jarvis_commands import policy as policy_layer
    intent_data = detect_intent(req.message)
    if not intent_data:
        return {"detected": False}

    action = intent_data["action"]
    params = intent_data.get("params", {})
    pol = policy_layer.check(action)

    if not pol["allowed"]:
        return {
            "detected": True,
            "action": action,
            "blocked": True,
            "reason": pol["reason"],
        }

    plan = plan_generator.generate(action, params, req.message)
    return {
        "detected": True,
        "action": action,
        "params": params,
        "plan": plan.to_dict(),
        "blocked": False,
    }


class ExecutePlanRequest(BaseModel):
    action: str
    params: dict
    original_order: str
    plan_id: str
    plan_summary: str
    plan_type: str
    sensitivity: str


@app.post("/api/jarvis/execute-plan")
def jarvis_execute_plan(req: ExecutePlanRequest):
    """
    Executa um plano confirmado pelo CEO.

    Body:
        action, params, original_order, plan_id, plan_summary, plan_type, sensitivity

    Returns:
        { "result": dict, "plan_id": str }
    """
    result = execute_action(
        action=req.action,
        params=req.params,
        original_order=req.original_order,
        plan_id=req.plan_id,
        plan_summary=req.plan_summary,
        plan_type=req.plan_type,
        sensitivity=req.sensitivity,
    )
    return {"result": result, "plan_id": req.plan_id}


@app.get("/api/jarvis/audit")
def jarvis_audit(
    limit: int = 20,
    date: Optional[str] = None,
    intent: Optional[str] = None,
):
    """
    Retorna o log de auditoria com suporte a filtros.

    Query params:
        limit:  número de entradas recentes (default: 20, max: 500)
        date:   filtro de data — "hoje", "today", ou "YYYY-MM-DD"
        intent: filtrar por tipo de ação (ex: "produce_content")

    Returns:
        { "entries": [...], "total": int, "filters": {...}, "log_path": str }
    """
    limit = min(limit, 500)
    date_prefix = None
    if date:
        if date.lower() in ("today", "hoje"):
            date_prefix = datetime.now().strftime("%Y-%m-%d")
        else:
            date_prefix = date

    if not COMMAND_LOG_PATH.exists():
        return {
            "entries": [],
            "total": 0,
            "filters": {"date": date, "intent": intent, "limit": limit},
        }

    lines = COMMAND_LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
    entries = []
    for line in reversed(lines):
        if len(entries) >= limit:
            break
        try:
            entry = json.loads(line)
            if date_prefix and not entry.get("timestamp", "").startswith(date_prefix):
                continue
            if intent and entry.get("intent") != intent:
                continue
            entries.append(entry)
        except Exception:
            pass

    return {
        "entries": entries,
        "total": len(entries),
        "filters": {"date": date, "intent": intent, "limit": limit},
        "log_path": str(COMMAND_LOG_PATH),
    }


@app.get("/api/jarvis/config")
def jarvis_config():
    """Retorna configuração atual gerenciada pelo JARVIS (QA + funil)."""
    return {
        "qa":     _read_json(QA_CONFIG_PATH, {}),
        "funnel": _read_json(FUNNEL_CONFIG_PATH, {}),
    }


@app.get("/api/jarvis/config/goals")
def jarvis_goals():
    """Retorna metas diárias e semanais definidas pelo CEO."""
    return _read_json(GOALS_CONFIG_PATH, {"daily": {}, "weekly": {}})


@app.get("/api/jarvis/publishing-accounts")
def jarvis_publishing_accounts():
    """Retorna contas de publicação configuradas."""
    return _read_json(PUBLISHING_ACCOUNTS_PATH, {"accounts": []})


# ── FACEBOOK / INSTAGRAM OAUTH ────────────────────────────────────────────────

@app.get("/auth/facebook/start")
def facebook_oauth_start():
    """
    Inicia o fluxo OAuth com o Facebook.
    Redireciona o navegador para a tela de login/autorização da Meta.

    Pré-requisito: adicionar http://localhost:8000/auth/facebook/callback
    como Valid OAuth Redirect URI no Meta for Developers → app → Facebook Login.
    """
    try:
        auth_url = get_authorization_url()
        log.info(f"[OAuth] Redirecionando para autorização Meta: {auth_url[:80]}...")
        return RedirectResponse(url=auth_url)
    except RuntimeError as exc:
        return JSONResponse(
            status_code=500,
            content={"error": "Configuração incompleta", "detail": str(exc)},
        )


@app.get("/auth/facebook/callback")
def facebook_oauth_callback(code: str = None, error: str = None, error_description: str = None):
    """
    Callback OAuth — Meta redireciona para cá após autorização do usuário.

    Parâmetros (injetados pela Meta na URL):
        code:              código de autorização (sucesso)
        error:             código de erro (se usuário cancelou)
        error_description: descrição legível do erro
    """
    # Usuário cancelou ou ocorreu erro na Meta
    if error:
        log.warning(f"[OAuth] Autorização negada: {error} — {error_description}")
        return HTMLResponse(
            content=_oauth_result_html(
                success=False,
                title="Autorização cancelada",
                message=(
                    f"O acesso foi negado ou cancelado: {error_description or error}. "
                    "Tente novamente acessando <a href='/auth/facebook/start'>/auth/facebook/start</a>."
                ),
            )
        )

    if not code:
        return HTMLResponse(
            content=_oauth_result_html(
                success=False,
                title="Parâmetro ausente",
                message="Parâmetro 'code' não recebido. Inicie o fluxo em /auth/facebook/start.",
            ),
            status_code=400,
        )

    try:
        result = complete_oauth_flow(code)
        log.info(f"[OAuth] Fluxo concluído com sucesso: {result['page_name']}")
        return HTMLResponse(
            content=_oauth_result_html(
                success=True,
                title="Autorização concluída!",
                message=(
                    f"✅ <strong>{result['message']}</strong><br><br>"
                    f"Página: <code>{result['page_name']}</code> (ID: <code>{result['page_id']}</code>)<br>"
                    f"Instagram Business ID: <code>{result.get('instagram_business_id') or 'não encontrado'}</code><br>"
                    f"Token expira em: <code>{result['token_expires_at'][:10]}</code><br><br>"
                    "O <strong>publishing_accounts.json</strong> foi atualizado. "
                    "Reinicie o dashboard para que o JARVIS reconheça o autopost ativo.<br><br>"
                    "<a href='/'>← Voltar ao Dashboard</a>"
                ),
            )
        )
    except RuntimeError as exc:
        log.error(f"[OAuth] Falha no fluxo: {exc}")
        return HTMLResponse(
            content=_oauth_result_html(
                success=False,
                title="Erro na autorização",
                message=(
                    f"❌ {exc}<br><br>"
                    "Verifique se:<br>"
                    "• IG_APP_ID e IG_APP_SECRET estão corretos no .env<br>"
                    "• <code>http://localhost:8000/auth/facebook/callback</code> está listada "
                    "como Valid OAuth Redirect URI no Meta for Developers<br>"
                    "• O app tem o produto <em>Facebook Login for Business</em> adicionado<br><br>"
                    "<a href='/auth/facebook/start'>← Tentar novamente</a>"
                ),
            ),
            status_code=500,
        )


@app.get("/auth/facebook/status")
def facebook_oauth_status():
    """Retorna o status atual do token Facebook/Instagram (para o dashboard)."""
    return get_token_status()


@app.post("/auth/facebook/revoke")
def facebook_oauth_revoke():
    """Remove os tokens salvos e reverte o autopost para desativado."""
    try:
        revoke_tokens()
        return {"status": "revoked", "message": "Tokens removidos. Publicação revertida para manual."}
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={"error": "Falha ao revogar tokens", "detail": str(exc)},
        )


def _oauth_result_html(success: bool, title: str, message: str) -> str:
    """Gera página HTML simples para resultado do callback OAuth."""
    color  = "#22c55e" if success else "#ef4444"
    border = "#15803d" if success else "#991b1b"
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HerbCitrum — {title}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; background: #0f172a; color: #e2e8f0;
           display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
    .card {{ background: #1e293b; border: 1px solid {border}; border-radius: 12px;
             padding: 2rem; max-width: 520px; width: 90%; }}
    h1 {{ color: {color}; margin: 0 0 1rem; font-size: 1.4rem; }}
    p  {{ line-height: 1.6; color: #94a3b8; }}
    a  {{ color: #60a5fa; text-decoration: none; }}
    code {{ background: #0f172a; padding: 2px 6px; border-radius: 4px; font-size: 0.9em; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{title}</h1>
    <p>{message}</p>
  </div>
</body>
</html>"""


# ── TIKTOK OAUTH ──────────────────────────────────────────────────────────────

@app.get("/auth/tiktok/start")
def tiktok_oauth_start():
    """
    Inicia o fluxo OAuth TikTok v2.
    Redireciona o navegador para a tela de login/autorização do TikTok.

    Pré-requisito: adicionar http://localhost:8000/auth/tiktok/callback
    como Redirect URI no TikTok for Developers → app → Login Kit.
    """
    try:
        url = get_tiktok_auth_url()
        log.info(f"[TikTok OAuth] Redirecionando para autorização TikTok: {url[:80]}...")
        return RedirectResponse(url=url)
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={"error": "Configuração TikTok incompleta", "detail": str(exc)},
        )


@app.get("/auth/tiktok/callback")
def tiktok_oauth_callback(code: str | None = None, error: str | None = None):
    """
    Callback OAuth — TikTok redireciona para cá após autorização do usuário.
    Parâmetros: code (sucesso) ou error (negação/cancelamento).
    """
    if error or not code:
        log.warning(f"[TikTok OAuth] Erro ou cancelamento: {error}")
        return HTMLResponse(
            content=_oauth_result_html(
                success=False,
                title="Autorização cancelada",
                message=(
                    f"O acesso foi negado ou cancelado: {error or 'código não recebido'}. "
                    "Tente novamente acessando <a href='/auth/tiktok/start'>/auth/tiktok/start</a>."
                ),
            ),
            status_code=400,
        )

    try:
        payload = tiktok_exchange_code(code)
        tiktok_save_tokens(payload)
        log.info("[TikTok OAuth] Fluxo concluído com sucesso.")
        return HTMLResponse(
            content=_oauth_result_html(
                success=True,
                title="TikTok conectado!",
                message=(
                    "✅ <strong>TikTok conectado com sucesso ao Jarvis OS.</strong><br><br>"
                    f"open_id: <code>{payload.get('open_id', 'N/A')}</code><br>"
                    f"Escopos: <code>{payload.get('scope', 'N/A')}</code><br><br>"
                    "Já é possível ativar autopost para TikTok no Jarvis OS.<br><br>"
                    "<a href='/'>← Voltar ao Dashboard</a>"
                ),
            )
        )
    except Exception as exc:
        log.error(f"[TikTok OAuth] Falha no fluxo: {exc}")
        return HTMLResponse(
            content=_oauth_result_html(
                success=False,
                title="Erro na autorização TikTok",
                message=(
                    f"❌ {exc}<br><br>"
                    "Verifique se:<br>"
                    "• TIKTOK_APP_ID e TIKTOK_APP_SECRET estão corretos no .env<br>"
                    "• <code>http://localhost:8000/auth/tiktok/callback</code> está cadastrada "
                    "como Redirect URI no TikTok for Developers<br>"
                    "• O app tem o produto <em>Login Kit</em> configurado<br><br>"
                    "<a href='/auth/tiktok/start'>← Tentar novamente</a>"
                ),
            ),
            status_code=500,
        )


@app.get("/auth/tiktok/status")
def tiktok_status():
    """Retorna o status atual do token TikTok (para o dashboard)."""
    return tiktok_token_status()


@app.post("/auth/tiktok/revoke")
def tiktok_revoke():
    """Remove os tokens TikTok salvos e reverte o autopost para desativado."""
    try:
        tiktok_revoke_tokens()
        return {"status": "revoked", "message": "Tokens TikTok removidos. Autopost desativado."}
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={"error": "Falha ao revogar tokens do TikTok", "detail": str(exc)},
        )


@app.get("/api/alerts")
def get_alerts():
    """Retorna alertas ativos do sistema (ex: chave Gemini inválida)."""
    alerts = {}
    if _gemini_alert_state["active"]:
        alerts["gemini_api"] = {
            "status": "error",
            "code":   _gemini_alert_state["code"],
            "message": _gemini_alert_state["message"],
            "first_detected": _gemini_alert_state["first_detected"],
        }
    return {"alerts": alerts, "has_alerts": bool(alerts)}


@app.get("/api/chat/history")
def get_chat_history(limit: int = 50, date: Optional[str] = None):
    """
    Retorna histórico de chat do chat_log.jsonl.

    Query params:
        limit: número de mensagens a retornar (default 50, max 200)
        date:  "hoje", "today" ou "YYYY-MM-DD" (default: hoje)

    Returns:
        { "messages": [...], "total": int }
    """
    limit = min(limit, 200)

    date_filter = None
    if date:
        if date.lower() in ("hoje", "today"):
            date_filter = datetime.now().strftime("%Y-%m-%d")
        else:
            date_filter = date
    else:
        date_filter = datetime.now().strftime("%Y-%m-%d")

    if not CHAT_LOG_PATH.exists():
        return {"messages": [], "total": 0}

    lines = CHAT_LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
    messages = []
    for line in lines:
        try:
            entry = json.loads(line)
            ts = entry.get("timestamp", "")
            if date_filter and not ts.startswith(date_filter):
                continue
            messages.append(entry)
        except Exception:
            pass

    messages = messages[-limit:]
    return {"messages": messages, "total": len(messages)}


# ── WEBSOCKET CHAT ────────────────────────────────────────────────────────────

@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    log.info("Chat WebSocket conectado.")

    model = genai.GenerativeModel(
        model_name="models/gemini-2.5-flash",
        system_instruction=_get_jarvis_system_prompt(),
    )
    chat = model.start_chat(history=[])

    # Estado do plano pendente por sessão
    session_plan_store = PlanStore()

    # Saudação inicial com contexto do estado atual
    context = _build_operation_context()
    greeting_prompt = (
        f"O CEO Rodrigo acabou de abrir o dashboard. "
        f"Faça uma saudação executiva curta (3-4 linhas) com snapshot do estado atual. "
        f"Mencione brevemente que agora funciona com plano de ação: você propõe, ele confirma, você executa. "
        f"Dados abaixo:\n\n{context}"
    )

    try:
        response = chat.send_message(greeting_prompt)
        await websocket.send_json({
            "type":      "message",
            "role":      "jarvis",
            "content":   response.text,
            "timestamp": datetime.now().isoformat(),
        })
        _append_chat_log("jarvis", response.text)
    except Exception as e:
        err_str = str(e)
        if _is_gemini_key_error(err_str):
            _handle_gemini_key_error(err_str)
            await websocket.send_json({
                "type":      "message",
                "role":      "jarvis",
                "content":   (
                    "⚠️ **Modo degradado** — Chave da Gemini inválida ou expirada (API_KEY_INVALID).\n\n"
                    "Já registrei um alerta no audit e na fila de notificações. "
                    "**Para restaurar:** gere uma nova key no Google AI Studio, atualize `GEMINI_API_KEY` "
                    "no arquivo `.env` e reinicie o serviço da dashboard.\n\n"
                    "Posso consultar estado e logs, mas não consigo gerar análises que dependem do modelo."
                ),
                "timestamp": datetime.now().isoformat(),
                "command_executed": {
                    "type":   "error",
                    "intent": "gemini_api_key_error",
                    "text":   "Modo degradado — chave Gemini inválida",
                },
            })
        else:
            await websocket.send_json({"type": "error", "content": err_str})

    # Loop principal do chat
    try:
        while True:
            data         = await websocket.receive_json()
            user_message = data.get("message", "").strip()
            if not user_message:
                continue

            _append_chat_log("user", user_message)
            await websocket.send_json({"type": "typing", "content": "..."})

            # ── VERIFICAR SE É CONFIRMAÇÃO DE PLANO PENDENTE ─────────────────
            if session_plan_store.has_pending() and intent_detector.is_confirmation(user_message):
                plan = session_plan_store.get()

                result = execute_action(
                    action=plan.action,
                    params=plan.params,
                    original_order=plan.original_order,
                    plan_id=plan.id,
                    plan_summary=plan.titulo,
                    plan_type=plan.type,
                    sensitivity=plan.sensitivity,
                )
                session_plan_store.clear()

                context = _build_operation_context()
                status = result.get("status", "?")
                if status == "success":
                    prompt = (
                        f"[PLANO EXECUTADO — SUCESSO]\n"
                        f"Plano: {plan.titulo} ({plan.id})\n"
                        f"Ação: {plan.action}\n"
                        f"Resultado: {result.get('message', '')}\n"
                        f"Detalhes: {json.dumps(result, ensure_ascii=False)}\n\n"
                        f"[CONTEXTO ATUALIZADO]\n{context}\n\n"
                        f"[CEO]\n{user_message}\n\n"
                        f"Confirme o que foi feito, informe o efeito esperado e o próximo passo."
                    )
                elif status == "warning":
                    prompt = (
                        f"[PLANO EXECUTADO — AVISO]\n"
                        f"Plano: {plan.titulo} ({plan.id})\n"
                        f"Ação: {plan.action}\n"
                        f"Aviso: {result.get('message', '')}\n\n"
                        f"[CONTEXTO ATUALIZADO]\n{context}\n\n"
                        f"[CEO]\n{user_message}\n\n"
                        f"Explique que o plano foi executado mas com aviso: o estado pode não ter sido modificado. "
                        f"Sugira próximo passo (ex: registrar conteúdos, definir scores)."
                    )
                else:
                    prompt = (
                        f"[ERRO NA EXECUÇÃO DO PLANO]\n"
                        f"Plano: {plan.titulo} ({plan.id})\n"
                        f"Erro: {result.get('message', 'Erro desconhecido')}\n\n"
                        f"[CONTEXTO]\n{context}\n\n"
                        f"[CEO]\n{user_message}\n\n"
                        f"Explique o erro e sugira como proceder."
                    )

                badge = {
                    "type": result.get("status", "error"),
                    "intent": plan.action,
                    "plan_id": plan.id,
                    "text": result.get("message", ""),
                }
                await _send_gemini_response(websocket, chat, prompt, badge)
                continue

            # ── VERIFICAR SE É REJEIÇÃO/AJUSTE DE PLANO ──────────────────────
            if session_plan_store.has_pending() and _is_rejection(user_message):
                plan = session_plan_store.get()
                session_plan_store.clear()
                context = _build_operation_context()
                prompt = (
                    f"[PLANO CANCELADO PELO CEO]\n"
                    f"Plano cancelado: {plan.titulo} ({plan.id})\n\n"
                    f"[CONTEXTO]\n{context}\n\n"
                    f"[CEO]\n{user_message}\n\n"
                    f"Reconheça o cancelamento. Se o CEO pediu ajuste, pergunte como reformular. "
                    f"Se simplesmente cancelou, confirme e fique disponível."
                )
                await _send_gemini_response(
                    websocket, chat, prompt,
                    {"type": "cancelled", "intent": plan.action, "text": "Plano cancelado"},
                )
                continue

            # ── DETECTAR INTENÇÃO DE MUTAÇÃO ──────────────────────────────────
            intent_data = detect_intent(user_message)

            if intent_data:
                action = intent_data["action"]
                params = intent_data.get("params", {})

                from dashboard.jarvis_commands import policy as policy_layer
                pol = policy_layer.check(action)

                if not pol["allowed"]:
                    context = _build_operation_context()
                    prompt = (
                        f"[AÇÃO BLOQUEADA POR POLICY]\n"
                        f"Ação: {action}\n"
                        f"Motivo: {pol['reason']}\n\n"
                        f"[CONTEXTO]\n{context}\n\n"
                        f"[CEO]\n{user_message}\n\n"
                        f"Explique que essa ação está permanentemente bloqueada e por quê."
                    )
                    await _send_gemini_response(
                        websocket, chat, prompt,
                        {"type": "blocked", "intent": action, "text": pol["reason"]},
                    )
                    continue

                # Gerar plano e armazenar para confirmação
                plan = plan_generator.generate(action, params, user_message)
                session_plan_store.set(plan)

                context = _build_operation_context()
                plan_txt = plan.to_chat_summary()
                prompt = (
                    f"[PLANO GERADO — AGUARDANDO CONFIRMAÇÃO DO CEO]\n"
                    f"{plan_txt}\n\n"
                    f"[CONTEXTO OPERACIONAL]\n{context}\n\n"
                    f"[MENSAGEM DO CEO]\n{user_message}\n\n"
                    f"Apresente o plano de forma executiva. Mostre diagnóstico atual, o que será mudado, "
                    f"riscos relevantes e pergunte 'Posso aplicar, Rodrigo?'."
                )
                badge = {
                    "type": "plan",
                    "intent": action,
                    "plan_id": plan.id,
                    "sensitivity": plan.sensitivity,
                    "text": plan.titulo,
                }
                await _send_gemini_response(websocket, chat, prompt, badge)
                continue

            # ── SEM INTENÇÃO DE MUTAÇÃO — CONVERSA NORMAL ────────────────────
            session_plan_store.clear()  # Limpar plano pendente se usuário mudou de assunto
            context = _build_operation_context()
            prompt = (
                f"[CONTEXTO OPERACIONAL ATUALIZADO]\n{context}\n\n"
                f"[CEO]\n{user_message}"
            )
            try:
                response = chat.send_message(prompt)
                response_text = response.text

                # Verificar se Gemini emitiu resultados de QA estruturados para persistir
                qa_intent = _parse_qa_batch_results(response_text)
                if qa_intent:
                    # Remover bloco estruturado do texto visível ao CEO
                    clean_text = _QA_BATCH_RE.sub("", response_text).strip()

                    # Gerar plano de registro e armazenar para confirmação
                    qa_plan = plan_generator.generate(
                        qa_intent["action"], qa_intent["params"], user_message
                    )
                    session_plan_store.set(qa_plan)
                    badge = {
                        "type": "plan",
                        "intent": qa_intent["action"],
                        "plan_id": qa_plan.id,
                        "sensitivity": qa_plan.sensitivity,
                        "text": qa_plan.titulo,
                    }
                    await websocket.send_json({
                        "type": "message",
                        "role": "jarvis",
                        "content": clean_text + (
                            f"\n\n📋 **Plano gerado para registrar esses resultados em state.json.** "
                            f"Responda 'Confirmo, Jarvis' para persistir os scores e atualizar o dashboard."
                        ),
                        "timestamp": datetime.now().isoformat(),
                        "command_executed": badge,
                    })
                    _append_chat_log("jarvis", response_text)
                else:
                    await websocket.send_json({
                        "type": "message",
                        "role": "jarvis",
                        "content": response_text,
                        "timestamp": datetime.now().isoformat(),
                    })
                    _append_chat_log("jarvis", response_text)
            except Exception as e:
                err_str = str(e)
                log.error(f"Erro Gemini (conversa normal): {e}")
                if _is_gemini_key_error(err_str):
                    _handle_gemini_key_error(err_str)
                    await websocket.send_json({
                        "type":      "message",
                        "role":      "jarvis",
                        "content":   (
                            "Rodrigo, estou sem acesso ao modelo Gemini — a chave da API está inválida "
                            "ou expirada (API_KEY_INVALID). Já registrei um alerta no audit e na fila "
                            "de notificações.\n\n"
                            "**Para restaurar:** gere uma nova key no Google AI Studio, atualize "
                            "`GEMINI_API_KEY` no arquivo `.env` e reinicie o serviço da dashboard.\n\n"
                            "Enquanto isso, posso consultar o estado da operação, logs e configurações — "
                            "mas não consigo gerar análises ou planos que dependem do modelo de linguagem."
                        ),
                        "timestamp": datetime.now().isoformat(),
                        "command_executed": {
                            "type":   "error",
                            "intent": "gemini_api_key_error",
                            "text":   "Modo degradado — chave Gemini inválida",
                        },
                    })
                else:
                    await websocket.send_json({
                        "type":      "message",
                        "role":      "jarvis",
                        "content":   f"Erro ao processar resposta: {e}",
                        "timestamp": datetime.now().isoformat(),
                    })

    except WebSocketDisconnect:
        log.info("Chat WebSocket desconectado.")


# ── HELPERS WebSocket ─────────────────────────────────────────────────────────

async def _send_gemini_response(
    websocket: WebSocket,
    chat,
    prompt: str,
    command_executed: Optional[dict] = None,
):
    """Envia prompt para Gemini e retorna resposta ao WebSocket."""
    try:
        response = chat.send_message(prompt)
        payload = {
            "type":      "message",
            "role":      "jarvis",
            "content":   response.text,
            "timestamp": datetime.now().isoformat(),
        }
        if command_executed:
            payload["command_executed"] = command_executed
        await websocket.send_json(payload)
        _append_chat_log("jarvis", response.text)
    except Exception as e:
        err_str = str(e)
        log.error(f"Erro Gemini: {e}")
        if _is_gemini_key_error(err_str):
            _handle_gemini_key_error(err_str)
            await websocket.send_json({
                "type":      "message",
                "role":      "jarvis",
                "content":   (
                    "Rodrigo, estou sem acesso ao modelo Gemini — a chave da API está inválida "
                    "ou expirada (API_KEY_INVALID). Já registrei um alerta no audit e na fila "
                    "de notificações.\n\n"
                    "**Para restaurar:** gere uma nova key no Google AI Studio, atualize "
                    "`GEMINI_API_KEY` no arquivo `.env` e reinicie o serviço da dashboard.\n\n"
                    "Enquanto isso, posso consultar o estado da operação, logs e configurações — "
                    "mas não consigo gerar análises ou planos que dependem do modelo de linguagem."
                ),
                "timestamp": datetime.now().isoformat(),
                "command_executed": {
                    "type":   "error",
                    "intent": "gemini_api_key_error",
                    "text":   "Modo degradado — chave Gemini inválida",
                },
            })
        else:
            await websocket.send_json({
                "type":      "message",
                "role":      "jarvis",
                "content":   f"Erro ao processar: {e}",
                "timestamp": datetime.now().isoformat(),
            })


# ── FRONTEND ─────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    html_path = Path(__file__).parent / "index.html"
    if html_path.exists():
        return HTMLResponse(html_path.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>index.html não encontrado</h1>")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("dashboard.api:app", host="0.0.0.0", port=8000, reload=True)
