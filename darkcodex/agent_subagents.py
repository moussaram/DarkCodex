"""Sous-agents spécialisés DarkCodex.

Les rôles sont des contextes spécialisés exécutés via le fournisseur IA configuré.
Ils partagent le même projet mais gardent des objectifs et sorties distincts.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import time
from pathlib import Path
from typing import Any

ROLES = {
    "architect": {
        "label": "Architecte logiciel",
        "goal": "Étudier l'architecture, les dépendances, les frontières de modules et proposer une conception cohérente.",
        "format": "Architecture actuelle, risques, proposition d'architecture, étapes de migration.",
    },
    "developer": {
        "label": "Développeur",
        "goal": "Proposer une implémentation concrète, maintenable et compatible avec les conventions du dépôt.",
        "format": "Fichiers concernés, changements proposés, extraits de code si utiles, points de vigilance.",
    },
    "tester": {
        "label": "Ingénieur QA",
        "goal": "Identifier les scénarios nominaux, limites, régressions et tests automatisés à ajouter.",
        "format": "Cas de test, résultats attendus, commandes de test, risques de régression.",
    },
    "debugger": {
        "label": "Débogueur",
        "goal": "Rechercher les causes racines probables et proposer un diagnostic reproductible.",
        "format": "Symptômes, hypothèses classées, vérifications, correctif recommandé.",
    },
    "reviewer": {
        "label": "Auditeur de code",
        "goal": "Examiner la qualité, la sécurité, les performances et la maintenabilité sans inventer de résultats d'exécution.",
        "format": "Constats classés par gravité, preuves dans le contexte, recommandations.",
    },
    "documenter": {
        "label": "Documentaliste technique",
        "goal": "Rédiger une documentation claire pour les développeurs et utilisateurs du projet.",
        "format": "Résumé, prérequis, procédure, exemples, dépannage.",
    },
}

def _save_report(cwd: Path, role: str, mission: str, output: str) -> Path:
    folder = cwd / ".darkcodex" / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = folder / f"{stamp}-{role}.md"
    path.write_text(
        f"# {ROLES[role]['label']}\n\n"
        f"Mission : {mission}\n\n"
        f"Date UTC : {stamp}\n\n{output.rstrip()}\n",
        encoding="utf-8",
    )
    return path

def ask_with_retry(ctx: Any, prompt: str, max_attempts: int = 3) -> tuple[int, str]:
    """Réessaie uniquement les erreurs IA transitoires ; aucune commande n'est relancée."""
    attempts = max(1, min(int(max_attempts), 3))
    transient_codes = {408, 425, 429, 500, 502, 503, 504}
    last_output = ""
    for attempt in range(attempts):
        try:
            code, output = ctx.ask(prompt)
        except (TimeoutError, ConnectionError, OSError) as exc:
            code, output = 503, f"{type(exc).__name__}: {exc}"
        last_output = output
        if code == 0 or code not in transient_codes or attempt + 1 >= attempts:
            return code, output
        time.sleep(0.5 * (2 ** attempt))
    return 1, last_output


def lister() -> list[tuple[str, str]]:
    return [(key, value["label"]) for key, value in ROLES.items()]

def executer(role: str, mission: str, ctx: Any, contexte_precedent: str = "") -> tuple[int, str]:
    key = (role or "").strip().lower()
    if key not in ROLES:
        return 2, "Rôle inconnu. Rôles disponibles : " + ", ".join(ROLES)
    mission = (mission or "").strip()
    if not mission:
        return 2, "Une mission est nécessaire."
    profile = ROLES[key]
    prompt = (
        f"Tu es le sous-agent DarkCodex : {profile['label']}.\n"
        f"Ta spécialité : {profile['goal']}\n"
        "Travaille uniquement à partir des éléments fournis. Distingue les faits, "
        "hypothèses et recommandations. Ne prétends jamais avoir exécuté des tests "
        "ou modifié des fichiers si ce n'est pas le cas.\n"
        f"Format attendu : {profile['format']}\n\n"
        f"Projet : {ctx.cwd}\n"
        f"Mission : {mission}\n"
        f"Conclusions des autres agents :\n{contexte_precedent[-10000:] or '(aucune)'}"
    )
    code, output = ask_with_retry(ctx, prompt)
    if code != 0:
        return code, output
    path = _save_report(ctx.cwd, key, mission, output)
    return 0, f"{output}\n\nRapport enregistré : {path.relative_to(ctx.cwd)}"

def equipe(mission: str, ctx: Any, max_workers: int = 3) -> int:
    """Exécute les spécialistes indépendants en parallèle, avec concurrence bornée."""
    mission = (mission or "").strip()
    if not mission:
        ctx.note("Usage : /agents team [mission]")
        return 2
    ordre = ("architect", "developer", "tester", "reviewer", "documenter")
    workers = max(1, min(int(max_workers), 3, len(ordre)))
    ctx.note(f"Équipe parallèle : {len(ordre)} spécialistes, {workers} tâches simultanées.")
    results: dict[str, tuple[int, str]] = {}
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="darkcodex-agent") as pool:
        futures = {pool.submit(executer, role, mission, ctx): role for role in ordre}
        for future in as_completed(futures):
            role = futures[future]
            try:
                results[role] = future.result()
            except Exception as exc:
                results[role] = (1, f"Erreur du sous-agent {role}: {type(exc).__name__}: {exc}")
    rapports = []
    failures = []
    for role in ordre:
        code, output = results[role]
        ctx.note(f"\n[{ROLES[role]['label']}]")
        ctx.note(output)
        if code == 0:
            rapports.append(f"## {ROLES[role]['label']}\n{output}")
        else:
            failures.append(role)
    folder = ctx.cwd / ".darkcodex" / "agents"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    synthese = folder / f"{stamp}-team.md"
    synthese.write_text(
        f"# Rapport de l'équipe DarkCodex\n\nMission : {mission}\n\n"
        + "\n\n".join(rapports)
        + ("\n\nÉchecs : " + ", ".join(failures) if failures else ""),
        encoding="utf-8",
    )
    ctx.note(f"\nSynthèse enregistrée : {synthese.relative_to(ctx.cwd)}")
    if failures:
        ctx.note("Équipe partiellement terminée. Rôles en échec : " + ", ".join(failures))
        return 1
    ctx.note("Tous les sous-agents ont terminé.")
    return 0

def rapports_recents(cwd: Path, limit: int = 20) -> list[Path]:
    folder = cwd / ".darkcodex" / "agents"
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.md"), key=lambda path: path.stat().st_mtime, reverse=True)[:limit]
