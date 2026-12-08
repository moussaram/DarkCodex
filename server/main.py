"""API DarkCodex — FastAPI.

Endpoints :
  POST /device/code         génère un code de connexion terminal
  GET  /device/verify       le terminal poll toutes les 5 s
  POST /device/confirm      le site web confirme le code
  GET  /verify-token        contrôle du token au lancement du CLI
  POST /chat                envoi d'un message à Gemini + décompte des tokens
  GET  /solde               solde du compte
  POST /paiement/creer      crée une page de paiement SasPay pour un plan
  POST /confirmer-paiement  vérifie le paiement auprès de SasPay puis crédite les tokens
  POST /webhooks/saspay     notifications signées de SasPay
  GET  /device              page web/device.html
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import hmac
import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
CORE_DIR = Path(__file__).resolve().parent.parent / "core"
PHOTO_FONDATEUR = CORE_DIR / "file_00000000c40082109570725580059912.png"


def _load_env(path: Path | None = None) -> None:
    """Charge server/.env si présent (ne surcharge jamais une variable déjà définie)."""
    env_path = path or Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env()

try:  # exécution comme package (uvicorn server.main:app)
    from . import device, gemini, saspay, memory_api
except ImportError:  # exécution depuis server/ (uvicorn main:app)
    import device, gemini, saspay, memory_api  # type: ignore[no-redef]

try:  # la version du dépôt déployé = dernière version disponible
    from darkcodex import __version__ as VERSION_DEPOT
except ImportError:
    VERSION_DEPOT = "0.0.0"

app = FastAPI(title="DarkCodex API", version="2.0")

# Déclaration directe pour conserver la compatibilité avec les outils/tests
# qui inspectent app.routes et pour garder une documentation OpenAPI classique.
@app.post("/memory/sync", tags=["memory"])
def memory_sync(payload: memory_api.MemorySyncIn, authorization: str | None = Header(None)) -> Any:
    return memory_api.sync_memory(payload, authorization)


@app.get("/memory/pull", tags=["memory"])
def memory_pull(since: str | None = None, limit: int = 100,
                authorization: str | None = Header(None)) -> Any:
    return memory_api.pull_memory(since=since, limit=limit, authorization=authorization)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Webhook-Signature",
        "X-Webhook-Timestamp",
        "X-Webhook-Event",
    ],
)

logger = logging.getLogger("darkcodex.server")
DEVICE_PAGE = device.DEVICE_PAGE_URL

# Délai entre deux rattrapages automatiques (0 = désactivé)
RECONCILIATION_SECONDES = int(os.environ.get("DARKCODEX_RECONCILIATION_SECONDS", "600"))


class DeviceConfirmIn(BaseModel):
    code: str
    token: str | None = None


class ChatIn(BaseModel):
    message: str
    historique: list[dict[str, Any]] | None = None


class PaiementCreerIn(BaseModel):
    plan: str


class PaiementIn(BaseModel):
    session_id: str | None = None


# ── Helpers ────────────────────────────────────────────────────


def _bearer(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="Token manquant.")
    value = authorization.strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if not value:
        raise HTTPException(status_code=401, detail="Token manquant.")
    return value


def _utilisateur(authorization: str | None) -> dict[str, Any]:
    token = _bearer(authorization)
    try:
        session = device.verifier_token(token)
    except RuntimeError as exc:  # Supabase non configuré / hors ligne
        raise HTTPException(status_code=503, detail=f"Service indisponible: {exc}") from exc
    if not session:
        raise HTTPException(status_code=401, detail="Token invalide ou expiré.")
    return {**session, "token": token}


def _erreur(exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"Service indisponible: {exc}"})


# ── 1. Générer le code device ──────────────────────────────────


@app.post("/device/code")
def device_code() -> Any:
    try:
        device.nettoyer_codes_expires()
        code = device.creer_code_unique()
    except Exception as exc:  # Supabase en erreur / non configuré
        return _erreur(exc)
    return {"code": code, "lien": DEVICE_PAGE, "expire_dans": device.CODE_TTL_SECONDS}


# ── 2. Vérifier le code (polling du terminal) ──────────────────


@app.get("/device/verify")
def device_verify(code: str = Query(...)) -> Any:
    try:
        return device.verifier_code(code)
    except Exception as exc:
        return _erreur(exc)


# ── 3. Confirmer le code depuis le site web ────────────────────


@app.post("/device/confirm")
def device_confirm(payload: DeviceConfirmIn, authorization: str | None = Header(None)) -> Any:
    token = payload.token or _bearer(authorization)
    try:
        session = device.verifier_token(token)
    except RuntimeError as exc:
        return _erreur(exc)
    if not session:
        raise HTTPException(status_code=401, detail="Token invalide ou expiré.")
    try:
        if not device.code_en_attente(payload.code):
            raise HTTPException(status_code=404, detail="Code expiré ou introuvable.")
        # Le terminal reçoit son PROPRE jeton longue durée, jamais le jeton du navigateur.
        jeton_appareil = device.creer_appareil(session["user_id"], session["email"], session["nom"])
        try:
            ok = device.confirmer_code(payload.code, session["user_id"], jeton_appareil)
        except Exception:
            device.revoquer_appareil(jeton_appareil)
            raise
        if not ok:
            device.revoquer_appareil(jeton_appareil)
            raise HTTPException(status_code=404, detail="Code expiré ou introuvable.")
    except HTTPException:
        raise
    except Exception as exc:
        return _erreur(exc)
    return {
        "status": "confirme",
        "message": "Terminal connecté avec succès !",
        "email": session["email"],
        "nom": session["nom"],
    }


@app.post("/logout")
def logout(authorization: str | None = Header(None)) -> Any:
    """Révoque le jeton d'appareil du terminal qui appelle."""
    token = _bearer(authorization)
    try:
        return {"revoque": device.revoquer_appareil(token)}
    except Exception as exc:
        return _erreur(exc)


