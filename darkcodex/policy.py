"""Garde-fous déterministes pour les actions sensibles de DarkCodex.

Cette couche complète les instructions du modèle : elle ne dépend pas de son
jugement et force une confirmation utilisateur pour les effets de bord sensibles.
"""
from __future__ import annotations

import re
from pathlib import Path

_SENSITIVE_COMMANDS: tuple[tuple[str, str], ...] = (
    (r"\\b(rm|rmdir|del|erase|unlink)\\b", "suppression ou déplacement destructif de fichiers"),
    (r"\\b(find\\s+.+\\s+-delete)\\b", "suppression de fichiers par recherche"),
    (r"\\bgit\\s+(push|pull|commit|merge|rebase|cherry-pick|tag)\\b", "modification ou publication de l'historique Git"),
    (r"\\b(sudo|su)\\b", "élévation de privilèges"),
    (r"\\b(chmod|chown|setfacl|mount|umount)\\b", "modification des permissions ou du système"),
    (r"\\b(systemctl|service|kill|pkill|killall|shutdown|reboot|halt)\\b", "action sur un service ou un processus système"),
    (r"\\b(pip|pip3|npm|npx|pnpm|yarn|apt|apt-get|dnf|yum|brew)\\s+(install|uninstall|remove|upgrade)\\b", "installation ou suppression de logiciels pouvant exécuter du code"),
    (r"\\b(curl|wget)\\b.*(\\|\\s*(sh|bash|zsh)|\\|\\s*python)", "exécution d'un script téléchargé depuis le réseau"),
    (r"\\b(docker|podman)\\s+(run|exec|rm|stop|compose)\\b", "action sur un conteneur ou un service"),
    (r"\\b(kubectl|terraform)\\s+(apply|delete|destroy| taint)\\b", "modification d'une infrastructure distante"),
    (r"\\b(drop\\s+(table|database|schema)|truncate\\s+table|delete\\s+from|alter\\s+table)\\b", "modification destructive d'une base de données"),
)

_SENSITIVE_NAMES = {
    "auth.json", "credentials", "credentials.json", "secrets.json",
    "id_rsa", "id_ed25519", ".npmrc", ".pypirc",
}
_SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}


def classifier_commande(command: str) -> tuple[str, str]:
    """Retourne ('sûre', '') ou ('sensible', raison).

    Les commandes déjà interdites par agent_terminal restent refusées avant
    d'atteindre cette classification.
    """
    value = (command or "").strip().lower()
    if not value:
        return "sûre", ""
    for pattern, reason in _SENSITIVE_COMMANDS:
        if re.search(pattern, value, flags=re.IGNORECASE):
            return "sensible", reason
    return "sûre", ""


def fichier_sensible(path: Path) -> bool:
    """Détecte les fichiers secrets/identifiants à protéger dans tous les agents."""
    target = Path(path)
    name = target.name.lower()
    parts = {part.lower() for part in target.parts}
    if name.startswith(".env") or name in _SENSITIVE_NAMES:
        return True
    if target.suffix.lower() in _SENSITIVE_SUFFIXES:
        return True
    if any("secret" in part or "credential" in part for part in parts):
        return True
    return False
