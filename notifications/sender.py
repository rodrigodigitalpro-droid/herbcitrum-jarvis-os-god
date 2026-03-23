"""
sender.py — Processador de notificações HerbCitrum

Lê notifications/outbox.json e envia notificações via WhatsApp e/ou Telegram.
Execução: python notifications/sender.py

Para ativar os canais reais:
  1. Configure config/notifications.yaml
  2. Instale dependências: pip install requests pyyaml
  3. Execute este script após cada produção de conteúdo

ESTADO ATUAL: Modo simulação — apenas loga as mensagens sem enviar.
Para enviar de verdade, configure os canais em config/notifications.yaml.
"""

import json
import os
import yaml
import logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [NOTIFICAÇÕES] - %(levelname)s - %(message)s",
)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTBOX_PATH = os.path.join(BASE_DIR, "notifications", "outbox.json")
CONFIG_PATH = os.path.join(BASE_DIR, "config", "notifications.yaml")


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_outbox():
    with open(OUTBOX_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_outbox(data):
    with open(OUTBOX_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def send_telegram(message: str, config: dict) -> bool:
    """Envia mensagem via Telegram Bot API."""
    if not config["canais"]["telegram"]["enabled"]:
        logging.info("[TELEGRAM] Canal desabilitado. Configure config/notifications.yaml")
        return False

    try:
        import requests
        token = config["canais"]["telegram"]["bot_token"]
        chat_id = config["canais"]["telegram"]["chat_id"]
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        response = requests.post(url, json={
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "Markdown",
        }, timeout=10)
        if response.status_code == 200:
            logging.info(f"[TELEGRAM] ✅ Mensagem enviada")
            return True
        else:
            logging.error(f"[TELEGRAM] ❌ Erro: {response.text}")
            return False
    except Exception as e:
        logging.error(f"[TELEGRAM] ❌ Exceção: {e}")
        return False


def send_whatsapp(message: str, config: dict) -> bool:
    """Envia mensagem via WhatsApp (Evolution API / Z-API)."""
    if not config["canais"]["whatsapp"]["enabled"]:
        logging.info("[WHATSAPP] Canal desabilitado. Configure config/notifications.yaml")
        return False

    try:
        import requests
        webhook_url = config["canais"]["whatsapp"]["webhook_url"]
        number = config["destinatario"]["whatsapp_number"]
        payload = {
            "number": number,
            "text": message,
        }
        response = requests.post(webhook_url, json=payload, timeout=10)
        if response.status_code in [200, 201]:
            logging.info(f"[WHATSAPP] ✅ Mensagem enviada")
            return True
        else:
            logging.error(f"[WHATSAPP] ❌ Erro: {response.text}")
            return False
    except Exception as e:
        logging.error(f"[WHATSAPP] ❌ Exceção: {e}")
        return False


def process_notification(notif: dict, config: dict) -> dict:
    """Processa uma notificação pendente e tenta enviar nos canais configurados."""
    message = notif.get("mensagem", "")
    canais = notif.get("canais", ["outbox"])
    results = {}

    logging.info(f"[SENDER] Processando: {notif.get('evento')} | {notif.get('content_id', 'N/A')}")
    logging.info(f"[SENDER] Mensagem:\n{message}")

    if "whatsapp" in canais:
        results["whatsapp"] = send_whatsapp(message, config)

    if "telegram" in canais:
        results["telegram"] = send_telegram(message, config)

    return results


def run():
    """Processa todas as notificações pendentes."""
    config = load_config()
    outbox = load_outbox()
    pending = outbox.get("pending", [])

    if not pending:
        logging.info("[SENDER] Nenhuma notificação pendente.")
        return

    logging.info(f"[SENDER] {len(pending)} notificação(ões) pendente(s).")
    processed = []
    failed = []

    for notif in pending:
        try:
            results = process_notification(notif, config)
            notif["_sent_at"] = datetime.now().isoformat()
            notif["_results"] = results
            processed.append(notif)
        except Exception as e:
            notif["_error"] = str(e)
            notif["_failed_at"] = datetime.now().isoformat()
            failed.append(notif)
            logging.error(f"[SENDER] ❌ Falha ao processar: {e}")

    outbox["pending"] = []
    outbox["sent"] = outbox.get("sent", []) + processed
    outbox["failed"] = outbox.get("failed", []) + failed
    save_outbox(outbox)

    logging.info(f"[SENDER] ✅ {len(processed)} enviado(s) | ❌ {len(failed)} falhou")


def add_notification(evento: str, content_id: str, dados: dict, canais: list = None):
    """
    Adiciona uma notificação à fila. Chamado pelos workflows herb-marketing.

    Uso:
        from notifications.sender import add_notification
        add_notification(
            evento="HANDOFF_READY",
            content_id="hm-20260320-inchaco-001",
            dados={"dor_foco": "inchaço", "qa_score": 82, ...},
            canais=["outbox", "whatsapp", "telegram"]
        )
    """
    config = load_config()
    evento_config = config.get("eventos", {}).get(evento, {})
    template = evento_config.get("template", "{evento}: {content_id}")

    # Preencher template com dados
    try:
        mensagem = template.format(content_id=content_id, **dados)
    except KeyError as e:
        mensagem = f"{evento} | {content_id}\n{dados}"

    notif = {
        "id": f"notif-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "evento": evento,
        "content_id": content_id,
        "timestamp": datetime.now().isoformat(),
        "prioridade": evento_config.get("prioridade", "normal"),
        "canais": canais or evento_config.get("canais", ["outbox"]),
        "mensagem": mensagem.strip(),
        "dados_raw": dados,
    }

    outbox = load_outbox()
    outbox["pending"].append(notif)
    save_outbox(outbox)
    logging.info(f"[SENDER] ✅ Notificação '{evento}' adicionada à fila")


if __name__ == "__main__":
    run()
