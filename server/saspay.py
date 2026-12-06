"""Client SasPay serveur : checkout, vérification et webhooks.

Les clés ne sont lues que depuis l'environnement Render. Les appels de création
ne sont jamais rejoués automatiquement ; seules les lectures GET peuvent être
retentées après une erreur réseau temporaire.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from urllib.parse import urlparse

import requests

LIVE_API_BASE = "https://api.saspay.me/api/v1"
TEST_API_BASE = "https://sandbox-api.saspay.me/api/v1"
DEFAULT_API_BASE = LIVE_API_BASE
DEVISE = "XOF"
PAYS = "BJ"
CONNECT_TIMEOUT_SECONDS = 5
READ_TIMEOUT_SECONDS = 20
WEBHOOK_TOLERANCE_SECONDS = 300
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class SasPayError(RuntimeError):
    """Erreur fournisseur sans secret ni contenu sensible."""


def secret_key() -> str:
    # SASPAY_API_KEY est le nom officiel ; l'ancien nom reste accepté pour compatibilité.
    key = (os.environ.get("SASPAY_API_KEY") or os.environ.get("SASPAY_SECRET_KEY") or "").strip()
    if not key:
        raise SasPayError("SASPAY_API_KEY manquante dans les variables Render.")
    if not (key.startswith("sk_test_") or key.startswith("sk_live_")):
        raise SasPayError("Format de clé SasPay invalide : utilisez sk_test_ ou sk_live_.")
    return key


def environnement() -> str:
    key = secret_key()
    configured = os.environ.get("SASPAY_ENVIRONMENT", "").strip().lower()
    inferred = "test" if key.startswith("sk_test_") else "live"
    if configured and configured not in {"test", "sandbox", "live", "production"}:
        raise SasPayError("SASPAY_ENVIRONMENT doit valoir test ou live.")
    requested = "test" if configured in {"test", "sandbox"} else "live" if configured else inferred
    if requested != inferred:
        raise SasPayError("La clé SasPay ne correspond pas à SASPAY_ENVIRONMENT.")
    return requested


def api_base() -> str:
    mode = environnement()
    expected = TEST_API_BASE if mode == "test" else LIVE_API_BASE
    configured = os.environ.get("SASPAY_API_BASE", "").strip().rstrip("/")
    if configured and configured != expected:
        raise SasPayError("SASPAY_API_BASE ne correspond pas à l'environnement de la clé API.")
    return expected


def configuration_publique_interne() -> dict[str, Any]:
    """Diagnostic sans jamais retourner la clé ni le secret."""
    try:
        mode = environnement()
        base = api_base()
        configured = True
        error = None
    except SasPayError as exc:
        mode = "non_configure"
        base = None
        configured = False
        error = str(exc)
    return {
        "configured": configured,
        "environment": mode,
        "api_base": base,
        "webhook_secret_configured": bool(os.environ.get("SASPAY_WEBHOOK_SECRET", "").strip()),
        "error": error,
    }


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {secret_key()}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "DarkCodex/2 SasPay-Integration",
    }


def _message_erreur(body: Any, code: int) -> str:
    if isinstance(body, dict):
        erreur = body.get("error", body)
        if isinstance(erreur, dict):
            texte = erreur.get("message") or erreur.get("code") or erreur.get("detail")
            if texte:
                return str(texte)[:240]
        if isinstance(erreur, str):
            return erreur[:240]
    return f"HTTP {code}"


def _donnees(body: Any) -> Any:
    """Décode l'enveloppe officielle {success, data, code} et les réponses brutes."""
    if isinstance(body, dict) and "success" in body:
        if body.get("success") is not True:
            raise SasPayError(f"SasPay : {_message_erreur(body, int(body.get('code') or 400))}")
        if "data" not in body:
            raise SasPayError("Réponse SasPay invalide : champ data absent.")
        return body["data"]
    return body