# ── 4. Vérifier le token au lancement ──────────────────────────


@app.get("/verify-token")
def verify_token(authorization: str | None = Header(None)) -> dict[str, Any]:
    session = _utilisateur(authorization)
    return {
        "user_id": session["user_id"],
        "email": session["email"],
        "nom": session["nom"],
        "tokens_solde": session["tokens_solde"],
        "tokens_utilises": session["tokens_utilises"],
        "plan": session["plan"],
    }


# ── 5. Chat via Gemini + décompte des tokens ───────────────────


@app.post("/chat")
def chat(payload: ChatIn, authorization: str | None = Header(None)) -> Any:
    session = _utilisateur(authorization)
    user_id = session["user_id"]
    solde = int(session["tokens_solde"] or 0)
    if solde <= 0:
        raise HTTPException(
            status_code=402,
            detail={
                "status": "solde_insuffisant",
                "tokens_solde": 0,
                "plan": session["plan"],
                "message": "Vos tokens gratuits sont épuisés.",
            },
        )

    try:
        reponse, tokens_utilises = gemini.appeler_gemini(
            payload.message, payload.historique, user_id, budget_tokens=solde
        )
    except gemini.GeminiQuotaError as exc:
        raise HTTPException(
            status_code=402,
            detail={
                "status": "solde_insuffisant",
                "tokens_solde": solde,
                "plan": session["plan"],
                "message": str(exc),
            },
        ) from exc
    except gemini.GeminiError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    tokens_utilises = max(0, int(tokens_utilises))
    try:
        profil = device.debiter_profil(user_id, tokens_utilises)
    except Exception:
        # Gemini a déjà répondu : on ne perd pas la réponse, mais on journalise.
        logger.exception("Débit de %s tokens échoué pour %s", tokens_utilises, user_id)
        profil = {}

    nouveau_solde = int(profil.get("tokens_solde", max(0, solde - tokens_utilises)) or 0)
    plan = str(profil.get("plan") or session.get("plan") or "gratuit")

    return {
        "reponse": reponse,
        "tokens_utilises": tokens_utilises,
        "solde_restant": nouveau_solde,
        "plan": plan,
    }


# ── 6. Solde ───────────────────────────────────────────────────


@app.get("/solde")
def solde(authorization: str | None = Header(None)) -> dict[str, Any]:
    session = _utilisateur(authorization)
    return {
        "tokens_solde": session["tokens_solde"],
        "tokens_utilises": session["tokens_utilises"],
        "plan": session["plan"],
    }


