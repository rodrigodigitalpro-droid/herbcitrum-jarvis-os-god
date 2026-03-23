"""
dashboard/test_qa_flow.py — Teste de integração: fluxo QA em lote → exclusão de reprovados
==========================================================================

Verifica ponta a ponta:
  1. batch_qa_run com items explícitos registra 5 entradas em state.json
  2. qa_stats agregados batem com os dados registrados
  3. delete_rejected marca os reprovados como excluídos
  4. state.json atualizado reflete exclusão corretamente

Executar:
    cd jarvis-os-god
    python -m dashboard.test_qa_flow
"""

import json
import shutil
import tempfile
import sys
from pathlib import Path
from unittest.mock import patch

# ── Setup: usar arquivo de estado temporário ───────────────────────────────────

BASE_DIR = Path(__file__).parent.parent
ORIGINAL_STATE = BASE_DIR / "dashboard" / "state.json"

ITEMS_FIXTURE = [
    {"type": "video",     "description": "Vídeo sobre dor articular",     "qa_score": 82, "funnel_stage": "topo"},
    {"type": "video",     "description": "Vídeo sobre energia matinal",   "qa_score": 68, "funnel_stage": "topo"},
    {"type": "carrossel", "description": "Carrossel sobre inchaço",       "qa_score": 91, "funnel_stage": "topo"},
    {"type": "carrossel", "description": "Carrossel sobre artralgia",     "qa_score": 55, "funnel_stage": "meio"},
    {"type": "carrossel", "description": "Carrossel sobre anti-inflamatório", "qa_score": 78, "funnel_stage": "topo"},
]

THRESHOLD = 75  # Aprovado ≥ 75, Reprovado < 75
# Esperado: aprovados = V-xxx(82), C-xxx(91), C-xxx(78) = 3
# Esperado: reprovados = V-xxx(68), C-xxx(55) = 2
EXPECTED_APPROVED = 3
EXPECTED_REJECTED = 2
EXPECTED_SCORE_MEDIO = round((82 + 68 + 91 + 55 + 78) / 5, 1)  # 74.8


def _empty_state() -> dict:
    return {
        "_schema_version": "1.0.0",
        "_description": "Teste",
        "_last_updated": "2026-01-01T00:00:00",
        "summary": {"hoje": {}, "semana": {}, "pipeline_status": {}},
        "contents": [],
        "metrics": {},
        "qa_stats": {"aprovados": 0, "reprovados": 0, "score_medio": 0, "red_flags_disparados": 0},
    }


