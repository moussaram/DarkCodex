"""Apprentissage adaptatif explicable, local et fondé sur des résultats vérifiés.

Cette couche observe les stratégies déjà exécutées. Elle ne modifie jamais
les documents fondamentaux, les permissions ni les règles de sécurité.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import mission_memory

MIN_OBSERVATIONS = 3
MIN_SUCCESS_RATE = 0.67
MAX_OBSERVATIONS = 5000


def _tokens(value: str) -> set[str]:
    return {part.lower() for part in re.findall(r"[\w+#.-]{3,}", value, flags=re.UNICODE)}


def _strategy_key(item: dict[str, Any]) -> str:
    return item["title"].removeprefix("strategy:").strip()


def _observations(project: Path) -> list[dict[str, Any]]:
    with mission_memory._connect(project) as connection:
        rows = connection.execute(
            """SELECT id, created_at, task_id, title, content, outcome, evidence
               FROM mission_experiences
               WHERE category = 'strategy' AND outcome IN ('success', 'failure')
               ORDER BY id DESC LIMIT ?""",
            (MAX_OBSERVATIONS,),
        ).fetchall()
    return [dict(row) for row in rows]


def _relevant(items: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    terms = _tokens(query)
    if not terms:
        return items
    ranked = []
    for item in items:
        overlap = len(terms & _tokens(item["content"]))
        if overlap:
            ranked.append((overlap, item))
    ranked.sort(key=lambda pair: (pair[0], pair[1]["id"]), reverse=True)
    return [item for _, item in ranked]


def report(project: Path, query: str = "") -> dict[str, Any]:
    """Retourne des statistiques lisibles et des recommandations prudentes."""
    all_items = _observations(project)
    items = _relevant(all_items, query) if query else all_items
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[_strategy_key(item)].append(item)

    strategies = []
    for key, records in grouped.items():
        successes = sum(item["outcome"] == "success" for item in records)
        attempts = len(records)
        failures = attempts - successes
        rate = successes / attempts
        smoothed = (successes + 1) / (attempts + 2)
        strategies.append({
            "strategy": key, "attempts": attempts, "successes": successes,
            "failures": failures, "success_rate": rate,
            "confidence_score": smoothed,
            "recommended": attempts >= MIN_OBSERVATIONS and rate >= MIN_SUCCESS_RATE,
        })
    strategies.sort(key=lambda item: (item["recommended"], item["confidence_score"], item["attempts"]), reverse=True)

    errors: dict[str, set[str]] = defaultdict(set)
    query_tokens = _tokens(query)
    for item in mission_memory.recent(project, 100):
        if item["category"] != "error" or item["outcome"] != "observed":
            continue
        if query_tokens and not (query_tokens & _tokens(item["title"] + " " + item["content"])):
            continue
        normalized = " ".join(sorted(_tokens(item["title"])))
        if normalized:
            errors[normalized].add(item["task_id"] or str(item["id"]))
    recurring = [
        {"pattern": pattern, "occurrences": len(tasks)}
        for pattern, tasks in errors.items() if len(tasks) >= 2
    ]
    recurring.sort(key=lambda item: item["occurrences"], reverse=True)
    return {
        "observations": len(items), "strategies": strategies,
        "recommended": [item for item in strategies if item["recommended"]],
        "recurring_errors": recurring[:8],
        "minimum_observations": MIN_OBSERVATIONS,
        "minimum_success_rate": MIN_SUCCESS_RATE,
    }


def record_step(project: Path, *, kind: str, role: str, success: bool,
                request: str, title: str, result: str, task_id: str,
                step_id: str, evidence: str) -> bool:
    """Enregistre une observation après vérification effective par le moteur."""
    strategy = f"strategy:{kind}:{role or 'none'}"
    content = f"Mission: {request[:1200]}\\nÉtape: {title[:300]}\\nRésultat: {result[:1800]}"
    return mission_memory.record_event(
        project, "strategy", "success" if success else "failure",
        strategy, content, task_id=task_id, step_id=step_id, evidence=evidence,
    )


def context_for(project: Path, query: str) -> str:
    """Conseille des stratégies observées sans décider à la place de l'orchestrateur."""
    data = report(project, query)
    if not data["recommended"] and not data["recurring_errors"]:
        return ""
    lines = [
        "APPRENTISSAGE ADAPTATIF (indications statistiques, jamais des règles) :",
        f"Seuil : {data['minimum_observations']} observations minimum et {data['minimum_success_rate']:.0%} de réussite.",
    ]
    for item in data["recommended"][:4]:
        lines.append(
            f"- Stratégie {item['strategy']} : {item['successes']}/{item['attempts']} "
            f"réussites ({item['success_rate']:.0%}); score lissé {item['confidence_score']:.2f}."
        )
    for item in data["recurring_errors"][:4]:
        lines.append(f"- Erreur récurrente à surveiller ({item['occurrences']} missions) : {item['pattern']}.")
    lines.append(
        "Évalue la pertinence de ces indications. Ne contourne aucune confirmation, "
        "permission, validation ni règle de sécurité."
    )
    return "\\n".join(lines)