@app.get("/profil")
def profil(authorization: str | None = Header(None)) -> dict[str, Any]:
    """Informations du compte connecté (jamais celles d'un autre)."""
    session = _utilisateur(authorization)
    lignes = device.lire_profil(session["user_id"]) or {}
    return {
        "user_id": session["user_id"],
        "email": str(lignes.get("email") or session["email"]),
        "nom": str(lignes.get("nom") or session["nom"] or ""),
        "plan": str(lignes.get("plan") or session["plan"]),
        "tokens_solde": int(lignes.get("tokens_solde") or session["tokens_solde"] or 0),
        "tokens_utilises": int(lignes.get("tokens_utilises") or session["tokens_utilises"] or 0),
        "date_inscription": lignes.get("date_inscription") or session.get("date_inscription"),
        "email_verifie": session.get("email_verifie"),
        "code_parrainage": lignes.get("code_parrainage") or None,
    }


@app.get("/achats")
def achats(authorization: str | None = Header(None)) -> Any:
    """Historique des achats : montant, dates, statut et référence du paiement."""
    session = _utilisateur(authorization)
    user_id = session["user_id"]
    try:
        lignes = device.lister_achats(user_id)
        paiements = device.paiements_de(user_id, limite=100)
    except Exception as exc:
        return _erreur(exc)
    statuts = {str(p.get("session_id") or ""): p for p in paiements}
    historique = []
    for ligne in lignes:
        reference = str(ligne.get("transaction_id") or "")
        paiement = statuts.get(reference, {})
        historique.append(
            {
                "plan": ligne.get("plan"),
                "tokens_ajoutes": int(ligne.get("tokens_ajoutes") or 0),
                "montant_fcfa": int(ligne.get("montant_fcfa") or 0),
                "date_achat": ligne.get("date_achat"),
                "reference": reference,
                # Un achat inscrit n'est pas encore payé : on lit l'état RÉEL du paiement.
                "statut": str(paiement.get("statut") or "en_attente"),
                "date_paiement": paiement.get("credite_a") or paiement.get("cree_a"),
            }
        )
    return {"achats": historique}


@app.get("/appareils")
def appareils(authorization: str | None = Header(None)) -> Any:
    """Appareils connectés au compte (terminal inclus) — sans empreinte de jeton."""
    session = _utilisateur(authorization)
    try:
        lignes = device.lister_appareils(session["user_id"])
        courant = device.appareil_de_token(session["token"]) or {}
    except Exception as exc:
        return _erreur(exc)
    id_courant = str(courant.get("id") or "")
    return {
        "appareils": [
            {**ligne, "courant": str(ligne.get("id") or "") == id_courant}
            for ligne in lignes
        ]
    }


class AppareilRevoquerIn(BaseModel):
    id: str


@app.post("/appareils/revoquer")
def appareil_revoquer(payload: AppareilRevoquerIn, authorization: str | None = Header(None)) -> Any:
    """Révoque un appareil DU compte connecté (jamais celui d'autrui)."""
    session = _utilisateur(authorization)
    appareil_id = (payload.id or "").strip()
    if not appareil_id:
        raise HTTPException(status_code=400, detail="Identifiant d'appareil manquant.")
    try:
        revoque = device.revoquer_appareil_de(session["user_id"], appareil_id)
    except Exception as exc:
        return _erreur(exc)
    if not revoque:
        raise HTTPException(status_code=404, detail="Appareil introuvable.")
    return {"revoque": True, "id": appareil_id}


# ── 7. Paiements SasPay ────────────────────────────────────────
#
# Flux sûr : c'est LE SERVEUR qui fixe le montant (table plans) et qui lie la
# session de paiement à l'utilisateur connecté. Le client ne peut donc ni
# choisir un prix, ni réclamer le paiement d'un autre.