def run_tests():
    errors = []

    with tempfile.NamedTemporaryFile(
        suffix=".json", delete=False, dir=BASE_DIR / "dashboard", mode="w", encoding="utf-8"
    ) as tmp:
        json.dump(_empty_state(), tmp, ensure_ascii=False)
        tmp_path = Path(tmp.name)

    try:
        import dashboard.jarvis_commands as jc

        # Patch STATE_PATH para usar o arquivo temporário
        with patch.object(jc, "STATE_PATH", tmp_path):

            # ── TESTE 1: batch_qa_run com items registra 5 entradas ───────────
            print("▶ Teste 1: batch_qa_run com items...")
            result = jc.executor.batch_qa_run(
                threshold=THRESHOLD,
                items=ITEMS_FIXTURE,
            )
            assert result["status"] == "success", f"Status esperado 'success', obtido: {result['status']}"
            assert len(result["registered"]) == 5, f"Esperado 5 registrados, obtido: {len(result['registered'])}"
            assert len(result["approved"]) == EXPECTED_APPROVED, \
                f"Esperado {EXPECTED_APPROVED} aprovados, obtido: {len(result['approved'])}"
            assert len(result["rejected"]) == EXPECTED_REJECTED, \
                f"Esperado {EXPECTED_REJECTED} reprovados, obtido: {len(result['rejected'])}"
            print(f"  ✅ 5 registrados | {EXPECTED_APPROVED} aprovados | {EXPECTED_REJECTED} reprovados")

            # ── TESTE 2: state.json tem 5 entradas com IDs e scores ────────────
            print("▶ Teste 2: Verificar state.json...")
            state = json.loads(tmp_path.read_text(encoding="utf-8"))
            contents = state.get("contents", [])
            assert len(contents) == 5, f"Esperado 5 conteúdos, encontrado: {len(contents)}"
            for c in contents:
                assert c.get("id"), f"Conteúdo sem ID: {c}"
                assert c.get("qa_score") is not None, f"Conteúdo sem qa_score: {c['id']}"
                assert c.get("status") in ("aprovado", "reprovado"), \
                    f"Status inválido '{c.get('status')}' para {c['id']}"
            print("  ✅ 5 entradas com IDs e scores válidos em state.json")

            # ── TESTE 3: qa_stats batem com os dados ──────────────────────────
            print("▶ Teste 3: Verificar qa_stats agregados...")
            qa_stats = state.get("qa_stats", {})
            assert qa_stats["aprovados"] == EXPECTED_APPROVED, \
                f"qa_stats.aprovados esperado {EXPECTED_APPROVED}, obtido: {qa_stats['aprovados']}"
            assert qa_stats["reprovados"] == EXPECTED_REJECTED, \
                f"qa_stats.reprovados esperado {EXPECTED_REJECTED}, obtido: {qa_stats['reprovados']}"
            assert qa_stats["score_medio"] == EXPECTED_SCORE_MEDIO, \
                f"qa_stats.score_medio esperado {EXPECTED_SCORE_MEDIO}, obtido: {qa_stats['score_medio']}"
            print(f"  ✅ qa_stats: aprovados={qa_stats['aprovados']} | reprovados={qa_stats['reprovados']} | score_medio={qa_stats['score_medio']}")

            # ── TESTE 4: delete_rejected exclui os reprovados ─────────────────
            print("▶ Teste 4: delete_rejected...")
            del_result = jc.executor.delete_rejected()
            assert del_result["status"] == "success", \
                f"Status esperado 'success', obtido: {del_result['status']}"
            assert len(del_result["deleted"]) == EXPECTED_REJECTED, \
                f"Esperado {EXPECTED_REJECTED} excluídos, obtido: {len(del_result['deleted'])}"
            print(f"  ✅ {len(del_result['deleted'])} conteúdo(s) excluído(s): {del_result['deleted']}")

            # ── TESTE 5: state.json reflete exclusão corretamente ─────────────
            print("▶ Teste 5: Verificar estado após exclusão...")
            state2 = json.loads(tmp_path.read_text(encoding="utf-8"))
            contents2 = state2.get("contents", [])
            excluidos = [c for c in contents2 if c.get("status") == "excluido"]
            reprovados = [c for c in contents2 if c.get("status") == "reprovado"]
            assert len(excluidos) == EXPECTED_REJECTED, \
                f"Esperado {EXPECTED_REJECTED} excluídos, encontrado: {len(excluidos)}"
            assert len(reprovados) == 0, \
                f"Esperado 0 reprovados após exclusão, encontrado: {len(reprovados)}"
            for c in excluidos:
                assert c.get("excluido_em"), f"Campo excluido_em ausente em {c['id']}"
            qa2 = state2.get("qa_stats", {})
            assert qa2["reprovados"] == 0, f"qa_stats.reprovados deveria ser 0, obtido: {qa2['reprovados']}"
            print(f"  ✅ {len(excluidos)} excluídos | 0 reprovados | qa_stats.reprovados=0")

            # ── TESTE 6: delete_rejected sem reprovados retorna warning ────────
            print("▶ Teste 6: delete_rejected sem reprovados...")
            warn_result = jc.executor.delete_rejected()
            assert warn_result["status"] == "warning", \
                f"Status esperado 'warning', obtido: {warn_result['status']}"
            assert warn_result["deleted"] == [], "deleted deveria ser lista vazia"
            print("  ✅ Retornou warning com mensagem útil (nenhum reprovado)")

    except AssertionError as e:
        errors.append(str(e))
        print(f"  ❌ FALHA: {e}")
    except Exception as e:
        errors.append(str(e))
        print(f"  ❌ ERRO INESPERADO: {e}")
        import traceback
        traceback.print_exc()
    finally:
        tmp_path.unlink(missing_ok=True)

    print()
    if errors:
        print(f"❌ {len(errors)} teste(s) falharam:")
        for err in errors:
            print(f"  - {err}")
        sys.exit(1)
    else:
        print("✅ Todos os 6 testes passaram — fluxo QA → exclusão funcionando ponta a ponta.")


if __name__ == "__main__":
    run_tests()
