"""
dashboard/instagram_oauth.py — Integração Facebook/Instagram OAuth 2.0
=======================================================================

Implementa o fluxo completo de autorização OAuth para obter Page Access Token
da página conectada ao Instagram @herbcitrum.shape.

Fluxo:
    1. GET /auth/facebook/start   → Redireciona para login.facebook.com
    2. Usuário autoriza no browser
    3. GET /auth/facebook/callback?code=XXX
        → Troca code por User Access Token (curta duração)
        → Converte para Long-Lived Token (~60 dias)
        → Busca /me/accounts → encontra página HerbCitrum
        → Extrai Page Access Token (não expira para páginas)
        → Salva em config/facebook_tokens.json
        → Atualiza publishing_accounts.json

Storage: config/facebook_tokens.json
    {
      "user_access_token": "...",
      "page_id": "...",
      "page_name": "...",
      "page_access_token": "...",
      "instagram_business_id": "...",
      "token_expires_at": "2026-05-21T...",
      "last_updated": "2026-03-21T..."
    }

Nenhuma dependência extra — usa apenas stdlib (urllib, json, os, pathlib).
"""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

# ── CONSTANTS ──────────────────────────────────────────────────────────────────

GRAPH_VERSION = "v20.0"
GRAPH_BASE    = f"https://graph.facebook.com/{GRAPH_VERSION}"
OAUTH_URL     = f"https://www.facebook.com/{GRAPH_VERSION}/dialog/oauth"

# Escopos necessários para publicação no Instagram via página conectada
#
# Pré-requisitos no Meta for Developers (app deve ser tipo Business):
#   - Produto "Facebook Login for Business" adicionado
#   - Produto "Instagram Graph API" adicionado
#   - Produto "Pages API" adicionado
#
# Em modo desenvolvimento, apenas usuários com papel (Admin/Developer/Tester)
# no app podem testar o fluxo.
#
# NÃO use "instagram_basic" — pertence à Instagram Basic Display API
# (depreciada e incompatível com o Instagram Graph API).
OAUTH_SCOPES = [
    "public_profile",             # Permissão base obrigatória no Facebook Login
    "pages_show_list",            # Listar páginas que o usuário administra (/me/accounts)
    "pages_read_engagement",      # Ler métricas e conteúdo da página
    "instagram_content_publish",  # Publicar mídia no Instagram Business via Graph API
]

# ── PATHS ─────────────────────────────────────────────────────────────────────

BASE_DIR                 = Path(__file__).parent.parent  # jarvis-os-god/
TOKENS_PATH              = BASE_DIR / "config" / "facebook_tokens.json"
PUBLISHING_ACCOUNTS_PATH = BASE_DIR / "dashboard" / "publishing_accounts.json"
IG_ACCOUNT_ID            = "ig_herbcitrum_shape"  # ID em publishing_accounts.json

# ── HELPERS ───────────────────────────────────────────────────────────────────

def _get_app_credentials() -> tuple:
    """Lê IG_APP_ID e IG_APP_SECRET do .env."""
    app_id     = os.getenv("IG_APP_ID", "").strip()
    app_secret = os.getenv("IG_APP_SECRET", "").strip()
    if not app_id or not app_secret:
        raise RuntimeError(
            "IG_APP_ID ou IG_APP_SECRET não definidos no .env. "
            "Adicione as credenciais do app Meta for Developers."
        )
    return app_id, app_secret


def _get_redirect_uri() -> str:
    """URI de callback — deve estar registrada no Meta app como Valid OAuth Redirect URI."""
    return os.getenv("IG_REDIRECT_URI", "http://localhost:8000/auth/facebook/callback")