def _appel(
    methode: str,
    chemin: str,
    payload: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> Any:
    method = methode.upper()
    if not chemin.startswith("/") or ".." in chemin.split("/"):
        raise SasPayError("Chemin API SasPay invalide.")
    url = f"{api_base()}{chemin}"
    retries = 2 if method == "GET" else 0
    last_error = "erreur inconnue"
    for attempt in range(retries + 1):
        session = requests.Session()
        # Évite qu'un proxy injecté dans l'environnement Render/Termux renvoie
        # une page HTML 403 avant que la requête n'atteigne SasPay.
        session.trust_env = os.environ.get("SASPAY_USE_SYSTEM_PROXY", "").strip().lower() in {"1", "true", "yes"}
        try:
            response = session.request(
                method,
                url,
                headers=_headers(),
                json=payload,
                params=params,
                timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
            )
        except requests.RequestException as exc:
            last_error = f"réseau ({type(exc).__name__})"
            if method == "GET" and attempt < retries:
                time.sleep(0.4 * (attempt + 1))
                continue
            raise SasPayError(f"SasPay injoignable : {last_error}.") from exc
        finally:
            session.close()

        try:
            body = response.json()
        except ValueError:
            body = None
        if response.status_code in RETRYABLE_STATUS and method == "GET" and attempt < retries:
            retry_after = response.headers.get("Retry-After", "")
            try:
                delay = min(3.0, max(0.25, float(retry_after)))
            except (TypeError, ValueError):
                delay = 0.4 * (attempt + 1)
            time.sleep(delay)
            continue
        if not response.ok:
            detail = _message_erreur(body, response.status_code)
            if body is None:
                detail = f"réponse non JSON (HTTP {response.status_code})"
            raise SasPayError(f"SasPay a refusé la requête : {detail}.")
        if body is None:
            raise SasPayError("SasPay a renvoyé une réponse non JSON.")
        return _donnees(body)
    raise SasPayError(f"SasPay temporairement indisponible : {last_error}.")


def lister_transactions(*, status: str = "", search: str = "", page_size: int = 50, cursor: str = "") -> dict[str, Any]:
    """Historique marchand SasPay, paginé par curseur."""
    params: dict[str, Any] = {"page_size": max(1, min(int(page_size), 200))}
    if status:
        valeur = status.upper()
        if valeur not in {"PENDING", "SUCCESS", "FAILED", "CANCELLED"}:
            raise SasPayError("Filtre de statut invalide.")
        params["status"] = valeur
    if search:
        params["search"] = str(search)[:120]
    if cursor:
        params["cursor"] = str(cursor)[:2000]
    result = _appel("GET", "/transactions/", params=params)
    return result if isinstance(result, dict) else {"results": result if isinstance(result, list) else []}


def lister_soldes() -> dict[str, Any]:
    result = _appel("GET", "/merchant-balances/", params={"page_size": 100})
    return result if isinstance(result, dict) else {"results": result if isinstance(result, list) else []}


def mes_tarifs() -> Any:
    return _appel("GET", "/pricing/my-rates/")


def lister_pays() -> Any:
    return _appel("GET", "/countries/")


def tester_connexion() -> dict[str, Any]:
    """Vérifie réellement la clé avec une route marchand authentifiée."""
    rates = mes_tarifs()
    countries = lister_pays()
    rate_rows = rates if isinstance(rates, list) else []
    country_rows = countries if isinstance(countries, list) else []
    return {
        "ok": True,
        "environment": environnement(),
        "pays_disponibles": len(country_rows),
        "reseaux_configures": len(rate_rows),
        "benin_disponible": any(str(row.get("country_code") or row.get("iso_code") or "").upper() == PAYS for row in rate_rows + country_rows if isinstance(row, dict)),
    }


def _montant_decimal(montant: int | Decimal | str) -> str:
    try:
        value = Decimal(str(montant)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise SasPayError("Montant SasPay invalide.") from exc
    if not value.is_finite() or value <= 0:
        raise SasPayError("Le montant SasPay doit être positif.")
    return format(value, ".2f")


def creer_session(
    *,
    montant: int | Decimal | str,
    description: str,
    email: str,
    nom: str,
    return_url: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Crée un checkout hébergé. Cette route n'accepte pas Idempotency-Key."""
    payload: dict[str, Any] = {
        "amount": _montant_decimal(montant),
        "currency": DEVISE,
        "country": PAYS,
        "description": str(description)[:255],
        "customer_email": str(email).strip(),
        "customer_name": str(nom).strip(),
        "metadata": metadata or {},
    }
    if return_url:
        parsed = urlparse(return_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise SasPayError("SASPAY_RETURN_URL doit être une URL HTTPS valide.")
        payload["return_url"] = return_url
    session = _appel("POST", "/checkout-sessions/", payload)
    if not isinstance(session, dict) or not session.get("id") or not session.get("checkout_url"):
        raise SasPayError("Réponse SasPay incomplète (id ou checkout_url absent).")
    checkout_url = urlparse(str(session["checkout_url"]))
    if checkout_url.scheme != "https" or checkout_url.hostname != "pay.saspay.me":
        raise SasPayError("SasPay a renvoyé une URL de paiement non autorisée.")
    return session


def lire_session(session_id: str) -> dict[str, Any]:
    return _appel("GET", f"/checkout-sessions/{session_id}/")


def statut_session(session_id: str) -> dict[str, Any]:
    return _appel("GET", f"/checkout-sessions/{session_id}/status/")


def est_paye(statut: dict[str, Any]) -> bool:
    return (
        str(statut.get("status") or "").upper() == "PAID"
        and str(statut.get("transaction_status") or "").upper() == "SUCCESS"
    )


def meme_montant(valeur: Any, attendu: int) -> bool:
    try:
        return Decimal(str(valeur)) == Decimal(int(attendu))
    except (InvalidOperation, ValueError, TypeError):
        return False


def webhook_secret() -> str:
    secret = os.environ.get("SASPAY_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise SasPayError("SASPAY_WEBHOOK_SECRET manquante dans Render.")
    return secret


def verifier_signature(
    corps_brut: bytes,
    signature: str,
    horodatage: str,
    secret: str,
    maintenant: float | None = None,
) -> bool:
    """Vérifie l'âge (5 min) et HMAC-SHA256(timestamp + '.' + corps brut)."""
    try:
        ts = int(horodatage)
    except (TypeError, ValueError):
        return False
    now = time.time() if maintenant is None else maintenant
    if abs(now - ts) > WEBHOOK_TOLERANCE_SECONDS:
        return False
    signe = f"{horodatage}.".encode() + corps_brut
    attendu = hmac.new(secret.encode(), signe, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, (signature or "").strip().lower())