@app.post("/paiement/creer")
def paiement_creer(payload: PaiementCreerIn, authorization: str | None = Header(None)) -> Any:
    session = _utilisateur(authorization)
    user_id = session["user_id"]
    try:
        plan = device.lire_plan(payload.plan)
    except Exception as exc:
        return _erreur(exc)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan inconnu.")
    tokens = int(plan.get("tokens") or 0)
    prix = int(plan.get("prix_fcfa") or 0)
    if prix <= 0 or tokens <= 0:
        raise HTTPException(status_code=400, detail="Ce plan n'est pas payant.")
    email = str(session.get("email") or "").strip()
    if not email:
        raise HTTPException(status_code=400, detail="Aucun email sur le compte.")
    nom = str(session.get("nom") or "").strip() or email.split("@")[0] or "Client"

    try:
        checkout = saspay.creer_session(
            montant=prix,
            description=f"DarkCodex - plan {plan['nom']}",
            email=email,
            nom=nom,
            return_url=(
                os.environ.get("SASPAY_RETURN_URL", "").strip()
                or device.PUBLIC_URL + "/abonnements?retour=1"
            ),
            metadata={"user_id": user_id, "plan": plan["nom"]},
        )
        device.creer_paiement(user_id, plan["nom"], tokens, prix, str(checkout["id"]))
    except Exception as exc:
        return _erreur(exc)

    return {
        "session_id": str(checkout["id"]),
        "checkout_url": checkout["checkout_url"],
        "montant": prix,
        "devise": saspay.DEVISE,
        "plan": plan["nom"],
    }


def _traiter_paiement(paiement: dict[str, Any]) -> dict[str, Any]:
    """Vérifie auprès de SasPay puis crédite les tokens, UNE seule fois."""
    session_id = str(paiement["session_id"])
    user_id = str(paiement["user_id"])
    plan = str(paiement["plan"])
    tokens = int(paiement["tokens"])
    prix = int(paiement["montant_fcfa"])

    statut_local = str(paiement.get("statut") or "")
    if statut_local == "credite":
        return {"status": "deja_credite", "tokens_ajoutes": 0, "plan": plan}
    if statut_local != "en_attente":
        raise HTTPException(status_code=409, detail={"status": "paiement_bloque", "etat": statut_local})

    # 1. L'état réel du paiement, revérifié par SasPay (jamais notre mémoire).
    statut = saspay.statut_session(session_id)
    if not saspay.est_paye(statut):
        etat = str(statut.get("status") or "inconnu").lower()
        raise HTTPException(status_code=402, detail={"status": "paiement_non_valide", "etat": etat})

    # 2. Le montant, la devise et la commande doivent correspondre à ce qu'on a créé.
    details = saspay.lire_session(session_id)
    meta = details.get("metadata") if isinstance(details.get("metadata"), dict) else {}
    coherent = (
        saspay.meme_montant(details.get("amount"), prix)
        and str(details.get("currency") or "").upper() == saspay.DEVISE
        and (not meta.get("user_id") or str(meta["user_id"]) == user_id)
        and (not meta.get("plan") or str(meta["plan"]) == plan)
    )
    if not coherent:
        logger.error("Paiement %s incohérent avec la commande (montant/devise/métadonnées).", session_id)
        device.marquer_anomalie(session_id)
        raise HTTPException(status_code=409, detail={"status": "paiement_incoherent"})

    # 3. Réservation atomique : un seul appel gagne, les autres voient « déjà crédité ».
    if not device.reserver_paiement(session_id):
        return {"status": "deja_credite", "tokens_ajoutes": 0, "plan": plan}
    try:
        profil = device.crediter_profil(user_id, tokens, plan)
    except Exception:
        device.liberer_paiement(session_id)  # rien n'a été crédité : on pourra réessayer
        raise
    try:
        device.enregistrer_achat(user_id, plan, tokens, prix, session_id)
    except Exception:  # l'historique ne doit jamais annuler un crédit déjà fait
        logger.exception("Achat %s crédité mais non enregistré dans achats.", session_id)

    return {
        "status": "confirme",
        "plan": plan,
        "tokens_ajoutes": tokens,
        "tokens_solde": int(profil.get("tokens_solde") or 0),
    }


@app.post("/confirmer-paiement")
def confirmer_paiement(payload: PaiementIn, authorization: str | None = Header(None)) -> Any:
    session = _utilisateur(authorization)
    session_id = (payload.session_id or "").strip()
    try:
        if session_id:
            paiement = device.lire_paiement(session_id)
        else:
            paiement = device.dernier_paiement(session["user_id"])
    except Exception as exc:
        return _erreur(exc)
    # Même réponse si la session n'existe pas ou appartient à quelqu'un d'autre.
    if not paiement or str(paiement.get("user_id")) != session["user_id"]:
        raise HTTPException(status_code=404, detail="Paiement introuvable.")
    try:
        return _traiter_paiement(paiement)
    except HTTPException:
        raise
    except Exception as exc:
        return _erreur(exc)


