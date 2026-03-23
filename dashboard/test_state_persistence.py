"""
dashboard/test_state_persistence.py — Testes de persistência de state.json e goals_config.json
================================================================================================

Valida que as funções de escrita do JARVIS COO realmente gravam nos arquivos corretos.

Execução:
    python -m dashboard.test_state_persistence

Saída esperada:
    [PASS] Teste 1: update_goals_bulk grava goals_config.json corretamente
    [PASS] Teste 2: reset_daily_state grava state.json com data de hoje
    [PASS] Teste 3: produce_content registra IDs em state.json
    ✓ Todos os 3 testes passaram.
"""

import json
import shutil
import sys
import tempfile
import os
from datetime import datetime
from pathlib import Path

# Ensure we can import from project root
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ── HELPERS ───────────────────────────────────────────────────────────────────

def _read_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _setup_temp_files(tmpdir: Path):
    """Copia os arquivos reais para o tmpdir para testes isolados."""
    dashboard_dir = PROJECT_ROOT / "dashboard"
    state_src = dashboard_dir / "state.json"
    goals_src = dashboard_dir / "goals_config.json"

    tmp_state = tmpdir / "state.json"
    tmp_goals = tmpdir / "goals_config.json"

    # Copiar se existirem, caso contrário criar defaults
    if state_src.exists():
        shutil.copy2(state_src, tmp_state)
    else:
        tmp_state.write_text(json.dumps({"summary": {"hoje": {}}, "contents": []}), encoding="utf-8")

    if goals_src.exists():
        shutil.copy2(goals_src, tmp_goals)
    else:
        tmp_goals.write_text(json.dumps({"daily": {}, "weekly": {}}), encoding="utf-8")

    return tmp_state, tmp_goals


def _patch_paths(tmp_state: Path, tmp_goals: Path):
    """Substitui os paths do módulo para apontar para arquivos temporários."""
    import dashboard.jarvis_commands as jc
    jc.STATE_PATH = tmp_state
    jc.GOALS_CONFIG_PATH = tmp_goals
    return jc


# ── TESTES ────────────────────────────────────────────────────────────────────

PASS = "[PASS]"
FAIL = "[FAIL]"
results = []


def test_update_goals_bulk():
    """Teste 1: update_goals_bulk grava goals_config.json corretamente."""
    name = "Teste 1: update_goals_bulk grava goals_config.json corretamente"
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        tmp_state, tmp_goals = _setup_temp_files(tmpdir)
        jc = _patch_paths(tmp_state, tmp_goals)

        result = jc.executor.update_goals_bulk({
            "_schema_version": "v2",
            "daily": {
                "stories": {"min": 5, "max": 10},
                "publicacoes_posts": 3,
            },
            "weekly": {"conteudos": 30},
        })

        if result.get("status") != "success":
            results.append((FAIL, name, f"status={result.get('status')}: {result.get('message')}"))
            return

        data = _read_json(tmp_goals)

        errors = []
        if data.get("_schema_version") != "v2":
            errors.append(f"_schema_version={data.get('_schema_version')!r} (esperado 'v2')")
        daily = data.get("daily", {})
        if daily.get("stories") != {"min": 5, "max": 10}:
            errors.append(f"daily.stories={daily.get('stories')!r} (esperado {{min:5,max:10}})")
        if daily.get("publicacoes_posts") != 3:
            errors.append(f"daily.publicacoes_posts={daily.get('publicacoes_posts')!r} (esperado 3)")
        if not data.get("_updated_at"):
            errors.append("_updated_at ausente")

        if errors:
            results.append((FAIL, name, "; ".join(errors)))
        else:
            results.append((PASS, name, ""))


def test_reset_daily_state():
    """Teste 2: reset_daily_state grava state.json com data de hoje."""
    name = "Teste 2: reset_daily_state grava state.json com data de hoje"
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        tmp_state, tmp_goals = _setup_temp_files(tmpdir)
        jc = _patch_paths(tmp_state, tmp_goals)

        today = datetime.now().strftime("%Y-%m-%d")
        result = jc.executor.reset_daily_state()

        if result.get("status") != "success":
            results.append((FAIL, name, f"status={result.get('status')}: {result.get('message')}"))
            return

        data = _read_json(tmp_state)

        errors = []
        hoje = data.get("summary", {}).get("hoje", {})
        if hoje.get("data") != today:
            errors.append(f"summary.hoje.data={hoje.get('data')!r} (esperado {today!r})")
        if not isinstance(data.get("contents"), list):
            errors.append(f"contents não é lista: {type(data.get('contents'))}")
        if not data.get("_last_updated"):
            errors.append("_last_updated ausente")
        for counter in ("planejados", "roteirizados", "enviados_jarvis", "videos_prontos", "publicados"):
            if hoje.get(counter) != 0:
                errors.append(f"hoje.{counter}={hoje.get(counter)!r} (esperado 0)")

        if errors:
            results.append((FAIL, name, "; ".join(errors)))
        else:
            results.append((PASS, name, ""))


def test_produce_content_registers_ids():
    """Teste 3: produce_content registra IDs em state.json['contents']."""
    name = "Teste 3: produce_content registra IDs em state.json['contents']"
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        tmp_state, tmp_goals = _setup_temp_files(tmpdir)
        jc = _patch_paths(tmp_state, tmp_goals)

        # Limpar contents antes do teste
        state_data = _read_json(tmp_state) if tmp_state.exists() else {}
        state_data["contents"] = []
        tmp_state.write_text(json.dumps(state_data, ensure_ascii=False, indent=2), encoding="utf-8")

        result = jc.executor.produce_content(dor="digestão pesada", quantity=2)

        if result.get("status") != "success":
            results.append((FAIL, name, f"status={result.get('status')}: {result.get('message')}"))
            return

        data = _read_json(tmp_state)
        contents = data.get("contents", [])
        produced_ids = result.get("content_ids", [])

        errors = []
        if len(produced_ids) != 2:
            errors.append(f"content_ids retornados={len(produced_ids)} (esperado 2)")
        registered_ids = [c["id"] for c in contents]
        for cid in produced_ids:
            if cid not in registered_ids:
                errors.append(f"ID {cid!r} não encontrado em state.json['contents']")
        if len(contents) < 2:
            errors.append(f"state.json['contents'] tem {len(contents)} item(s) (esperado >=2)")

        if errors:
            results.append((FAIL, name, "; ".join(errors)))
        else:
            results.append((PASS, name, ""))


# ── MAIN ──────────────────────────────────────────────────────────────────────

def run_all():
    print("\ndashboard/test_state_persistence.py — Iniciando testes de persistência...\n")

    test_update_goals_bulk()
    test_reset_daily_state()
    test_produce_content_registers_ids()

    failed = 0
    for status, name, detail in results:
        suffix = f" → {detail}" if detail else ""
        print(f"  {status} {name}{suffix}")
        if status == FAIL:
            failed += 1

    print()
    total = len(results)
    if failed == 0:
        print(f"[OK] Todos os {total} testes passaram.")
        sys.exit(0)
    else:
        print(f"[FALHA] {failed}/{total} testes falharam.")
        sys.exit(1)


if __name__ == "__main__":
    run_all()