def _http_get(url: str) -> dict:
    """GET HTTP simples via urllib (sem dependências extras)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "JarvisOS/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} ao chamar Graph API: {body}") from exc
    except Exception as exc:
        raise RuntimeError(f"Erro de rede ao chamar Graph API: {exc}") from exc


def _read_json(path: Path, default: dict) -> dict:
    try:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as exc:
        log.warning(f"[instagram_oauth] Erro ao ler {path}: {exc}")
    return default


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ── CORE FUNCTIONS ────────────────────────────────────────────────────────────

def get_authorization_url() -> str:
    """Monta a URL de autorização do Facebook OAuth 2.0."""
    app_id, _ = _get_app_credentials()
    params = {
        "client_id":     app_id,
        "redirect_uri":  _get_redirect_uri(),
        "scope":         ",".join(OAUTH_SCOPES),
        "response_type": "code",
    }
    return f"{OAUTH_URL}?{urllib.parse.urlencode(params)}"


def exchange_code_for_token(code: str) -> str:
    """Troca o authorization code por um User Access Token de curta duração."""
    app_id, app_secret = _get_app_credentials()
    params = {
        "client_id":     app_id,
        "redirect_uri":  _get_redirect_uri(),
        "client_secret": app_secret,
        "code":          code,
    }
    url  = f"{GRAPH_BASE}/oauth/access_token?{urllib.parse.urlencode(params)}"
    data = _http_get(url)
    if "error" in data:
        raise RuntimeError(f"Erro ao trocar code por token: {data['error']}")
    return data["access_token"]


def get_long_lived_token(short_token: str) -> tuple:
    """
    Converte User Access Token de curta duração em Long-Lived Token (~60 dias).
    Retorna (access_token, expires_in_seconds).
    """
    app_id, app_secret = _get_app_credentials()
    params = {
        "grant_type":      "fb_exchange_token",
        "client_id":       app_id,
        "client_secret":   app_secret,
        "fb_exchange_token": short_token,
    }
    url  = f"{GRAPH_BASE}/oauth/access_token?{urllib.parse.urlencode(params)}"
    data = _http_get(url)
    if "error" in data:
        raise RuntimeError(f"Erro ao obter Long-Lived Token: {data['error']}")
    expires_in = data.get("expires_in", 5_184_000)  # 60 dias padrão
    return data["access_token"], expires_in


def get_pages_with_instagram(user_token: str) -> list:
    """
    Busca /me/accounts e, para cada página, inclui instagram_business_account.
    Retorna lista de dicts: {id, name, access_token, instagram_business_id}.
    """
    fields = "id,name,access_token,instagram_business_account"
    token_encoded = urllib.parse.quote(user_token, safe="")
    url  = f"{GRAPH_BASE}/me/accounts?access_token={token_encoded}&fields={fields}"
    data = _http_get(url)
    if "error" in data:
        raise RuntimeError(f"Erro ao buscar páginas: {data['error']}")

    pages = []
    for page in data.get("data", []):
        ig_account = page.get("instagram_business_account")
        ig_id = ig_account.get("id") if isinstance(ig_account, dict) else None
        pages.append({
            "id":                   page.get("id"),
            "name":                 page.get("name"),
            "access_token":         page.get("access_token"),
            "instagram_business_id": ig_id,
        })
    return pages


def complete_oauth_flow(code: str) -> dict:
    """
    Executa o fluxo OAuth completo:
        1. Troca code → Short-Lived User Token
        2. Converte → Long-Lived User Token (~60 dias)
        3. Busca /me/accounts + instagram_business_account
        4. Salva em config/facebook_tokens.json
        5. Atualiza publishing_accounts.json → autopost: true

    Retorna dict com status e informações da página conectada.
    """
    log.info("[instagram_oauth] Iniciando fluxo OAuth completo...")

    # 1. Short-lived token
    short_token = exchange_code_for_token(code)
    log.info("[instagram_oauth] Short-lived token obtido com sucesso.")

    # 2. Long-lived token
    long_token, expires_in = get_long_lived_token(short_token)
    expires_at = (datetime.now() + timedelta(seconds=expires_in)).isoformat()
    log.info(f"[instagram_oauth] Long-Lived Token obtido. Expira em: {expires_at}")

    # 3. Páginas + Instagram Business Account
    pages = get_pages_with_instagram(long_token)
    log.info(f"[instagram_oauth] {len(pages)} página(s) encontrada(s): {[p['name'] for p in pages]}")

    if not pages:
        raise RuntimeError(
            "Nenhuma página do Facebook encontrada para este usuário. "
            "Verifique se a conta autorizada administra a página HerbCitrum."
        )

    # Priorizar página com Instagram Business Account; senão usa a primeira
    selected = next((p for p in pages if p.get("instagram_business_id")), pages[0])
    log.info(
        f"[instagram_oauth] Página selecionada: '{selected['name']}' "
        f"(ID: {selected['id']}, IG Business ID: {selected.get('instagram_business_id')})"
    )

    # 4. Salvar tokens
    tokens_data = {
        "_note": (
            "Page Access Token de páginas não expira. "
            "User Access Token (long-lived) expira em ~60 dias — "
            "refaça o login OAuth em /auth/facebook/start se precisar renovar."
        ),
        "user_access_token":      long_token,
        "token_expires_at":       expires_at,
        "page_id":                selected["id"],
        "page_name":              selected["name"],
        "page_access_token":      selected["access_token"],
        "instagram_business_id":  selected.get("instagram_business_id"),
        "last_updated":           datetime.now().isoformat(),
    }
    _write_json(TOKENS_PATH, tokens_data)
    log.info(f"[instagram_oauth] Tokens salvos em {TOKENS_PATH}")

    # 5. Atualizar publishing_accounts.json
    ig_business_id = selected.get("instagram_business_id") or "não encontrado"
    _update_publishing_account(
        account_id=IG_ACCOUNT_ID,
        status="autopost_ativo",
        autopost=True,
        detalhes=(
            f"Autopost via Instagram Graph API ativo. "
            f"Página: {selected['name']} (ID: {selected['id']}). "
            f"Instagram Business ID: {ig_business_id}. "
            f"Tokens gerenciados pelo Jarvis OS. "
            f"Último login OAuth: {datetime.now().strftime('%Y-%m-%d %H:%M')}."
        ),
    )

    return {
        "status":               "success",
        "page_name":            selected["name"],
        "page_id":              selected["id"],
        "instagram_business_id": selected.get("instagram_business_id"),
        "token_expires_at":     expires_at,
        "message": (
            f"Autorização concluída! Página '{selected['name']}' conectada ao Jarvis OS. "
            "A publicação automática no Instagram está ativa."
        ),
    }


# ── STATUS & READ ──────────────────────────────────────────────────────────────

def get_stored_tokens() -> Optional[dict]:
    """Lê tokens salvos do arquivo. Retorna None se não configurado."""
    data = _read_json(TOKENS_PATH, {})
    return data if data.get("page_access_token") else None


def is_autopost_ready_for_instagram() -> bool:
    """
    Retorna True se houver Page Access Token válido salvo.
    Page Access Token de páginas não expira — apenas verifica presença.
    """
    tokens = get_stored_tokens()
    return bool(tokens and tokens.get("page_access_token"))


def get_token_status() -> dict:
    """Retorna status detalhado dos tokens para exibição no dashboard/admin."""
    tokens = get_stored_tokens()
    if not tokens:
        return {
            "configured":   False,
            "autopost_ready": False,
            "message": (
                "Nenhum token configurado. "
                "Acesse /auth/facebook/start para autorizar o app."
            ),
        }
    return {
        "configured":            True,
        "autopost_ready":        True,
        "page_name":             tokens.get("page_name"),
        "page_id":               tokens.get("page_id"),
        "instagram_business_id": tokens.get("instagram_business_id"),
        "token_expires_at":      tokens.get("token_expires_at"),
        "last_updated":          tokens.get("last_updated"),
        "message":               f"Token ativo. Página: {tokens.get('page_name')}",
    }


def revoke_tokens() -> None:
    """Remove tokens salvos e reverte publishing_accounts.json para nao_configurada."""
    if TOKENS_PATH.exists():
        TOKENS_PATH.unlink()
        log.info("[instagram_oauth] Tokens removidos.")

    _update_publishing_account(
        account_id=IG_ACCOUNT_ID,
        status="nao_configurada",
        autopost=False,
        detalhes=(
            "Conta desconectada manualmente. "
            "Publicação depende de postagem manual pelo time."
        ),
    )
    log.info("[instagram_oauth] publishing_accounts.json revertido para nao_configurada.")


# ── INTERNAL ──────────────────────────────────────────────────────────────────

def _update_publishing_account(
    account_id: str,
    status: str,
    autopost: bool,
    detalhes: str,
) -> None:
    """Atualiza o registro de uma conta em publishing_accounts.json."""
    pub_data = _read_json(PUBLISHING_ACCOUNTS_PATH, {"accounts": []})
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
        log.warning(
            f"[instagram_oauth] Conta '{account_id}' não encontrada em "
            "publishing_accounts.json — status não atualizado."
        )
        return

    pub_data["accounts"] = accounts
    _write_json(PUBLISHING_ACCOUNTS_PATH, pub_data)
    log.info(
        f"[instagram_oauth] publishing_accounts.json atualizado: "
        f"{account_id} → status={status}, autopost={autopost}"
    )