def _reconcilier(limite: int = 30) -> dict[str, Any]:
    """Rattrape les paiements payés mais pas encore crédités."""
    credites = 0
    for paiement in device.paiements_en_attente(limite=limite):
        try:
            resultat = _traiter_paiement(paiement)
        except HTTPException:
            continue  # pas encore payé, ou incohérent : déjà journalisé
        except Exception:
            logger.exception("Réconciliation du paiement %s échouée.", paiement.get("session_id"))
            continue
        if resultat.get("status") == "confirme":
            credites += 1
    return {"ok": True, "credites": credites}


def _session_id_du_webhook(evenement: dict[str, Any]) -> str:
    """Retourne une session checkout uniquement si le payload la fournit.

    Dans le format documenté SasPay, data.id est l'identifiant de transaction,
    pas le checkout-session ID utilisé par DarkCodex. Ne jamais les confondre.
    Le rapprochement sans session se fait par réconciliation et vérification
    du statut réel de chaque checkout auprès de SasPay.
    """
    data = evenement.get("data") if isinstance(evenement.get("data"), dict) else {}
    for objet in (evenement, data):
        for cle in ("session_id", "checkout_session_id", "checkout_session"):
            valeur = objet.get(cle)
            if isinstance(valeur, dict):
                valeur = valeur.get("id")
            if valeur:
                return str(valeur)
    return ""


@app.api_route("/webhooks/saspay", methods=["GET", "HEAD"], include_in_schema=False)
def verifier_endpoint_webhook_saspay() -> dict[str, Any]:
    """SasPay peut sonder l'URL lors de sa création : cette vérification est sans effet."""
    return {"ok": True, "service": "DarkCodex", "webhook": "ready"}


@app.post("/webhooks/saspay")
async def webhook_saspay(request: Request) -> Any:
    """Notification SasPay.

    Les sondes de configuration non signées sont acquittées sans traitement.
    Tout événement de paiement réel exige toujours une signature HMAC valide
    sur le corps brut et un timestamp récent.
    """
    corps = await request.body()
    signature = request.headers.get("X-Webhook-Signature", "").strip()
    horodatage = request.headers.get("X-Webhook-Timestamp", "").strip()

    try:
        evenement = json.loads(corps) if corps else {}
    except ValueError as exc:
        # Certains contrôles d'URL envoient un corps vide/non JSON sans signature.
        if not signature and not horodatage:
            return {"ok": True, "verification": True}
        raise HTTPException(status_code=400, detail="Corps JSON invalide.") from exc

    type_evenement = (
        evenement.get("event")
        if isinstance(evenement, dict)
        else request.headers.get("X-Webhook-Event", "").strip()
    )
    est_evenement_paiement = type_evenement == "transaction.success"

    # SasPay envoie explicitement "webhook.test" pour tester l'intégration.
    # Cet événement ne déclenche aucun paiement ni crédit : on l'acquitte
    # avant la vérification HMAC afin que le test de configuration fonctionne
    # même lorsque SasPay vient juste de générer le signing_secret.
    if type_evenement == "webhook.test":
        logger.info("Événement de test SasPay reçu.")
        return {"ok": True, "event": "webhook.test"}

    # Une sonde vide/non signée est sans effet métier et peut être acquittée.
    # Un véritable événement transaction.success reste toujours signé.
    if not signature and not horodatage:
        if not est_evenement_paiement:
            return {"ok": True, "verification": True}
        raise HTTPException(status_code=403, detail="Signature webhook manquante.")

    if not signature or not horodatage:
        raise HTTPException(status_code=403, detail="Signature webhook incomplète.")

    try:
        secret = saspay.webhook_secret()
    except saspay.SasPayError as exc:
        return _erreur(exc)
    if not saspay.verifier_signature(corps, signature, horodatage, secret):
        raise HTTPException(status_code=403, detail="Signature invalide.")

    if not isinstance(evenement, dict):
        raise HTTPException(status_code=400, detail="Enveloppe webhook invalide.")

    # Les autres événements documentés (ex. wallet_transfer.completed) ne
    # concernent pas les abonnements DarkCodex : ils sont acquittés sans effet.
    if evenement.get("event") != "transaction.success":
        return {"ok": True, "ignored": True, "credites": 0}

    data = evenement.get("data")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Champ data invalide.")

    # Contrôle de cohérence du format officiel transaction.success.
    # data.id est l'ID de transaction SasPay, pas le session_id checkout.
    if not data.get("id") or not data.get("reference"):
        raise HTTPException(status_code=400, detail="Identifiant ou référence de transaction manquant.")
    if str(data.get("status") or "").upper() != "SUCCESS":
        return {"ok": True, "ignored": True, "credites": 0}

    logger.info(
        "Webhook SasPay transaction.success reçu : id=%s, reference=%s, devise=%s",
        str(data.get("id"))[:12],
        str(data.get("reference"))[:40],
        str(data.get("currency") or "")[:8],
    )
    session_id = _session_id_du_webhook(evenement)
    if session_id:
        try:
            paiement = await run_in_threadpool(device.lire_paiement, session_id)
            if paiement:
                resultat = await run_in_threadpool(_traiter_paiement, paiement)
                return {"ok": True, "credites": 1 if resultat.get("status") == "confirme" else 0}
        except HTTPException:
            pass  # pas encore payé côté SasPay : on retombe sur le rattrapage
        except Exception as exc:  # noqa: BLE001
            return _erreur(exc)
    try:
        return await run_in_threadpool(_reconcilier, 30)
    except Exception as exc:
        return _erreur(exc)  # 503 : SasPay réessaiera plus tard


