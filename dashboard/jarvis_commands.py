"""
dashboard/jarvis_commands.py — JARVIS COO Command Executor
==========================================================

Camada de execução de comandos para o JARVIS COO.
Mapeia intenções de linguagem natural em ações concretas no sistema HerbCitrum.

Arquitetura:
    detect_intent(message) → intent + params
        ↓
    PlanGenerator.generate(action, params, original_order)  [em jarvis_plans.py]
        ↓
    [Apresentar ao CEO]
        ↓
    execute_action(action, params, original_order, plan_id, ...)
        ↓
    CommandExecutor → AuditLogger

Ações disponíveis:
    produce_content             — Registra conteúdos planejados no pipeline
    produce_content_multi       — Registra múltiplos lotes em uma chamada
    handoff_to_jarvis_os        — Envia aprovados para integrations/jarvis-os/inputs/
    update_qa_threshold         — Ajusta score mínimo de QA por tipo de conteúdo
    update_funnel_mix           — Redefine mix de funil (topo/meio/fundo %)
    reorganize_calendar         — Redefine ênfase do calendário semanal
    mark_red_flag_rule          — Adiciona regra automática de red flag ao QA
    publish_content             — Marca conteúdos para publicação (SENSÍVEL)
    move_content_stage          — Move conteúdo para novo estágio do pipeline
    batch_qa_run                — Aplica QA em lote com threshold definido
    archive_below_threshold     — Arquiva conteúdos abaixo do threshold (SENSÍVEL)
    update_goals                — Atualiza metas diárias ou semanais
    create_workflow             — Cria novo arquivo YAML de workflow
    edit_workflow               — Edita workflow existente (adiciona nota de mudança)
    create_template             — Cria novo template markdown
    configure_notification      — Configura canal de notificação para evento
    trigger_jarvis_os_run       — Dispara pipeline de produção de vídeo no jarvis-os
"""

import json
import re
import uuid
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# ── PATHS ─────────────────────────────────────────────────────────────────────

BASE_DIR           = Path(__file__).parent.parent   # jarvis-os-god/
STATE_PATH         = BASE_DIR / "dashboard" / "state.json"
OUTBOX_PATH        = BASE_DIR / "notifications" / "outbox.json"
QA_CONFIG_PATH     = BASE_DIR / "dashboard" / "qa_config.json"
FUNNEL_CONFIG_PATH = BASE_DIR / "dashboard" / "funnel_config.json"
GOALS_CONFIG_PATH  = BASE_DIR / "dashboard" / "goals_config.json"
INTEGRATIONS_DIR   = BASE_DIR / "integrations" / "jarvis-os" / "inputs"
COMMAND_LOG_PATH   = BASE_DIR / "dashboard" / "command_log.jsonl"


# ── AUDIT LOGGER ──────────────────────────────────────────────────────────────

