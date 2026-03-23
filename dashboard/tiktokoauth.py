"""
dashboard/tiktokoauth.py — TikTok OAuth 2.0 Integration
=========================================================

Implementa o fluxo completo de autorização TikTok para o HerbCitrum Jarvis OS,
seguindo o mesmo padrão de instagram_oauth.py.

Endpoints TikTok v2:
    Auth:   https://www.tiktok.com/v2/auth/authorize/
    Token:  https://open.tiktokapis.com/v2/oauth/token/

Variáveis necessárias no .env:
    TIKTOK_APP_ID       — Client Key do app TikTok for Developers
    TIKTOK_APP_SECRET   — Client Secret do app TikTok for Developers
    TIKTOK_REDIRECT_URI — URI cadastrada no portal (ex: http://localhost:8000/auth/tiktok/callback)
"""

import os
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

# ── SETUP ────────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).parent.parent  # jarvis-os-god/
load_dotenv(BASE_DIR / ".env")

log = logging.getLogger(__name__)

# ── CONSTANTES ───────────────────────────────────────────────────────────────

TOKENS_PATH    = BASE_DIR / "config" / "tiktok_tokens.json"
ACCOUNTS_PATH  = BASE_DIR / "dashboard" / "publishing_accounts.json"
TT_ACCOUNT_ID  = "tt_herbcitrum_shape"  # ID em publishing_accounts.json

TIKTOK_AUTH_URL   = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_TOKEN_URL  = "https://open.tiktokapis.com/v2/oauth/token/"

# Escopos mínimos para leitura de perfil e upload de vídeo
OAUTH_SCOPES = [
    "user.info.basic",
    "video.upload",
]


# ── HELPERS INTERNOS ─────────────────────────────────────────────────────────

def _get_credentials() -> tuple[str, str]:
    """Lê TIKTOK_APP_ID e TIKTOK_APP_SECRET do .env."""
    app_id     = os.getenv("TIKTOK_APP_ID", "").strip()
    app_secret = os.getenv("TIKTOK_APP_SECRET", "").strip()
    if not app_id or not app_secret:
        raise RuntimeError("TIKTOK_APP_ID ou TIKTOK_APP_SECRET não definidos no .env")
    return app_id, app_secret


def _get_redirect_uri() -> str:
    return os.getenv("TIKTOK_REDIRECT_URI", "http://localhost:8000/auth/tiktok/callback")


def _read_json(path: Path, default: dict) -> dict:
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as exc:
        log.warning(f"[tiktokoauth] Erro ao ler {path}: {exc}")
    return default


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _update_publishing_account(
    account_id: str,
    status: str,
    autopost: bool,
    detalhes: str,
) -> None:
    """Atualiza o registro da conta no publishing_accounts.json."""
    pub_data = _read_json(ACCOUNTS_PATH, {"accounts": []})
    accounts = pub_data.get("accounts", [])

    updated = False
    for acc in accounts:
        if acc.get("id") == account_id:
            acc["status"]       = status
            acc["autopost"]     = autopost
            acc["ultimo_check"] = datetime.now().isoformat()
            acc["detalhes"]     = detalhes
            updated = True
            break

    if not updated:
        log.warning(f"[tiktokoauth] Conta '{account_id}' não encontrada em publishing_accounts.json")
        return

    pub_data["accounts"] = accounts
    _write_json(ACCOUNTS_PATH, pub_data)
    log.info(f"[tiktokoauth] publishing_accounts.json atualizado: {account_id} → {status}")


# ── FUNÇÕES PÚBLICAS ──────────────────────────────────────────────────────────

def get_authorization_url() -> str:
    """
    Monta a URL de autorização TikTok v2.

    Returns:
        URL completa para redirecionar o usuário ao login TikTok.
    """
    app_id, _ = _get_credentials()
    state = f"herbcitrum-{int(datetime.now().timestamp())}"

    params = {
        "client_key":     app_id,
        "response_type":  "code",
        "scope":          " ".join(OAUTH_SCOPES),
        "redirect_uri":   _get_redirect_uri(),
        "state":          state,
    }

    # Monta query string manualmente (httpx não tem parse_qs helper estático)
    from urllib.parse import urlencode
    url = f"{TIKTOK_AUTH_URL}?{urlencode(params)}"
    log.info(f"[tiktokoauth] URL de autorização gerada: {url[:80]}...")
    return url


