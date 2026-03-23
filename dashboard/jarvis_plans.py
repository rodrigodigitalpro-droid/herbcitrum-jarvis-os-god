"""
dashboard/jarvis_plans.py — JARVIS COO Plan Layer
=================================================

Gera Planos de Ação estruturados antes de qualquer execução de mutação.
Todo comando que cause mudança passa por esta camada ANTES de executar.

Fluxo:
    detect_intent(message) → intent + params
        ↓
    PlanGenerator.generate(action, params, original_order)
        ↓
    ActionPlan (id, titulo, steps, risks, files, sensitivity)
        ↓
    [Apresentar ao CEO via chat]
        ↓
    [CEO confirma → execute_action()]
"""

import uuid
from datetime import datetime
from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class ActionPlan:
    id: str
    created_at: str
    action: str                   # comando que será executado
    type: str                     # "config" | "workflow" | "dados" | "publicacao" | "estrutura" | "script"
    titulo: str
    descricao: str
    impacted_files: List[str]
    steps: List[str]
    risks: List[str]
    sensitivity: str              # "normal" | "alta_sensibilidade"
    params: dict
    original_order: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at,
            "action": self.action,
            "type": self.type,
            "titulo": self.titulo,
            "descricao": self.descricao,
            "impacted_files": self.impacted_files,
            "steps": self.steps,
            "risks": self.risks,
            "sensitivity": self.sensitivity,
            "params": self.params,
            "original_order": self.original_order,
        }

    def to_chat_summary(self) -> str:
        """Formata o plano para apresentação no chat (Gemini vai embelezar)."""
        sensitive_tag = " | ALTA SENSIBILIDADE" if self.sensitivity == "alta_sensibilidade" else ""
        files_txt = "\n".join(f"  - {f}" for f in self.impacted_files)
        steps_txt = "\n".join(f"  {i+1}. {s}" for i, s in enumerate(self.steps))
        risks_txt = "\n".join(f"  - {r}" for r in self.risks) if self.risks else "  Nenhum risco identificado."

        return (
            f"PLANO [{self.id}]{sensitive_tag}\n"
            f"Tipo: {self.type} | Título: {self.titulo}\n\n"
            f"Descrição:\n  {self.descricao}\n\n"
            f"Arquivos/recursos impactados:\n{files_txt}\n\n"
            f"Passos:\n{steps_txt}\n\n"
            f"Riscos:\n{risks_txt}\n\n"
            f">>> Aguardando confirmação do CEO. Responda 'Confirmo, Jarvis' para executar."
        )


class PlanStore:
    """Armazena plano pendente de confirmação (em memória, por sessão WebSocket)."""

    def __init__(self):
        self._plan: Optional[ActionPlan] = None

    def set(self, plan: ActionPlan):
        self._plan = plan

    def get(self) -> Optional[ActionPlan]:
        return self._plan

    def clear(self):
        self._plan = None

    def has_pending(self) -> bool:
        return self._plan is not None