class AuditLogger:
    """Appends every command execution to command_log.jsonl."""

    @staticmethod
    def log(
        intent: str,
        params: dict,
        result: dict,
        original_order: str = "",
        plan_id: str = "",
        plan_summary: str = "",
        plan_type: str = "",
        sensitivity: str = "normal",
        initiator: str = "Rodrigo (CEO)",
    ):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "initiator": initiator,
            "original_order": original_order,
            "plan_id": plan_id,
            "plan_type": plan_type,
            "plan_summary": plan_summary,
            "intent": intent,
            "params": params,
            "sensitivity": sensitivity,
            "result": result,
        }
        COMMAND_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(COMMAND_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        status = result.get("status", "?")
        log.info(f"[JARVIS-AUDIT] {intent}({params}) → {status}")


# ── POLICY LAYER ──────────────────────────────────────────────────────────────

# Ações que podem ser executadas após confirmação de plano
SAFE_ACTIONS = {
    "produce_content",
    "produce_content_multi",
    "handoff_to_jarvis_os",
    "update_qa_threshold",
    "update_funnel_mix",
    "reorganize_calendar",
    "mark_red_flag_rule",
    "move_content_stage",
    "batch_qa_run",
    "delete_rejected",
    "update_goals",
    "update_goals_bulk",
    "reset_daily_state",
    "create_workflow",
    "edit_workflow",
    "create_template",
    "configure_notification",
    "trigger_jarvis_os_run",
}

# Ações sensíveis (alta_sensibilidade) — plano sempre exibe aviso claro
SENSITIVE_ACTIONS = {
    "publish_content",          # irreversível, afeta plataformas externas
    "archive_below_threshold",  # irreversível em lote
}

# Ações completamente bloqueadas por policy permanente
BLOCKED_ACTIONS = {
    "mass_delete_content",
    "change_api_keys",
    "change_integration_credentials",
}


class PolicyLayer:

    @staticmethod
    def check(action: str) -> dict:
        if action in BLOCKED_ACTIONS:
            return {
                "allowed": False,
                "sensitive": False,
                "reason": f"Ação '{action}' bloqueada permanentemente por policy de segurança.",
            }
        if action in SENSITIVE_ACTIONS:
            return {
                "allowed": True,
                "sensitive": True,
                "reason": f"Ação '{action}' é de alta sensibilidade — plano gerado com aviso.",
            }
        return {"allowed": True, "sensitive": False}


# ── STATE HELPERS ─────────────────────────────────────────────────────────────

def _read_json(path: Path, default=None) -> dict:
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        log.warning(f"Erro ao ler {path}: {e}")
    return default if default is not None else {}


def _write_json(path: Path, data: dict) -> bool:
    """Grava JSON no arquivo com flush explícito. Retorna True em sucesso, False em falha."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
        return True
    except Exception as e:
        log.error(f"[IO ERROR] Falha ao gravar {path}: {e}")
        return False


def _verify_write(path: Path, key: str, expected) -> bool:
    """Relê o arquivo e verifica se key == expected. Suporta notação ponto (a.b.c)."""
    try:
        data = _read_json(path, {})
        val = data
        for part in key.split("."):
            if not isinstance(val, dict):
                return False
            val = val.get(part)
        return val == expected
    except Exception:
        return False


def _update_state(updates_fn) -> dict:
    """Lê state.json, aplica updates_fn(state), salva de volta com verificação pós-escrita."""
    state = _read_json(STATE_PATH, {})
    updates_fn(state)
    now_iso = datetime.now().isoformat()
    state["_last_updated"] = now_iso
    ok = _write_json(STATE_PATH, state)
    if not ok:
        raise IOError(f"Falha ao gravar {STATE_PATH} — verifique permissões/caminho.")
    if not _verify_write(STATE_PATH, "_last_updated", now_iso):
        raise IOError(
            f"Verificação pós-escrita falhou em {STATE_PATH} — arquivo não foi persistido corretamente."
        )
    return state


# ── COMMAND EXECUTOR ──────────────────────────────────────────────────────────

class CommandExecutor:
    """Executa ações concretas no sistema HerbCitrum."""

    # ── CONTEÚDO E PRODUÇÃO ──────────────────────────────────────────────────

    def produce_content(
        self, dor: str, quantity: int = 1, content_type: str = "video"
    ) -> dict:
        """
        Registra conteúdos planejados em state.json.
        Incrementa contadores do dia e fila CONTENT_PLANNED.
        """
        today = datetime.now().strftime("%Y%m%d")
        new_ids = []

        def update(state):
            contents = state.setdefault("contents", [])
            seq_base = len(contents) + 1
            for i in range(quantity):
                content_id = (
                    f"hm-{today}-{re.sub(r'[^a-z0-9]', '-', dor.lower())[:20]}-{seq_base + i:03d}"
                )
                contents.append({
                    "id": content_id,
                    "dor_foco": dor,
                    "tipo": content_type,
                    "status": "planejado",
                    "qa_score": None,
                    "criado_em": datetime.now().isoformat(),
                    "atualizado_em": datetime.now().isoformat(),
                    "canal": "instagram_reels",
                    "funnel_stage": "topo",
                    "notas": (
                        f"Planejado via JARVIS COO — aguarda execução "
                        f"pelo squad herb-marketing (@hm-orchestrator)"
                    ),
                })
                new_ids.append(content_id)
            hoje = state.setdefault("summary", {}).setdefault("hoje", {})
            hoje["planejados"] = hoje.get("planejados", 0) + quantity
            state.setdefault("summary", {}).setdefault("pipeline_status", {})
            state["summary"]["pipeline_status"]["herb_marketing"] = "verde"

        _update_state(update)
        self._queue_notification(
            "CONTENT_PLANNED",
            new_ids[0] if new_ids else "?",
            {"dor": dor, "quantity": quantity, "ids": new_ids},
        )
        return {
            "status": "success",
            "message": (
                f"{quantity} conteúdo(s) sobre '{dor}' registrado(s) no pipeline. "
                f"IDs: {', '.join(new_ids)}. "
                f"Próximo passo: acionar @hm-orchestrator para executar a produção."
            ),
            "content_ids": new_ids,
        }

    def produce_content_multi(self, batches: list) -> dict:
        """Registra múltiplos lotes de conteúdo em uma só chamada."""
        all_ids = []
        for batch in batches:
            r = self.produce_content(**batch)
            if r.get("content_ids"):
                all_ids.extend(r["content_ids"])
        return {
            "status": "success",
            "message": (
                f"{len(all_ids)} conteúdo(s) registrado(s) no pipeline: {', '.join(all_ids)}. "
                f"Próximo passo: acionar @hm-orchestrator para cada lote."
            ),
            "content_ids": all_ids,
        }

    # ── HANDOFF JARVIS OS ────────────────────────────────────────────────────

    def handoff_to_jarvis_os(
        self, filter_type: str = "approved_today", content_id: str = None
    ) -> dict:
        """
        Move conteúdos aprovados para integrations/jarvis-os/inputs/{id}/.
        Gera briefing.txt e pacote.json prontos para o pipeline de vídeo.
        """
        state = _read_json(STATE_PATH, {})
        contents = state.get("contents", [])

        if content_id:
            candidates = [c for c in contents if c.get("id") == content_id]
        elif filter_type in ("approved_today", "all_approved"):
            candidates = [c for c in contents if c.get("status") == "aprovado"]
        else:
            candidates = [c for c in contents if c.get("status") == "aprovado"]

        if not candidates:
            return {
                "status": "warning",
                "message": (
                    "Nenhum conteúdo aprovado encontrado para handoff. "
                    "Verifique se há conteúdos com status 'aprovado' no pipeline."
                ),
            }

        handed_off = []
        for content in candidates:
            cid = content["id"]
            dest = INTEGRATIONS_DIR / cid
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "briefing.txt").write_text(
                self._generate_briefing(content), encoding="utf-8"
            )
            (dest / "pacote.json").write_text(
                json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            handed_off.append(cid)

        def update(state):
            for c in state.get("contents", []):
                if c["id"] in handed_off:
                    c["status"] = "enviado_jarvis"
                    c["atualizado_em"] = datetime.now().isoformat()
            hoje = state.setdefault("summary", {}).setdefault("hoje", {})
            hoje["enviados_jarvis"] = hoje.get("enviados_jarvis", 0) + len(handed_off)
            state.setdefault("summary", {}).setdefault("pipeline_status", {})
            state["summary"]["pipeline_status"]["handoff_jarvis"] = "verde"

        _update_state(update)
        self._queue_notification(
            "HANDOFF_READY",
            handed_off[0] if handed_off else "?",
            {"ids": handed_off, "count": len(handed_off)},
        )
        return {
            "status": "success",
            "message": (
                f"{len(handed_off)} conteúdo(s) enviados para Jarvis OS: "
                f"{', '.join(handed_off)}. "
                f"Briefings gerados em integrations/jarvis-os/inputs/."
            ),
            "handed_off": handed_off,
        }

    # ── QUALIDADE E REGRAS ───────────────────────────────────────────────────

    def update_qa_threshold(self, score: int, content_type: str = "all") -> dict:
        """Atualiza score mínimo de QA para um tipo de conteúdo."""
        if not (0 <= score <= 100):
            return {"status": "error", "message": "Score deve ser entre 0 e 100."}
        qa_config = _read_json(QA_CONFIG_PATH, {"thresholds": {}, "red_flags": []})
        qa_config["thresholds"][content_type] = score
        qa_config["_updated_at"] = datetime.now().isoformat()
        qa_config["_updated_by"] = "JARVIS COO"
        _write_json(QA_CONFIG_PATH, qa_config)
        return {
            "status": "success",
            "message": (
                f"Threshold de QA atualizado: tipo '{content_type}' → mínimo {score}/100. "
                f"O agente @hm-qa (Ana) usará esse parâmetro nas próximas validações."
            ),
            "thresholds": qa_config["thresholds"],
        }

    def mark_red_flag_rule(self, pattern: str, reason: str = "") -> dict:
        """Adiciona regra automática de red flag ao sistema de QA."""
        qa_config = _read_json(QA_CONFIG_PATH, {"thresholds": {}, "red_flags": []})
        rule = {
            "id": str(uuid.uuid4())[:8],
            "pattern": pattern,
            "reason": reason or "Definido pelo CEO via JARVIS COO",
            "created_at": datetime.now().isoformat(),
            "active": True,
        }
        qa_config.setdefault("red_flags", []).append(rule)
        qa_config["_updated_at"] = datetime.now().isoformat()
        _write_json(QA_CONFIG_PATH, qa_config)
        return {
            "status": "success",
            "message": (
                f"Red flag automática adicionada: qualquer conteúdo com '{pattern}' "
                f"será sinalizado. Rule ID: {rule['id']}."
            ),
            "rule_id": rule["id"],
        }

    # ── CALENDÁRIO E ESTRATÉGIA ──────────────────────────────────────────────

    def update_funnel_mix(
        self, stage: str, percentage: int, timeframe: str = "semana"
    ) -> dict:
        """Redefine a meta de mix de funil para um estágio."""
        valid_stages = {"topo", "meio", "fundo"}
        stage = stage.lower()
        if stage not in valid_stages:
            return {
                "status": "error",
                "message": "Estágio inválido. Use: topo, meio ou fundo.",
            }
        if not (0 <= percentage <= 100):
            return {"status": "error", "message": "Percentual deve ser entre 0 e 100."}

        config = _read_json(FUNNEL_CONFIG_PATH, {"targets": {}, "history": []})
        config.setdefault("targets", {})[stage] = percentage
        config["targets"]["_timeframe"] = timeframe
        config.setdefault("history", []).append({
            "timestamp": datetime.now().isoformat(),
            "change": {stage: percentage, "timeframe": timeframe},
            "by": "JARVIS COO",
        })
        config["_updated_at"] = datetime.now().isoformat()
        _write_json(FUNNEL_CONFIG_PATH, config)
        return {
            "status": "success",
            "message": (
                f"Mix de funil atualizado: {stage} → {percentage}% ({timeframe}). "
                f"A Sofia (estrategista) usará essa meta no próximo planejamento."
            ),
            "targets": config["targets"],
        }

    def reorganize_calendar(
        self, emphasis: str = "topo", timeframe: str = "semana"
    ) -> dict:
        """Reorienta o calendário de conteúdo com nova ênfase de funil."""
        config = _read_json(FUNNEL_CONFIG_PATH, {"targets": {}, "calendar": {}})
        config.setdefault("calendar", {}).update({
            "emphasis": emphasis,
            "timeframe": timeframe,
            "instruction": f"Priorizar conteúdo de {emphasis} de funil em {timeframe}",
            "_updated_at": datetime.now().isoformat(),
            "_updated_by": "JARVIS COO",
        })
        _write_json(FUNNEL_CONFIG_PATH, config)
        return {
            "status": "success",
            "message": (
                f"Calendário reorganizado: ênfase em {emphasis} de funil ({timeframe}). "
                f"A Sofia lerá essa configuração no próximo planejamento de conteúdo."
            ),
        }

    # ── PUBLICAÇÃO (SENSÍVEL) ─────────────────────────────────────────────────

    def can_autopost_to(self, account_id: str) -> bool:
        """
        Retorna True apenas se a conta tiver autopost:true em publishing_accounts.json.
        Enquanto nenhuma integração real existir, sempre retorna False.
        """
        try:
            pub_path = STATE_PATH.parent / "publishing_accounts.json"
            if not pub_path.exists():
                return False
            with open(pub_path, "r", encoding="utf-8") as f:
                pub_data = json.load(f)
            for acc in pub_data.get("accounts", []):
                if acc.get("id") == account_id:
                    return bool(acc.get("autopost", False))
        except Exception as e:
            log.warning(f"[can_autopost_to] Erro ao ler publishing_accounts.json: {e}")
        return False

    def queue_autopost(self, content_id: str, account_id: str) -> dict:
        """
        Stub para futura integração de autopost.
        Enquanto não implementado, registra no log e retorna status claro.
        NÃO publica nada — apenas documenta a tentativa.
        """
        log.warning(
            f"[AUTOPOST STUB] queue_autopost chamado: content_id={content_id!r}, "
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

    def publish_content(
        self, platform: str, filter_type: str = "approved", content_id: str = None
    ) -> dict:
        """
        Marca conteúdos como publicados NO STATE.JSON LOCAL (simulação).
        NÃO realiza postagem real em Instagram, TikTok ou qualquer plataforma.
        SENSÍVEL: requer confirmação explícita do CEO via plano de ação.

        Para publicação real em redes sociais, verifique publishing_accounts.json
        e use can_autopost_to() antes. Enquanto autopost=false, a postagem é manual.
        """
        state = _read_json(STATE_PATH, {})
        contents = state.get("contents", [])

        if content_id:
            targets = [c for c in contents if c.get("id") == content_id]
        else:
            targets = [
                c for c in contents
                if c.get("status") in ("aprovado", "enviado_jarvis")
            ]

        if not targets:
            return {
                "status": "warning",
                "message": "Nenhum conteúdo disponível para publicação.",
            }

        target_ids = [t["id"] for t in targets]

        def update(state):
            for c in state.get("contents", []):
                if c["id"] in target_ids:
                    c.setdefault("publicacao", {})[platform] = "agendado"
                    c["status"] = "publicado"
                    c["atualizado_em"] = datetime.now().isoformat()
            hoje = state.setdefault("summary", {}).setdefault("hoje", {})
            hoje["publicados"] = hoje.get("publicados", 0) + len(target_ids)

        _update_state(update)
        return {
            "status": "success",
            "message": (
                f"{len(target_ids)} conteúdo(s) marcados para publicação em {platform}: "
                f"{', '.join(target_ids)}."
            ),
            "content_ids": target_ids,
        }

    # ── MOVE CONTENT STAGE ────────────────────────────────────────────────────

    def move_content_stage(self, content_id: str, to_stage: str, from_stage: str = None) -> dict:
        """Move um conteúdo para um novo estágio do pipeline."""
        valid_stages = {
            "planejado", "roteirizado", "aprovado", "enviado_jarvis",
            "video_pronto", "publicado", "arquivado", "reprovado", "excluido",
        }
        if to_stage not in valid_stages:
            return {
                "status": "error",
                "message": f"Estágio inválido. Use: {', '.join(sorted(valid_stages))}",
            }

        found = False
        old_stage = None

        def update(state):
            nonlocal found, old_stage
            for c in state.get("contents", []):
                if c.get("id") == content_id:
                    old_stage = c.get("status", "?")
                    c["status"] = to_stage
                    c["atualizado_em"] = datetime.now().isoformat()
                    found = True
                    break

        _update_state(update)

        if not found:
            return {"status": "error", "message": f"Conteúdo '{content_id}' não encontrado."}

        return {
            "status": "success",
            "message": f"Conteúdo '{content_id}' movido: '{old_stage}' → '{to_stage}'.",
            "content_id": content_id,
            "from_stage": old_stage,
            "to_stage": to_stage,
        }

    # ── BATCH QA ──────────────────────────────────────────────────────────────

    def batch_qa_run(self, threshold: int, content_type: str = "all", items: list = None) -> dict:
        """
        Aplica QA em lote.

        Se `items` fornecido: registra esses conteúdos em state.json com seus qa_scores
        ANTES de aplicar o threshold. Permite avaliar conteúdo externo ao pipeline.

        Se `items=None`: avalia conteúdos já existentes com qa_score definido.

        Sempre recalcula qa_stats completos (aprovados, reprovados, score_medio).
        """
        approved, rejected, skipped, registered = [], [], [], []
        today = datetime.now().strftime("%Y%m%d")

        def update(state):
            contents = state.setdefault("contents", [])

            # Fase 1: Registrar items fornecidos explicitamente (antes de aplicar threshold)
            if items:
                type_counters = {}
                for item in items:
                    itype = item.get("type", "video")
                    prefix = (
                        "V" if itype in ("video", "reels")
                        else "C" if itype in ("carrossel", "carousel")
                        else itype[0].upper()
                    )
                    type_counters[prefix] = type_counters.get(prefix, 0) + 1
                    seq = type_counters[prefix]

                    existing_id = item.get("id")
                    existing = (
                        next((c for c in contents if c.get("id") == existing_id), None)
                        if existing_id else None
                    )

                    if existing:
                        existing["qa_score"] = item.get("qa_score")
                        existing["atualizado_em"] = datetime.now().isoformat()
                    else:
                        content_id = existing_id or f"{prefix}-{today}-{seq:03d}"
                        contents.append({
                            "id": content_id,
                            "dor_foco": item.get("description", "Não especificado"),
                            "tipo": itype,
                            "status": "video_pronto",
                            "qa_score": item.get("qa_score"),
                            "criado_em": datetime.now().isoformat(),
                            "atualizado_em": datetime.now().isoformat(),
                            "canal": "instagram_reels",
                            "funnel_stage": item.get("funnel_stage", "topo"),
                            "notas": item.get("notas", "Registrado via QA em lote — JARVIS COO"),
                        })
                        registered.append(content_id)

            # Fase 2: Aplicar threshold em todos os conteúdos válidos
            for c in contents:
                if content_type != "all" and c.get("tipo") != content_type:
                    continue
                if c.get("status") == "excluido":
                    continue
                score = c.get("qa_score")
                if score is None:
                    skipped.append(c["id"])
                    continue
                if score >= threshold:
                    c["status"] = "aprovado"
                    approved.append(c["id"])
                else:
                    c["status"] = "reprovado"
                    rejected.append(c["id"])
                c["atualizado_em"] = datetime.now().isoformat()

            # Fase 3: Recalcular qa_stats completos (não incremental — evita acúmulo)
            all_scores = [
                c["qa_score"] for c in contents
                if c.get("qa_score") is not None and c.get("status") != "excluido"
            ]
            qa_stats = state.setdefault("qa_stats", {})
            qa_stats["aprovados"] = len([c for c in contents if c.get("status") == "aprovado"])
            qa_stats["reprovados"] = len([c for c in contents if c.get("status") == "reprovado"])
            qa_stats["score_medio"] = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0

        _update_state(update)

        processed = len(approved) + len(rejected)
        if processed == 0 and not registered:
            return {
                "status": "warning",
                "message": (
                    f"Nenhum conteúdo com qa_score definido encontrado para avaliação. "
                    f"{len(skipped)} item(s) ignorado(s) por score nulo. "
                    f"Use o comando de QA descritivo (ex: 'revise a qualidade de 2 vídeos e 3 carrosséis') "
                    f"para que o JARVIS avalie e registre os scores automaticamente."
                ),
                "approved": approved,
                "rejected": rejected,
                "skipped": skipped,
                "registered": registered,
            }

        return {
            "status": "success",
            "message": (
                f"QA em lote concluído: "
                f"{len(registered)} registrado(s) no estado, "
                f"{len(approved)} aprovado(s), "
                f"{len(rejected)} reprovado(s), "
                f"{len(skipped)} sem score."
            ),
            "approved": approved,
            "rejected": rejected,
            "skipped": skipped,
            "registered": registered,
        }

    # ── ARCHIVE BELOW THRESHOLD (SENSÍVEL) ───────────────────────────────────

    def archive_below_threshold(self, threshold: int, content_type: str = "all") -> dict:
        """Arquiva conteúdos com qa_score abaixo do threshold."""
        archived = []

        def update(state):
            for c in state.get("contents", []):
                if content_type != "all" and c.get("tipo") != content_type:
                    continue
                score = c.get("qa_score")
                if score is not None and score < threshold:
                    c["status"] = "arquivado"
                    c["archived_reason"] = (
                        f"QA score {score} abaixo do threshold {threshold} (CEO via JARVIS COO)"
                    )
                    c["atualizado_em"] = datetime.now().isoformat()
                    archived.append(c["id"])

            qa_stats = state.setdefault("qa_stats", {})
            qa_stats["reprovados"] = qa_stats.get("reprovados", 0) + len(archived)

        _update_state(update)
        return {
            "status": "success",
            "message": f"{len(archived)} conteúdo(s) arquivado(s) por QA abaixo de {threshold}.",
            "archived": archived,
        }

    # ── DELETE REJECTED ───────────────────────────────────────────────────────

    def delete_rejected(self, content_ids: list = None) -> dict:
        """
        Marca como 'excluido' todos os conteúdos com status 'reprovado'.

        Se content_ids fornecido: exclui apenas os IDs especificados (se estiverem reprovados).
        Se nenhum reprovado encontrado: retorna mensagem clara com sugestão de próximo passo.
        """
        deleted = []

        def update(state):
            contents = state.get("contents", [])
            targets = (
                [c for c in contents if c.get("id") in content_ids]
                if content_ids
                else [c for c in contents if c.get("status") == "reprovado"]
            )
            for c in targets:
                if c.get("status") == "reprovado":
                    c["status"] = "excluido"
                    c["excluido_em"] = datetime.now().isoformat()
                    deleted.append(c["id"])

            # Recalcular qa_stats após exclusão
            qa_stats = state.setdefault("qa_stats", {})
            all_scores = [
                c["qa_score"] for c in contents
                if c.get("qa_score") is not None and c.get("status") != "excluido"
            ]
            qa_stats["reprovados"] = len([c for c in contents if c.get("status") == "reprovado"])
            qa_stats["aprovados"] = len([c for c in contents if c.get("status") == "aprovado"])
            qa_stats["score_medio"] = round(sum(all_scores) / len(all_scores), 1) if all_scores else 0

        _update_state(update)

        if not deleted:
            return {
                "status": "warning",
                "message": (
                    "Não há conteúdos com status 'reprovado' registrados no estado. "
                    "Execute o QA em lote primeiro (ex: 'revise a qualidade dos vídeos e carrosséis') "
                    "para que os conteúdos sejam avaliados e marcados como reprovados. "
                    "Verifique se os resultados aparecem no dashboard antes de prosseguir."
                ),
                "deleted": [],
            }

        return {
            "status": "success",
            "message": f"{len(deleted)} conteúdo(s) excluído(s) do pipeline: {', '.join(deleted)}.",
            "deleted": deleted,
        }

    # ── UPDATE GOALS ──────────────────────────────────────────────────────────

    def update_goals(self, period: str, metric: str, value: int) -> dict:
        """Atualiza meta diária ou semanal."""
        period_key = "daily" if period in ("daily", "diario", "diária") else "weekly"

        goals = _read_json(GOALS_CONFIG_PATH, {"daily": {}, "weekly": {}, "history": []})
        old_value = goals.get(period_key, {}).get(metric)
        goals.setdefault(period_key, {})[metric] = value
        goals.setdefault("history", []).append({
            "timestamp": datetime.now().isoformat(),
            "period": period_key,
            "metric": metric,
            "old_value": old_value,
            "new_value": value,
            "by": "JARVIS COO",
        })
        goals["_updated_at"] = datetime.now().isoformat()
        goals["_updated_by"] = "JARVIS COO"
        _write_json(GOALS_CONFIG_PATH, goals)
        return {
            "status": "success",
            "message": f"Meta {period_key}.{metric} atualizada: {old_value} → {value}.",
            "goals": goals.get(period_key, {}),
        }

    def update_goals_bulk(self, goals: dict) -> dict:
        """
        Atualiza múltiplas metas de uma vez. Suporta schema V2.

        Parâmetros:
            goals: dict com chaves opcionais "daily", "weekly", "_schema_version".
                   Valores de "daily"/"weekly" são merged com as metas existentes.

        Exemplo (política V2):
            update_goals_bulk({
                "_schema_version": "v2",
                "daily": {"stories": {"min": 5, "max": 10}, "publicacoes_posts": 3},
                "weekly": {"conteudos": 30}
            })
        """
        existing = _read_json(GOALS_CONFIG_PATH, {"daily": {}, "weekly": {}, "history": []})
        now = datetime.now().isoformat()
        old_snapshot = {k: v for k, v in existing.items() if k in ("daily", "weekly")}

        for period_key in ("daily", "weekly"):
            if period_key in goals:
                existing.setdefault(period_key, {}).update(goals[period_key])

        if "_schema_version" in goals:
            existing["_schema_version"] = goals["_schema_version"]

        existing.setdefault("history", []).append({
            "timestamp": now,
            "action": "bulk_update",
            "previous": old_snapshot,
            "applied": {k: v for k, v in goals.items() if k in ("daily", "weekly", "_schema_version")},
            "by": "JARVIS COO",
        })
        existing["_updated_at"] = now
        existing["_updated_by"] = "JARVIS COO"

        ok = _write_json(GOALS_CONFIG_PATH, existing)
        if not ok:
            return {
                "status": "error",
                "message": (
                    "Falha ao gravar goals_config.json — verifique permissões/caminho. "
                    "Rodrigo, rode `python -m dashboard.test_state_persistence` para diagnóstico."
                ),
            }

        if not _verify_write(GOALS_CONFIG_PATH, "_updated_at", now):
            return {
                "status": "error",
                "message": (
                    "Verificação pós-escrita falhou em goals_config.json — arquivo não persistido. "
                    "Rodrigo, rode `python -m dashboard.test_state_persistence` para diagnóstico."
                ),
            }

        schema_ver = existing.get("_schema_version", "v1")
        return {
            "status": "success",
            "message": (
                f"Metas atualizadas em bulk com sucesso. "
                f"Schema: {schema_ver}. "
                f"Daily: {existing.get('daily', {})}. "
                f"Weekly: {existing.get('weekly', {})}."
            ),
            "goals": existing,
        }

    def reset_daily_state(self, date: str = None) -> dict:
        """
        Reseta os contadores diários de state.json para uma nova data.

        Parâmetros:
            date: data no formato YYYY-MM-DD (default: hoje)
        """
        target_date = date or datetime.now().strftime("%Y-%m-%d")

        def update(state):
            hoje = state.setdefault("summary", {}).setdefault("hoje", {})
            hoje["data"] = target_date
            hoje["planejados"] = 0
            hoje["roteirizados"] = 0
            hoje["enviados_jarvis"] = 0
            hoje["videos_prontos"] = 0
            hoje["publicados"] = 0

        try:
            _update_state(update)
        except IOError as e:
            return {
                "status": "error",
                "message": (
                    f"Falha ao gravar state.json: {e}. "
                    "Rodrigo, rode `python -m dashboard.test_state_persistence` para diagnóstico."
                ),
            }

        return {
            "status": "success",
            "message": f"Estado diário resetado para {target_date}. Todos os contadores zerados.",
            "date": target_date,
        }

    # ── CREATE WORKFLOW ───────────────────────────────────────────────────────

    def create_workflow(self, name: str, purpose: str, phases: list = None) -> dict:
        """Cria um novo arquivo de workflow YAML."""
        safe_name = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")
        workflow_path = (
            BASE_DIR / ".aiox-core" / "development" / "workflows" / f"{safe_name}.yaml"
        )

        if workflow_path.exists():
            return {
                "status": "error",
                "message": f"Workflow '{safe_name}.yaml' já existe. Use edit_workflow para modificar.",
            }

        phases_yaml = ""
        if phases:
            for i, phase in enumerate(phases, 1):
                phases_yaml += (
                    f"\n  - id: phase-{i}\n"
                    f"    name: \"{phase}\"\n"
                    f"    agent: \"@dev\"\n"
                    f"    tasks: []\n"
                    f"    gates: []"
                )
        else:
            phases_yaml = (
                "\n  - id: phase-1\n"
                "    name: \"Execução\"\n"
                "    agent: \"@dev\"\n"
                "    tasks: []\n"
                "    gates: []"
            )

        content = (
            f"# Workflow: {name}\n"
            f"# Criado por: JARVIS COO em {datetime.now().strftime('%Y-%m-%d')}\n"
            f"# Propósito: {purpose}\n\n"
            f"name: \"{safe_name}\"\n"
            f"description: \"{purpose}\"\n"
            f"version: \"1.0.0\"\n"
            f"created_by: \"JARVIS COO\"\n"
            f"created_at: \"{datetime.now().isoformat()}\"\n\n"
            f"phases:{phases_yaml}\n\n"
            f"error_handling:\n"
            f"  on_failure: \"stop\"\n"
            f"  notify: true\n"
        )
        workflow_path.parent.mkdir(parents=True, exist_ok=True)
        workflow_path.write_text(content, encoding="utf-8")
        return {
            "status": "success",
            "message": f"Workflow '{safe_name}.yaml' criado com sucesso.",
            "path": str(workflow_path),
        }

    # ── EDIT WORKFLOW ─────────────────────────────────────────────────────────

    def edit_workflow(self, name: str, change: str) -> dict:
        """Adiciona uma nota de mudança ao workflow (edição estruturada requer spec detalhada)."""
        safe_name = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")
        workflow_path = (
            BASE_DIR / ".aiox-core" / "development" / "workflows" / f"{safe_name}.yaml"
        )

        if not workflow_path.exists():
            alt_path = (
                BASE_DIR / ".aiox-core" / "development" / "workflows" / f"{name}.yaml"
            )
            if alt_path.exists():
                workflow_path = alt_path
            else:
                return {"status": "error", "message": f"Workflow '{name}.yaml' não encontrado."}

        content = workflow_path.read_text(encoding="utf-8")
        change_note = (
            f"\n# MUDANÇA ({datetime.now().strftime('%Y-%m-%d %H:%M')}): {change}\n"
            f"# Autorizado pelo CEO via JARVIS COO\n"
        )
        workflow_path.write_text(content + change_note, encoding="utf-8")
        return {
            "status": "success",
            "message": f"Workflow '{name}.yaml' atualizado com nota de mudança.",
            "change": change,
            "path": str(workflow_path),
        }

    # ── CREATE TEMPLATE ───────────────────────────────────────────────────────

    def create_template(self, name: str, purpose: str, fields: list = None) -> dict:
        """Cria um novo template markdown."""
        safe_name = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")
        template_path = (
            BASE_DIR / ".aiox-core" / "development" / "templates" / f"{safe_name}.md"
        )

        if template_path.exists():
            return {"status": "error", "message": f"Template '{safe_name}.md' já existe."}

        fields_section = ""
        if fields:
            fields_section = "\n## Campos\n" + "\n".join(
                f"- **{{{{{f}}}}}**: _descrever_" for f in fields
            )

        content = (
            f"# Template: {name}\n"
            f"> Criado por: JARVIS COO em {datetime.now().strftime('%Y-%m-%d')}\n"
            f"> Propósito: {purpose}\n\n"
            f"## Descrição\n"
            f"{purpose}\n"
            f"{fields_section}\n\n"
            f"## Conteúdo\n\n"
            f"<!-- Use {{campo}} para variáveis dinâmicas -->\n\n"
            f"---\n"
            f"_Gerado por JARVIS COO | HerbCitrum_\n"
        )
        template_path.parent.mkdir(parents=True, exist_ok=True)
        template_path.write_text(content, encoding="utf-8")
        return {
            "status": "success",
            "message": f"Template '{safe_name}.md' criado.",
            "path": str(template_path),
        }

    # ── CONFIGURE NOTIFICATION ────────────────────────────────────────────────

    def configure_notification(self, channel: str, event: str, enabled: bool = True) -> dict:
        """Registra configuração de notificação no outbox."""
        outbox = _read_json(OUTBOX_PATH, {"pending": [], "sent": [], "failed": []})
        config_entry = {
            "type": "channel_config",
            "channel": channel,
            "event": event,
            "enabled": enabled,
            "configured_at": datetime.now().isoformat(),
            "configured_by": "JARVIS COO",
        }
        outbox.setdefault("config", []).append(config_entry)
        _write_json(OUTBOX_PATH, outbox)
        status_txt = "ativada" if enabled else "desativada"
        return {
            "status": "success",
            "message": f"Notificação via {channel} para '{event}' {status_txt}.",
        }

    # ── TRIGGER JARVIS OS RUN ─────────────────────────────────────────────────

    def trigger_jarvis_os_run(self, content_id: str = None) -> dict:
        """Tenta disparar o pipeline jarvis-os copiando briefings."""
        import shutil

        jarvis_os_dir = BASE_DIR.parent / "jarvis-os" / "squads" / "squad1_content" / "data"
        inputs_dir = INTEGRATIONS_DIR

        if not inputs_dir.exists():
            return {
                "status": "error",
                "message": "Diretório integrations/jarvis-os/inputs/ não encontrado.",
            }

        copied = []
        errors = []

        if content_id:
            src = inputs_dir / content_id / "briefing.txt"
            if src.exists() and jarvis_os_dir.exists():
                dest = jarvis_os_dir / "briefing.txt"
                shutil.copy2(str(src), str(dest))
                copied.append(content_id)
            else:
                errors.append(
                    f"Briefing para '{content_id}' não encontrado ou jarvis-os indisponível"
                )
        else:
            for item in sorted(inputs_dir.iterdir()):
                if item.is_dir():
                    src = item / "briefing.txt"
                    if src.exists():
                        if jarvis_os_dir.exists():
                            dest = jarvis_os_dir / "briefing.txt"
                            shutil.copy2(str(src), str(dest))
                            copied.append(item.name)
                            break
                        else:
                            errors.append(
                                f"Diretório jarvis-os não acessível: {jarvis_os_dir}"
                            )
                            break

        if not copied and not errors:
            return {"status": "warning", "message": "Nenhum briefing disponível para disparar."}

        if errors:
            return {
                "status": "warning",
                "message": f"Erros ao copiar: {'; '.join(errors)}. Copiados: {copied}",
            }

        return {
            "status": "success",
            "message": (
                f"Briefing de '{copied[0] if copied else '?'}' copiado para jarvis-os. "
                f"Execute 'python coo_jarvis.py' manualmente no diretório jarvis-os para iniciar a produção."
            ),
            "copied": copied,
            "jarvis_os_dir": str(jarvis_os_dir),
        }

    # ── AUDIT ─────────────────────────────────────────────────────────────────

    def get_audit_log(self, limit: int = 20) -> list:
        """Retorna as últimas entradas do log de auditoria."""
        if not COMMAND_LOG_PATH.exists():
            return []
        lines = COMMAND_LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
        entries = []
        for line in lines[-limit:]:
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
        return list(reversed(entries))  # mais recente primeiro

    # ── HELPERS ───────────────────────────────────────────────────────────────

    def _generate_briefing(self, content: dict) -> str:
        return (
            f"BRIEFING JARVIS OS — {content['id']}\n"
            f"{'=' * 50}\n"
            f"Dor foco: {content.get('dor_foco', '?')}\n"
            f"Tipo: {content.get('tipo', 'video')}\n"
            f"Canal: {content.get('canal', 'instagram_reels')}\n"
            f"Estágio funil: {content.get('funnel_stage', 'topo')}\n"
            f"QA score: {content.get('qa_score', 'pendente')}/100\n\n"
            f"Persona: Claudinha (mulher 35-52, classe C/D, rotina puxada)\n"
            f"Produto: HerbCitrum — suplemento herbal, 1 cápsula/dia\n"
            f"Link vendas: https://pagamentonaentrega.replit.app/\n\n"
            f"Notas: {content.get('notas', '')}\n\n"
            f"Gerado por: JARVIS COO\n"
            f"Timestamp: {datetime.now().isoformat()}\n"
        )

    def _queue_notification(self, evento: str, content_id: str, dados: dict):
        outbox = _read_json(OUTBOX_PATH, {"pending": [], "sent": [], "failed": []})
        outbox.setdefault("pending", []).append({
            "id": str(uuid.uuid4())[:8],
            "evento": evento,
            "content_id": content_id,
            "dados": dados,
            "timestamp": datetime.now().isoformat(),
            "canais": ["outbox"],
        })
        _write_json(OUTBOX_PATH, outbox)


# ── INTENT DETECTOR ───────────────────────────────────────────────────────────

class IntentDetector:
    """
    Detecta intenções de comando em mensagens em português do CEO.

    Padrões suportados:
      - produz/cria N conteúdo(s) sobre X
      - produz N sobre X e M sobre Y  (multi-lote)
      - roda um teste focado em X
      - faz handoff / envia para jarvis
      - endurece/aumenta o QA mínimo para N
      - aumenta o peso de STAGE para N%
      - reorganiza o calendário com ênfase em STAGE
      - marca qualquer conteúdo com X como red flag
      - publica hoje/todos os aprovados no PLATFORM
      - move conteúdo X para STAGE
      - roda qa em lote / batch qa
      - arquiva conteúdos abaixo de QA N
      - atualiza meta diária/semanal de METRIC para VALUE
      - cria workflow para PROPÓSITO
      - edita workflow NOME
      - dispara jarvis-os / roda pipeline de vídeo
      - confirmo / pode aplicar (confirmação)
    """

    CONFIRMATION_PATTERNS = [
        r"confirmo[,\s!]?",
        r"pode aplicar",
        r"\bsim\b[,\s!]?",
        r"\bok\b[,\s!]?",
        r"confirmado",
        r"vai em frente",
        r"confirmo,?\s+jarvis",
        r"pode\s+executar",
    ]

    def is_confirmation(self, message: str) -> bool:
        msg = message.lower().strip()
        return any(re.search(p, msg) for p in self.CONFIRMATION_PATTERNS)

    def detect(self, message: str) -> Optional[dict]:
        msg = message.lower().strip()
        # Remove "jarvis," do início
        msg = re.sub(r"^jarvis\s*[,!]*\s*", "", msg)

        # ── MULTI-LOTE: "produz X sobre Y e Z sobre W" ──────────────────────
        m = re.search(
            r"produz\w*\s+(\d+)\s*(?:conteúdo\w*)?\s+(?:sobre|de|focado\s+em)\s+"
            r"(.+?)\s+e\s+(\d+)\s*(?:conteúdo\w*)?\s+(?:sobre|de|focado\s+em)\s+(.+)",
            msg,
        )
        if m:
            batches = [
                {"dor": m.group(2).strip(), "quantity": int(m.group(1))},
                {"dor": m.group(4).strip(), "quantity": int(m.group(3))},
            ]
            return {"action": "produce_content_multi", "params": {"batches": batches}}

        # ── PRODUCE CONTENT: "produz N conteúdos sobre X" ───────────────────
        m = re.search(
            r"produz\w*\s+(\d+)\s+conteúdo\w*\s+(?:sobre|de|focado\s+em)\s+(.+?)(?:\.|$)",
            msg,
        )
        if m:
            return {
                "action": "produce_content",
                "params": {"dor": m.group(2).strip(), "quantity": int(m.group(1))},
            }

        # ── PRODUCE CONTENT sem número: "produz conteúdo sobre X" ───────────
        m = re.search(
            r"produz\w*\s+(?:um\s+)?conteúdo\w*\s+(?:sobre|de|focado\s+em)\s+(.+?)(?:\.|$)",
            msg,
        )
        if m:
            return {
                "action": "produce_content",
                "params": {"dor": m.group(1).strip(), "quantity": 1},
            }

        # ── TESTE: "roda um teste focado em X" ──────────────────────────────
        m = re.search(
            r"roda\w*\s+(?:um\s+)?teste\s+(?:focado\s+em|de|sobre)\s+(.+?)(?:\.|$)",
            msg,
        )
        if m:
            return {
                "action": "produce_content",
                "params": {
                    "dor": m.group(1).strip(),
                    "quantity": 1,
                    "content_type": "teste",
                },
            }

        # ── CRIA: "cria N conteúdos de/sobre X" ─────────────────────────────
        m = re.search(
            r"cria\s+(\d+)?\s*conteúdo\w*\s+(?:de|sobre)\s+(.+?)(?:\.|$)", msg
        )
        if m:
            return {
                "action": "produce_content",
                "params": {
                    "dor": m.group(2).strip(),
                    "quantity": int(m.group(1)) if m.group(1) else 1,
                },
            }

        # ── HANDOFF ──────────────────────────────────────────────────────────
        if any(
            p in msg
            for p in [
                "faz handoff",
                "handoff para",
                "envia para o jarvis",
                "envia para jarvis",
                "manda para produção",
                "manda para o jarvis",
                "envia para produção",
                "passou em qa hoje",
                "já passou em qa",
            ]
        ):
            return {
                "action": "handoff_to_jarvis_os",
                "params": {"filter_type": "approved_today"},
            }

        # ── QA THRESHOLD ─────────────────────────────────────────────────────
        m = re.search(
            r"(?:endurece|aumenta|define|ajusta|sobe|coloca)\s+"
            r"(?:o\s+)?qa\w*[^0-9]*(\d+)",
            msg,
        )
        if not m:
            m = re.search(r"qa\s+mínimo[^0-9]*(\d+)", msg)
        if not m:
            m = re.search(r"mínimo\s+(\d+)\s+(?:no|em|para)\s+.*qa", msg)
        if m:
            score = int(m.group(1))
            content_type = "all"
            if "oferta leve" in msg:
                content_type = "oferta_leve"
            elif "oferta" in msg:
                content_type = "oferta"
            elif "teste" in msg:
                content_type = "teste"
            return {
                "action": "update_qa_threshold",
                "params": {"score": score, "content_type": content_type},
            }

        # ── FUNNEL MIX ───────────────────────────────────────────────────────
        m = re.search(
            r"(?:aumenta|reduz|coloca|define|ajusta)\s+"
            r"(?:o\s+)?(?:peso|mix|foco|participação)\s+(?:de\s+)?"
            r"(topo|meio|fundo)\s+(?:de\s+funil\s+)?(?:para\s+)?(\d+)\s*%",
            msg,
        )
        if m:
            timeframe = "semana"
            if "duas semanas" in msg or "2 semanas" in msg:
                timeframe = "próximas 2 semanas"
            elif "mês" in msg or "mes" in msg:
                timeframe = "mês"
            return {
                "action": "update_funnel_mix",
                "params": {
                    "stage": m.group(1),
                    "percentage": int(m.group(2)),
                    "timeframe": timeframe,
                },
            }

        # ── REORGANIZE CALENDAR ──────────────────────────────────────────────
        m = re.search(
            r"reorganiza\w*\s+(?:o\s+)?calendário.*?(?:ênfase|enfase|foco)\s+em\s+"
            r"(topo|meio|fundo)",
            msg,
        )
        if m:
            timeframe = "semana"
            if "próxima" in msg or "proxima" in msg:
                timeframe = "próxima semana"
            elif "duas semanas" in msg:
                timeframe = "próximas 2 semanas"
            return {
                "action": "reorganize_calendar",
                "params": {"emphasis": m.group(1), "timeframe": timeframe},
            }

        # ── RED FLAG ─────────────────────────────────────────────────────────
        if re.search(r"red\s*flag|flag\s+automática|apelo.*agressiv|agressiv.*como\s+flag", msg):
            pattern = "apelo muito agressivo"
            m2 = re.search(r"(?:conteúdo|apelo)\s+com\s+(.+?)\s+(?:como\s+)?(?:red\s+)?flag", msg)
            if m2:
                pattern = m2.group(1).strip()
            return {
                "action": "mark_red_flag_rule",
                "params": {"pattern": pattern, "reason": "Definido pelo CEO via JARVIS COO"},
            }

        # ── PUBLISH (SENSÍVEL) ───────────────────────────────────────────────
        m = re.search(
            r"publica\w*\s+(?:hoje\s+)?(?:todos\s+)?(?:os\s+)?(?:conteúdos?\s+)?(?:aprovados?\s+)?"
            r"(?:no|em|na)\s+(instagram|tiktok|youtube|whatsapp)",
            msg,
        )
        if m:
            platform = m.group(1)
            return {
                "action": "publish_content",
                "params": {"platform": platform},
            }

        # ── MOVE CONTENT STAGE ───────────────────────────────────────────────
        m = re.search(
            r"(?:move|muda|passa|coloca)\s+(?:o\s+)?(?:conteúdo\s+)?(hm-\S+)\s+"
            r"(?:para|pro)\s+(planejado|roteirizado|aprovado|enviado_jarvis|video_pronto|publicado|arquivado|reprovado)",
            msg,
        )
        if m:
            return {
                "action": "move_content_stage",
                "params": {"content_id": m.group(1), "to_stage": m.group(2)},
            }

        # ── DELETE REJECTED ──────────────────────────────────────────────────
        m = re.search(
            r"(?:exclu[íi]\w*|remove\w*|apaga\w*|deleta\w*)\s+"
            r"(?:os?\s+)?(?:conteúdos?\s+)?reprovados?",
            msg,
        )
        if m:
            cids_m = re.findall(r"\b([VC]-\d{8}-\d{3})\b", msg)
            params = {"content_ids": cids_m} if cids_m else {}
            return {"action": "delete_rejected", "params": params}

        # ── BATCH QA ─────────────────────────────────────────────────────────
        m = re.search(r"roda\s+qa\s+em\s+lote|batch\s+qa|qa\s+em\s+todos", msg)
        if m:
            threshold = 75
            t = re.search(r"(?:threshold|mínimo|minimo)\s+(\d+)", msg)
            if t:
                threshold = int(t.group(1))
            return {"action": "batch_qa_run", "params": {"threshold": threshold}}

        # ── ARCHIVE BELOW THRESHOLD ───────────────────────────────────────────
        m = re.search(
            r"arquiva\w*\s+(?:os?\s+)?(?:conteúdos?\s+)?(?:que\s+ficam?\s+)?abaixo\s+(?:de\s+)?(?:qa\s+)?(\d+)",
            msg,
        )
        if not m:
            m = re.search(r"remove\w*\s+(?:conteúdos?\s+)?abaixo\s+de\s+(?:qa\s+)?(\d+)", msg)
        if m:
            return {
                "action": "archive_below_threshold",
                "params": {"threshold": int(m.group(1))},
            }

        # ── UPDATE GOALS ──────────────────────────────────────────────────────
        m = re.search(
            r"(?:atualiza|define|muda|coloca)\s+(?:a\s+)?meta\s+"
            r"(?:de\s+)?(diária|semanal|daily|weekly)?\s*"
            r"(?:de\s+)?(\w+)\s+(?:para\s+)?(\d+)",
            msg,
        )
        if m:
            period = "daily"
            if m.group(1) in ("semanal", "weekly") or "semanal" in msg or "weekly" in msg:
                period = "weekly"
            return {
                "action": "update_goals",
                "params": {
                    "period": period,
                    "metric": m.group(2),
                    "value": int(m.group(3)),
                },
            }

        # ── UPDATE GOALS BULK (V2) ────────────────────────────────────────────
        if re.search(
            r"(?:aplica|define|reescreve?|reseta?)\s+(?:as?\s+)?metas?\s+[Vv]2"
            r"|metas?\s+(?:em\s+)?bulk"
            r"|política\s+[Vv]2",
            msg,
        ):
            return {
                "action": "update_goals_bulk",
                "params": {
                    "goals": {
                        "_schema_version": "v2",
                        "daily": {
                            "stories": {"min": 5, "max": 10},
                            "publicacoes_posts": 3,
                            "conteudos": 5,
                            "videos": 2,
                            "publicacoes": 1,
                            "handoffs": 2,
                        },
                        "weekly": {
                            "conteudos": 30,
                            "videos": 10,
                            "publicacoes": 7,
                            "handoffs": 10,
                        },
                    }
                },
            }

        # ── RESET DAILY STATE ─────────────────────────────────────────────────
        if re.search(
            r"(?:reseta?|reinicia?|limpa?)\s+(?:o\s+)?(?:estado|state|contadores?)\s+(?:diári\w*|de\s+hoje)"
            r"|(?:zera?|reinicia?)\s+(?:os?\s+)?contadores?\s+(?:de\s+)?hoje",
            msg,
        ):
            date_m = re.search(r"(\d{4}-\d{2}-\d{2})", msg)
            params = {"date": date_m.group(1)} if date_m else {}
            return {"action": "reset_daily_state", "params": params}

        # ── CREATE WORKFLOW ───────────────────────────────────────────────────
        m = re.search(
            r"cria\s+(?:um\s+)?(?:novo\s+)?workflow\s+(?:para\s+|de\s+|chamado\s+)?(.+?)(?:\s+e\s+ativa|\.|$)",
            msg,
        )
        if m:
            purpose = m.group(1).strip()
            name = re.sub(r"[^a-z0-9 ]", "", purpose.lower()).replace(" ", "-")[:30]
            return {
                "action": "create_workflow",
                "params": {"name": name, "purpose": purpose},
            }

        # ── EDIT WORKFLOW ─────────────────────────────────────────────────────
        m = re.search(
            r"(?:reorganiza|edita|modifica|ajusta)\s+(?:o\s+)?workflow\s+(?:de\s+)?(.+?)(?:\s+para|\s+e|\.|$)",
            msg,
        )
        if m:
            wf_name = m.group(1).strip()
            change_m = re.search(r"(?:para|e)\s+(.+?)(?:\.|$)", msg)
            change = change_m.group(1).strip() if change_m else "otimização solicitada pelo CEO"
            return {
                "action": "edit_workflow",
                "params": {"name": wf_name, "change": change},
            }

        # ── TRIGGER JARVIS OS ─────────────────────────────────────────────────
        m = re.search(
            r"dispara?\s+(?:o\s+)?jarvis[\s-]os|roda\s+(?:o\s+)?pipeline\s+de\s+vídeo|aciona\s+produção",
            msg,
        )
        if m:
            cid_m = re.search(r"(hm-\S+)", msg)
            params = {"content_id": cid_m.group(1)} if cid_m else {}
            return {"action": "trigger_jarvis_os_run", "params": params}

        return None  # Nenhuma intenção de ação detectada


# ── SINGLETONS ─────────────────────────────────────────────────────────────────

executor = CommandExecutor()
policy   = PolicyLayer()
detector = IntentDetector()


# ── MAIN ENTRYPOINTS ───────────────────────────────────────────────────────────

def detect_intent(message: str) -> Optional[dict]:
    """
    Detecta intenção de mutação em uma mensagem.

    Retorna dict com {action, params} se detectado, None caso contrário.
    Não executa nada — apenas detecção.
    """
    return detector.detect(message)


def execute_action(
    action: str,
    params: dict,
    original_order: str = "",
    plan_id: str = "",
    plan_summary: str = "",
    plan_type: str = "",
    sensitivity: str = "normal",
) -> dict:
    """
    Executa uma ação confirmada pelo CEO e registra no audit log.

    Fluxo:
        1. Tenta chamar o método correspondente no CommandExecutor
        2. Registra no AuditLogger com todos os metadados do plano
        3. Retorna resultado

    Retorna dict com {status, message, ...} — nunca lança exceção.
    """
    try:
        fn = getattr(executor, action, None)
        if fn is None:
            result = {"status": "error", "message": f"Ação '{action}' não implementada."}
        else:
            result = fn(**params)
    except Exception as e:
        result = {"status": "error", "message": f"Erro ao executar '{action}': {e}"}
        log.error(f"Erro executor {action}: {e}", exc_info=True)

    AuditLogger.log(
        intent=action,
        params=params,
        result=result,
        original_order=original_order,
        plan_id=plan_id,
        plan_summary=plan_summary,
        plan_type=plan_type,
        sensitivity=sensitivity,
    )

    return result