def exchange_code_for_token(code: str) -> dict:
    """
    Troca o authorization code por access_token + refresh_token via POST.

    Args:
        code: Código recebido no callback do TikTok.

    Returns:
        dict com os campos retornados pela API do TikTok
        (access_token, refresh_token, expires_in, open_id, etc.).

    Raises:
        RuntimeError: Se a API retornar erro ou a resposta for inválida.
    """
    app_id, app_secret = _get_credentials()

    payload = {
        "client_key":    app_id,
        "client_secret": app_secret,
        "code":          code,
        "grant_type":    "authorization_code",
        "redirect_uri":  _get_redirect_uri(),
    }

    log.info("[tiktokoauth] Trocando code por token...")
    try:
        resp = httpx.post(
            TIKTOK_TOKEN_URL,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"Erro HTTP ao trocar code por token TikTok ({exc.response.status_code}): {exc.response.text}"
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"Falha na chamada ao endpoint de token TikTok: {exc}") from exc

    # TikTok v2 retorna os dados diretamente (não em data.data)
    if "error" in data and data["error"]:
        raise RuntimeError(
            f"TikTok retornou erro: {data.get('error')} — {data.get('error_description', '')}"
        )

    if not data.get("access_token"):
        raise RuntimeError(f"Resposta inesperada do TikTok (sem access_token): {data}")

    log.info(f"[tiktokoauth] Token obtido com sucesso. open_id: {data.get('open_id', 'N/A')}")
    return data


def save_tokens(payload: dict) -> None:
    """
    Salva os tokens retornados pelo TikTok em config/tiktok_tokens.json.
    Também atualiza publishing_accounts.json para autopost_ativo.

    Args:
        payload: dict retornado por exchange_code_for_token().
    """
    expires_in  = payload.get("expires_in", 86400)  # default 24h
    created_at  = datetime.now(timezone.utc)
    expires_at  = (created_at + timedelta(seconds=expires_in)).isoformat()

    tokens_data = {
        "_note":         "Tokens TikTok v2. access_token expira conforme expires_in.",
        "access_token":  payload.get("access_token"),
        "refresh_token": payload.get("refresh_token"),
        "open_id":       payload.get("open_id"),
        "scope":         payload.get("scope"),
        "token_type":    payload.get("token_type", "Bearer"),
        "expires_in":    expires_in,
        "expires_at":    expires_at,
        "created_at":    created_at.isoformat(),
        "last_updated":  created_at.isoformat(),
    }
    _write_json(TOKENS_PATH, tokens_data)
    log.info(f"[tiktokoauth] Tokens salvos em {TOKENS_PATH}. Expira em: {expires_at[:10]}")

    # Atualiza publishing_accounts.json
    _update_publishing_account(
        account_id=TT_ACCOUNT_ID,
        status="autopost_ativo",
        autopost=True,
        detalhes=(
            "Autopost via TikTok Content Posting API ativo. "
            f"open_id: {payload.get('open_id', 'N/A')}. "
            f"Tokens gerenciados pelo Jarvis OS. "
            f"Último login OAuth: {created_at.strftime('%Y-%m-%d %H:%M')} UTC."
        ),
    )


def is_autopost_ready_for_tiktok() -> bool:
    """
    Retorna True se houver token válido (não expirado) salvo para o TikTok.
    """
    data = _read_json(TOKENS_PATH, {})
    if not data.get("access_token"):
        return False

    expires_at = data.get("expires_at")
    if not expires_at:
        # Sem data de expiração: considera ativo (Page-level ou sem info)
        return True

    try:
        exp_dt = datetime.fromisoformat(expires_at)
        # Normaliza para timezone-aware se necessário
        if exp_dt.tzinfo is None:
            exp_dt = exp_dt.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) < exp_dt
    except Exception as exc:
        log.warning(f"[tiktokoauth] Erro ao verificar expiração do token: {exc}")
        return bool(data.get("access_token"))


def get_token_status() -> dict:
    """
    Retorna o status atual do token TikTok para o dashboard.

    Returns:
        dict com campos: platform, active, expires_at, open_id, created_at.
    """
    data = _read_json(TOKENS_PATH, {})
    active = is_autopost_ready_for_tiktok()

    if not data.get("access_token"):
        return {
            "platform":   "tiktok",
            "active":     False,
            "expires_at": None,
            "open_id":    None,
            "created_at": None,
            "message":    "Nenhum token configurado.",
        }

    return {
        "platform":   "tiktok",
        "active":     active,
        "expires_at": data.get("expires_at"),
        "open_id":    data.get("open_id"),
        "created_at": data.get("created_at"),
        "message":    "Token ativo." if active else "Token expirado. Reconecte via /auth/tiktok/start.",
    }


def revoke_tokens() -> None:
    """
    Remove os tokens TikTok salvos e reverte o autopost para desativado
    em publishing_accounts.json.
    """
    if TOKENS_PATH.exists():
        TOKENS_PATH.unlink()
        log.info(f"[tiktokoauth] Tokens removidos: {TOKENS_PATH}")
    else:
        log.info("[tiktokoauth] Nenhum token para remover.")

    _update_publishing_account(
        account_id=TT_ACCOUNT_ID,
        status="nao_configurada",
        autopost=False,
        detalhes=(
            "Conta desconectada manualmente. "
            "Publicação depende de postagem manual pelo time."
        ),
    )