class PlanGenerator:
    """Gera ActionPlan para cada tipo de ação."""

    @staticmethod
    def generate(action: str, params: dict, original_order: str) -> ActionPlan:
        plan_id = f"plan-{uuid.uuid4().hex[:8]}"
        now = datetime.now().isoformat()

        generators = {
            "produce_content": PlanGenerator._plan_produce_content,
            "produce_content_multi": PlanGenerator._plan_produce_content_multi,
            "handoff_to_jarvis_os": PlanGenerator._plan_handoff,
            "update_qa_threshold": PlanGenerator._plan_update_qa,
            "update_funnel_mix": PlanGenerator._plan_update_funnel,
            "reorganize_calendar": PlanGenerator._plan_reorganize_calendar,
            "mark_red_flag_rule": PlanGenerator._plan_red_flag,
            "publish_content": PlanGenerator._plan_publish,
            "move_content_stage": PlanGenerator._plan_move_stage,
            "batch_qa_run": PlanGenerator._plan_batch_qa,
            "archive_below_threshold": PlanGenerator._plan_archive,
            "update_goals": PlanGenerator._plan_update_goals,
            "create_workflow": PlanGenerator._plan_create_workflow,
            "edit_workflow": PlanGenerator._plan_edit_workflow,
            "create_template": PlanGenerator._plan_create_template,
            "configure_notification": PlanGenerator._plan_configure_notification,
            "trigger_jarvis_os_run": PlanGenerator._plan_trigger_jarvis_os,
            "delete_rejected": PlanGenerator._plan_delete_rejected,
        }

        gen_fn = generators.get(action)
        plan_data = gen_fn(params) if gen_fn else PlanGenerator._plan_generic(action, params)

        return ActionPlan(
            id=plan_id,
            created_at=now,
            action=action,
            original_order=original_order,
            **plan_data,
        )

    # ── GENERATORS ──────────────────────────────────────────────────────────

    @staticmethod
    def _plan_produce_content(p: dict) -> dict:
        dor, qty, ctype = p.get("dor", "?"), p.get("quantity", 1), p.get("content_type", "video")
        return {
            "type": "dados",
            "titulo": f"Registrar {qty} conteúdo(s) — {str(dor)[:30]}",
            "descricao": f"Criar {qty} entrada(s) no pipeline com foco na dor '{dor}' (tipo: {ctype}).",
            "impacted_files": ["dashboard/state.json", "notifications/outbox.json"],
            "steps": [
                "Ler estado atual de state.json",
                f"Criar {qty} registro(s) com status 'planejado' e dor_foco='{dor}'",
                f"Incrementar planejados_hoje += {qty}",
                "Salvar state.json atualizado",
                "Enfileirar notificação CONTENT_PLANNED",
            ],
            "risks": ["IDs gerados automaticamente — não substituem itens já existentes"],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_produce_content_multi(p: dict) -> dict:
        batches = p.get("batches", [])
        total = sum(b.get("quantity", 1) for b in batches)
        descricoes = [f"{b.get('quantity', 1)}x '{b.get('dor', '?')}'" for b in batches]
        return {
            "type": "dados",
            "titulo": f"Registrar {total} conteúdos em múltiplos lotes",
            "descricao": f"Criar {total} registros: {', '.join(descricoes)}.",
            "impacted_files": ["dashboard/state.json", "notifications/outbox.json"],
            "steps": [f"Executar {len(batches)} lotes sequencialmente"]
                     + [f"Lote {i+1}: {b.get('quantity',1)}x '{b.get('dor','?')}'" for i, b in enumerate(batches)]
                     + ["Salvar state.json com todos os registros"],
            "risks": [],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_handoff(p: dict) -> dict:
        content_id = p.get("content_id")
        target = f"conteúdo {content_id}" if content_id else "todos os aprovados"
        return {
            "type": "dados",
            "titulo": f"Handoff para Jarvis OS — {target}",
            "descricao": "Mover conteúdos aprovados para a fila de produção de vídeo.",
            "impacted_files": [
                "dashboard/state.json",
                "integrations/jarvis-os/inputs/{id}/briefing.txt",
                "integrations/jarvis-os/inputs/{id}/pacote.json",
            ],
            "steps": [
                "Ler conteúdos com status 'aprovado' em state.json",
                "Para cada conteúdo: gerar briefing.txt e pacote.json",
                "Salvar packages em integrations/jarvis-os/inputs/{id}/",
                "Atualizar status → 'enviado_jarvis'",
                "Incrementar enviados_jarvis no summary.hoje",
            ],
            "risks": [
                "Pipeline jarvis-os precisará ser acionado manualmente após o handoff",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_update_qa(p: dict) -> dict:
        score, ctype = p.get("score", "?"), p.get("content_type", "all")
        return {
            "type": "config",
            "titulo": f"Atualizar QA mínimo — {ctype} → {score}/100",
            "descricao": f"Alterar threshold de QA para tipo '{ctype}' para {score}/100.",
            "impacted_files": ["dashboard/qa_config.json"],
            "steps": [
                "Ler qa_config.json atual",
                f"Atualizar thresholds['{ctype}'] = {score}",
                "Registrar timestamp e _updated_by: JARVIS COO",
                "Salvar qa_config.json",
            ],
            "risks": [
                f"Conteúdos com score abaixo de {score} serão reprovados a partir de agora",
                "@hm-qa (Ana) aplicará o novo critério nas próximas validações",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_update_funnel(p: dict) -> dict:
        stage, pct, timeframe = p.get("stage", "?"), p.get("percentage", "?"), p.get("timeframe", "semana")
        return {
            "type": "config",
            "titulo": f"Atualizar mix de funil — {stage} → {pct}%",
            "descricao": f"Redefinir meta de {stage} de funil para {pct}% ({timeframe}).",
            "impacted_files": ["dashboard/funnel_config.json"],
            "steps": [
                "Ler funnel_config.json atual",
                f"Atualizar targets.{stage} = {pct}",
                "Registrar histórico de mudança",
                "Salvar funnel_config.json",
            ],
            "risks": [
                "Verifique se a soma topo + meio + fundo = 100%",
                "Sofia (estrategista) usará essa meta no próximo planejamento",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_reorganize_calendar(p: dict) -> dict:
        emphasis, timeframe = p.get("emphasis", "topo"), p.get("timeframe", "semana")
        return {
            "type": "config",
            "titulo": f"Reorganizar calendário — ênfase em {emphasis}",
            "descricao": f"Reorientar calendário para priorizar {emphasis} de funil ({timeframe}).",
            "impacted_files": ["dashboard/funnel_config.json"],
            "steps": [
                "Ler funnel_config.json",
                f"Atualizar calendar.emphasis = '{emphasis}'",
                f"Atualizar calendar.timeframe = '{timeframe}'",
                f"Registrar instrução: 'Priorizar {emphasis} de funil em {timeframe}'",
                "Salvar funnel_config.json",
            ],
            "risks": ["Sofia lerá essa configuração no próximo planejamento de conteúdo"],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_red_flag(p: dict) -> dict:
        pattern, reason = p.get("pattern", "?"), p.get("reason", "Definido pelo CEO")
        return {
            "type": "config",
            "titulo": f"Adicionar red flag — '{pattern}'",
            "descricao": f"Criar regra automática de sinalização para '{pattern}'.",
            "impacted_files": ["dashboard/qa_config.json"],
            "steps": [
                "Ler qa_config.json",
                f"Adicionar regra: {{pattern: '{pattern}', reason: '{reason}', active: true}}",
                "Atribuir ID único à regra",
                "Salvar qa_config.json",
            ],
            "risks": [
                "Regra aplicada a TODOS os tipos de conteúdo",
                "Conteúdos existentes não serão retroativamente reavaliados",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_publish(p: dict) -> dict:
        platform = p.get("platform", "?")
        content_id = p.get("content_id")
        target = f"conteúdo {content_id}" if content_id else "todos os aprovados"
        return {
            "type": "publicacao",
            "titulo": f"Publicar em {platform} — {target}",
            "descricao": f"Marcar {target} como publicado em {platform} (modo simulado).",
            "impacted_files": ["dashboard/state.json"],
            "steps": [
                "Identificar conteúdos com status 'aprovado' ou 'enviado_jarvis'",
                f"Atualizar publicacao.{platform} = 'agendado' para cada item",
                "Atualizar status → 'publicado'",
                "Incrementar publicados_hoje",
                "Registrar no audit log com detalhes completos",
            ],
            "risks": [
                "PUBLICACAO REAL NAO IMPLEMENTADA — apenas simulação de estado",
                "Status muda para 'publicado' mas conteúdo NAO é enviado às plataformas",
                "Irreversível após confirmação",
            ],
            "sensitivity": "alta_sensibilidade",
        }

    @staticmethod
    def _plan_move_stage(p: dict) -> dict:
        content_id = p.get("content_id", "?")
        from_s, to_s = p.get("from_stage", "?"), p.get("to_stage", "?")
        return {
            "type": "dados",
            "titulo": f"Mover {content_id} → {to_s}",
            "descricao": f"Alterar status de '{from_s}' para '{to_s}'.",
            "impacted_files": ["dashboard/state.json"],
            "steps": [
                f"Localizar conteúdo '{content_id}' em state.json",
                f"Atualizar status: '{from_s}' → '{to_s}'",
                "Registrar timestamp de atualização",
                "Salvar state.json",
            ],
            "risks": [],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_batch_qa(p: dict) -> dict:
        threshold = p.get("threshold", "?")
        ctype = p.get("content_type", "all")
        items = p.get("items")
        n_items = len(items) if items else 0
        item_desc = f"{n_items} item(s) fornecidos" if items else "conteúdos já no pipeline"
        return {
            "type": "dados",
            "titulo": f"QA em lote — {ctype} | mínimo {threshold} | {item_desc}",
            "descricao": (
                f"Registrar e validar {item_desc} com qa_score < {threshold}. "
                f"Resultados persistidos em state.json."
            ),
            "impacted_files": ["dashboard/state.json"],
            "steps": [
                f"Registrar {n_items} item(s) em state.json com seus qa_scores" if items
                else "Ler todos os conteúdos com qa_score definido em state.json",
                f"Aplicar threshold: mínimo {threshold}/100",
                "Aprovados: atualizar status → 'aprovado'",
                "Reprovados: atualizar status → 'reprovado'",
                "Recalcular qa_stats (aprovados, reprovados, score_medio)",
                "Persistir state.json — resultados visíveis no dashboard",
            ],
            "risks": [
                "Conteúdos com qa_score indefinido (null) serão ignorados",
                "score_medio é recalculado a partir de todos os itens com score",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_delete_rejected(p: dict) -> dict:
        content_ids = p.get("content_ids")
        target = f"IDs: {', '.join(content_ids)}" if content_ids else "todos os reprovados"
        return {
            "type": "dados",
            "titulo": f"Excluir conteúdos reprovados — {target}",
            "descricao": (
                f"Marcar como 'excluido' os conteúdos com status 'reprovado' ({target}). "
                f"Atualiza qa_stats no dashboard."
            ),
            "impacted_files": ["dashboard/state.json"],
            "steps": [
                "Ler state.json e localizar conteúdos com status 'reprovado'",
                f"Marcar {target} como status='excluido' com timestamp",
                "Recalcular qa_stats (aprovados, reprovados, score_medio)",
                "Persistir state.json — alterações visíveis no dashboard",
            ],
            "risks": [
                "Conteúdos excluídos não retornam ao pipeline automaticamente",
                "Se não houver reprovados, a ação retorna aviso sem modificar o estado",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_archive(p: dict) -> dict:
        threshold = p.get("threshold", "?")
        ctype = p.get("content_type", "all")
        return {
            "type": "dados",
            "titulo": f"Arquivar conteúdos abaixo de QA {threshold}",
            "descricao": f"Arquivar conteúdos '{ctype}' com qa_score < {threshold}/100.",
            "impacted_files": ["dashboard/state.json"],
            "steps": [
                f"Identificar conteúdos com qa_score < {threshold}",
                "Atualizar status → 'arquivado'",
                "Registrar motivo: 'Abaixo do threshold QA definido pelo CEO'",
                "Atualizar qa_stats.reprovados",
                "Salvar state.json",
            ],
            "risks": [
                "Ação irreversível — conteúdos arquivados não voltam ao pipeline automaticamente",
                f"Threshold atual aplicado: {threshold} — verifique antes de confirmar",
            ],
            "sensitivity": "alta_sensibilidade",
        }

    @staticmethod
    def _plan_update_goals(p: dict) -> dict:
        period = p.get("period", "daily")
        metric = p.get("metric", "?")
        value = p.get("value", "?")
        return {
            "type": "config",
            "titulo": f"Atualizar meta {period} — {metric} → {value}",
            "descricao": f"Redefinir meta de '{metric}' ({period}) para {value}.",
            "impacted_files": ["dashboard/goals_config.json"],
            "steps": [
                "Ler goals_config.json atual",
                f"Atualizar {period}.{metric} = {value}",
                "Registrar histórico de mudança",
                "Salvar goals_config.json",
            ],
            "risks": ["Meta usada nos próximos relatórios de progresso do JARVIS"],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_create_workflow(p: dict) -> dict:
        name = p.get("name", "novo-workflow")
        purpose = p.get("purpose", "?")
        return {
            "type": "estrutura",
            "titulo": f"Criar workflow — {name}",
            "descricao": f"Criar novo arquivo YAML de workflow: {purpose}.",
            "impacted_files": [
                f".aiox-core/development/workflows/{name}.yaml",
            ],
            "steps": [
                f"Gerar YAML do workflow '{name}' com estrutura padrão AIOX",
                f"Definir fases: {purpose}",
                f"Salvar em .aiox-core/development/workflows/{name}.yaml",
            ],
            "risks": [
                "Novo workflow precisará ser ativado manualmente via @sm ou @pm",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_edit_workflow(p: dict) -> dict:
        name = p.get("name", "?")
        change = p.get("change", "?")
        return {
            "type": "estrutura",
            "titulo": f"Editar workflow — {name}",
            "descricao": f"Modificar workflow existente: {change}.",
            "impacted_files": [f".aiox-core/development/workflows/{name}.yaml"],
            "steps": [
                f"Ler workflow '{name}.yaml' atual",
                f"Aplicar mudança: {change}",
                "Validar YAML resultante",
                "Salvar arquivo modificado",
            ],
            "risks": [
                "Modificação afeta todos os agentes que usam esse workflow",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_create_template(p: dict) -> dict:
        name = p.get("name", "novo-template")
        purpose = p.get("purpose", "?")
        return {
            "type": "estrutura",
            "titulo": f"Criar template — {name}",
            "descricao": f"Criar novo template: {purpose}.",
            "impacted_files": [f".aiox-core/development/templates/{name}.md"],
            "steps": [
                f"Gerar template '{name}' com variáveis {{campo}}",
                "Documentar campos obrigatórios e opcionais",
                f"Salvar em .aiox-core/development/templates/{name}.md",
            ],
            "risks": [],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_configure_notification(p: dict) -> dict:
        channel = p.get("channel", "?")
        event = p.get("event", "?")
        return {
            "type": "config",
            "titulo": f"Configurar notificação — {channel} para '{event}'",
            "descricao": f"Ativar notificação via {channel} para evento '{event}'.",
            "impacted_files": ["notifications/outbox.json"],
            "steps": [
                f"Adicionar configuração de canal {channel}",
                f"Evento trigger: {event}",
                "Ativar no próximo ciclo do sender.py",
            ],
            "risks": ["Credenciais de WhatsApp/Telegram precisam estar em .env"],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_trigger_jarvis_os(p: dict) -> dict:
        content_id = p.get("content_id")
        target = f"conteúdo {content_id}" if content_id else "próximo da fila"
        return {
            "type": "script",
            "titulo": f"Disparar Jarvis OS — {target}",
            "descricao": "Acionar pipeline de produção de vídeo no jarvis-os.",
            "impacted_files": [
                "integrations/jarvis-os/inputs/",
                "../jarvis-os/squads/squad1_content/data/briefing.txt",
            ],
            "steps": [
                "Verificar se briefing existe em integrations/jarvis-os/inputs/",
                "Copiar briefing para ../jarvis-os/squads/squad1_content/data/",
                "Executar: python coo_jarvis.py no diretório jarvis-os",
                "Registrar resultado no audit",
            ],
            "risks": [
                "Requer que o diretório jarvis-os exista e esteja configurado",
                "Execução pode demorar vários minutos",
            ],
            "sensitivity": "normal",
        }

    @staticmethod
    def _plan_generic(action: str, params: dict) -> dict:
        return {
            "type": "config",
            "titulo": f"Executar: {action}",
            "descricao": f"Ação com parâmetros: {params}",
            "impacted_files": ["dashboard/state.json"],
            "steps": [f"Executar '{action}' com params: {params}"],
            "risks": ["Ação não mapeada explicitamente — verificar resultado"],
            "sensitivity": "normal",
        }


# ── Singletons exportados ────────────────────────────────────────────────────
plan_generator = PlanGenerator()