# ── Pages du site, configuration publique, plans, version ──────

PAGES = {
    "/device": "device.html",
    "/connexion": "connexion.html",
    "/abonnements": "abonnements.html",
    "/compte": "compte.html",
    "/paiement/retour": "retour.html",
    "/installation": "installation.html",
    "/utilisation": "utilisation.html",
    "/faq": "faq.html",
    "/statut": "statut.html",
    "/legal": "legal.html",
    "/fonctionnalites": "fonctionnalites.html",
    "/fonctionnement": "fonctionnement.html",
    "/apropos": "apropos.html",
    "/formation": "formation.html",
    "/formation/manuel": "formation.html",
    "/fondateur": "fondateur.html",
}


@app.get("/media/fondateur", include_in_schema=False)
def media_photo_fondateur() -> FileResponse:
    if not PHOTO_FONDATEUR.is_file():
        raise HTTPException(status_code=404, detail="Photo du fondateur introuvable.")
    return FileResponse(PHOTO_FONDATEUR, media_type="image/png")


@app.get("/telecharger-photo-fondateur", include_in_schema=False)
def telecharger_photo_fondateur() -> FileResponse:
    if not PHOTO_FONDATEUR.is_file():
        raise HTTPException(status_code=404, detail="Photo du fondateur introuvable.")
    return FileResponse(
        PHOTO_FONDATEUR,
        media_type="image/png",
        filename="MOUSSA-RAM-fondateur-DarkCodex.png",
    )


@app.get("/telecharger-manuel-darkcodex", include_in_schema=False)
def telecharger_manuel_darkcodex() -> Response:
    """Télécharge le livre de formation complet au format PDF."""
    manuel = Path(__file__).resolve().parent.parent / "docs" / "MANUEL_COMPLET_FORMATION_DARKCODEX.md"
    if not manuel.is_file():
        raise HTTPException(status_code=404, detail="Manuel de formation introuvable.")
    try:
        try:
            from .manual_pdf import generer_manuel_pdf
        except ImportError:
            from manual_pdf import generer_manuel_pdf  # type: ignore[no-redef]
        contenu = generer_manuel_pdf(manuel.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.exception("Génération du PDF de formation impossible.")
        raise HTTPException(status_code=500, detail="Impossible de générer le manuel PDF.") from exc
    return Response(
        content=contenu,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="MANUEL-COMPLET-FORMATION-DARKCODEX.pdf"'},
    )


def _servir_page(nom_fichier: str) -> HTMLResponse:
    page = WEB_DIR / nom_fichier
    if not page.exists():
        raise HTTPException(status_code=404, detail="Page introuvable.")
    html = page.read_text(encoding="utf-8")
    # Force le rechargement des ressources partagées après une mise à jour du design.
    html = html.replace('/static/site.css"', '/static/site.css?v=20261207-3"')
    html = html.replace('/static/nav.js"', '/static/nav.js?v=20261207-3"')
    # Menu, pied de page et style communs : ajoutés si la page ne les charge pas déjà.
    if "/static/nav.js" not in html:
        html = html.replace("</head>", '  <script src="/static/nav.js" defer></script>\n</head>', 1)
    if "/static/site.css" not in html:
        html = html.replace(
            "</head>", '  <link rel="stylesheet" href="/static/site.css">\n</head>', 1
        )
    if "<footer" not in html:
        html = html.replace(
            "</body>",
            '  <footer class="pied"><p>DarkCodex — assistant IA en terminal · '
            '<a href="/abonnements">Tarifs</a> · <a href="/faq">FAQ</a> · '
            '<a href="/legal">Mentions légales</a></p></footer>\n</body>',
            1,
        )
    return HTMLResponse(html)


def _creer_route_page(nom_fichier: str):
    def route() -> HTMLResponse:
        return _servir_page(nom_fichier)
    return route


for _chemin, _fichier in PAGES.items():
    app.add_api_route(_chemin, _creer_route_page(_fichier), methods=["GET"], include_in_schema=False)


def _cle_publique_valide(cle: str) -> bool:
    """Vrai seulement pour une clé « anon / publishable » (jamais service_role / secret)."""
    if cle.startswith("sb_secret_"):
        return False
    if cle.startswith("sb_publishable_"):
        return True
    try:
        charge = cle.split(".")[1]
        charge += "=" * (-len(charge) % 4)
        return json.loads(base64.urlsafe_b64decode(charge)).get("role") == "anon"
    except (IndexError, ValueError):
        return False


@app.get("/config", include_in_schema=False)
def config_publique() -> dict[str, str]:
    """Valeurs publiques lues par les pages web (la clé anon est faite pour être publique)."""
    url = os.environ.get("SUPABASE_URL", "").strip()
    cle = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not url or not cle:
        raise HTTPException(status_code=503, detail="SUPABASE_URL / SUPABASE_ANON_KEY manquants.")
    if not _cle_publique_valide(cle):
        raise HTTPException(status_code=503, detail="SUPABASE_ANON_KEY doit être la clé anon (publique).")
    return {"supabase_url": url, "supabase_anon_key": cle}


def _verifier_admin_saspay(token: str | None) -> None:
    attendu = os.environ.get("SASPAY_ADMIN_TOKEN", "").strip()
    if not attendu:
        raise HTTPException(status_code=503, detail="SASPAY_ADMIN_TOKEN non configuré dans Render.")
    if not token or not hmac.compare_digest(token, attendu):
        raise HTTPException(status_code=401, detail="Accès administrateur refusé.")


@app.get("/admin/saspay/diagnostic")
def saspay_diagnostic(x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token")) -> Any:
    """Diagnostic privé : aucune clé ni secret n'est renvoyé."""
    _verifier_admin_saspay(x_saspay_admin_token)
    return saspay.configuration_publique_interne()


@app.get("/admin/saspay/test")
def saspay_test_connexion(x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token")) -> Any:
    """Teste la clé API en appelant les routes marchand SasPay."""
    _verifier_admin_saspay(x_saspay_admin_token)
    try:
        return saspay.tester_connexion()
    except saspay.SasPayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/admin/saspay/transactions")
def saspay_transactions(
    status: str = "",
    search: str = "",
    page_size: int = 50,
    cursor: str = "",
    x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token"),
) -> Any:
    _verifier_admin_saspay(x_saspay_admin_token)
    try:
        return saspay.lister_transactions(status=status, search=search, page_size=page_size, cursor=cursor)
    except saspay.SasPayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/admin/saspay/soldes")
def saspay_soldes(x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token")) -> Any:
    _verifier_admin_saspay(x_saspay_admin_token)
    try:
        return saspay.lister_soldes()
    except saspay.SasPayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/admin/saspay/tarifs")
def saspay_tarifs(x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token")) -> Any:
    _verifier_admin_saspay(x_saspay_admin_token)
    try:
        return saspay.mes_tarifs()
    except saspay.SasPayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/admin/saspay/pays")
def saspay_pays(x_saspay_admin_token: str | None = Header(None, alias="X-SasPay-Admin-Token")) -> Any:
    _verifier_admin_saspay(x_saspay_admin_token)
    try:
        return saspay.lister_pays()
    except saspay.SasPayError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/plans")
def plans() -> Any:
    try:
        return device.lister_plans()
    except Exception as exc:
        return _erreur(exc)


@app.get("/version")
def version() -> dict[str, str]:
    return {
        "latest": os.environ.get("DARKCODEX_LATEST_VERSION", "").strip() or VERSION_DEPOT,
        "minimum": os.environ.get("DARKCODEX_MIN_VERSION", "").strip() or "0.0.0",
        "url": os.environ.get("DARKCODEX_REPO_URL", "").strip()
        or "https://github.com/moussaram/DarkCodex",
        "notes": os.environ.get("DARKCODEX_RELEASE_NOTES", "").strip(),
    }


@app.get("/health", tags=["health"])
def health() -> dict[str, Any]:
    """Sonde publique minimale pour vérifier que la requête atteint FastAPI."""
    return {"ok": True, "service": "darkcodex-api", "version": VERSION_DEPOT}


@app.get("/", include_in_schema=False)
def racine() -> HTMLResponse:
    """Page d'accueil du site officiel."""
    return _servir_page("index.html")


# ── Parrainage ──────────────────────────────────────────────────
PARRAINAGE_REFUS = {
    "code_inconnu": (404, "Code de parrainage inconnu."),
    "code_personnel": (400, "Tu ne peux pas utiliser ton propre code."),
    "code_invalide": (400, "Ce code ne peut pas être utilisé."),
    "deja_parraine": (409, "Tu as déjà utilisé un code de parrainage."),
    "parrain_complet": (409, "Ce code a atteint son nombre maximum de filleuls."),
    "compte_trop_ancien": (403, "Le code de parrainage doit être utilisé dans les premiers jours du compte."),
    "profil_introuvable": (404, "Profil introuvable."),
}


def _entier_env(nom: str, defaut: int) -> int:
    try:
        return int(os.environ.get(nom, "").strip())
    except ValueError:
        return defaut


class ParrainageIn(BaseModel):
    code: str


@app.get("/parrainage")
def parrainage(authorization: str | None = Header(None)) -> Any:
    session = _utilisateur(authorization)
    try:
        code = device.obtenir_code_parrainage(session["user_id"])
        stats = device.stats_parrainage(session["user_id"])
    except Exception as exc:
        return _erreur(exc)
    return {"code": code, "bonus": _entier_env("PARRAINAGE_BONUS", 2000), **stats}


@app.post("/parrainage/utiliser")
def parrainage_utiliser(payload: ParrainageIn, authorization: str | None = Header(None)) -> Any:
    session = _utilisateur(authorization)
    code = payload.code.strip().upper()
    if not re.fullmatch(r"DK-[A-Z0-9]{6}", code):
        raise HTTPException(status_code=400, detail="Format de code invalide (exemple : DK-AB23CD).")
    bonus = _entier_env("PARRAINAGE_BONUS", 2000)
    try:
        resultat = device.utiliser_parrainage(
            session["user_id"], code, bonus,
            _entier_env("PARRAINAGE_MAX_FILLEULS", 20), _entier_env("PARRAINAGE_JOURS_MAX", 7),
        )
    except Exception as exc:
        return _erreur(exc)
    if resultat == "ok":
        return {"status": "ok", "tokens_ajoutes": bonus}
    if resultat in PARRAINAGE_REFUS:
        statut, message = PARRAINAGE_REFUS[resultat]
        raise HTTPException(status_code=statut, detail=message)
    return _erreur(RuntimeError("Réponse inattendue du parrainage."))


# ── Rattrapage périodique des paiements (problème 2) ───────────


async def _boucle_reconciliation() -> None:
    while True:
        await asyncio.sleep(RECONCILIATION_SECONDES)
        try:
            await run_in_threadpool(_reconcilier, 30)
        except Exception:  # noqa: BLE001
            logger.exception("Rattrapage périodique des paiements échoué.")


@app.on_event("startup")
async def _demarrer_reconciliation() -> None:
    if RECONCILIATION_SECONDES > 0:
        # On garde une référence pour que la tâche ne soit pas supprimée.
        app.state.tache_reconciliation = asyncio.create_task(_boucle_reconciliation())


# Fichiers statiques du site (auth.js, site.css) : à garder TOUT EN BAS du fichier.
if WEB_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")