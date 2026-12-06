"""Moteur de tâches agentiques DarkCodex.

Planifie une mission en étapes structurées, exécute chaque étape avec les
agents existants et conserve un journal reprenable dans .darkcodex/tasks/.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import agent_fichiers, agent_terminal, agent_subagents, mission_memory, adaptive_learning

MAX_STEPS = 8
MAX_PLAN_CHARS = 24000
KINDS = {"analysis", "command", "edit", "create", "delegate"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_target(root: Path, value: str) -> Path:
    base = root.resolve()
    lexical = base / value
    try:
        relative = lexical.relative_to(base)
    except ValueError as exc:
        raise ValueError("Le chemin demandé sort du dossier du projet.") from exc
    current = base
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("Les liens symboliques ne sont pas modifiés par le moteur de tâches.")
    candidate = lexical.resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError("Le chemin demandé sort du dossier du projet.") from exc
    if agent_fichiers.protected_path(candidate):
        raise ValueError("Le moteur de tâches ne modifie pas les fichiers protégés (.env, auth.json).")
    name = candidate.name.lower()
    if name.endswith((".pem", ".key", ".p12", ".pfx", ".keystore")) or "secret" in name or "credential" in name:
        raise ValueError("Le moteur de tâches ne modifie pas les fichiers de secrets ou d'identifiants.")
    return candidate


def extract_plan(text: str) -> dict[str, Any]:
    """Extrait et valide un plan JSON renvoyé par le modèle."""
    raw = (text or "").strip()
    match = re.search(r"```(?:json)?\s*(.*?)\s*```", raw, re.I | re.S)
    if match:
        raw = match.group(1)
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Le modèle n'a pas renvoyé de plan JSON valide.")
    try:
        data = json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Plan JSON illisible : {exc}") from exc
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list) or not steps:
        raise ValueError("Le plan doit contenir une liste non vide 'steps'.")
    if len(steps) > MAX_STEPS:
        raise ValueError(f"Le plan dépasse la limite de {MAX_STEPS} étapes.")
    clean = []
    for index, item in enumerate(steps, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Étape {index} invalide.")
        kind = str(item.get("kind") or "analysis").lower().strip()
        title = str(item.get("title") or f"Étape {index}").strip()[:160]
        instruction = str(item.get("instruction") or "").strip()
        target = str(item.get("target") or "").strip()
        if kind not in KINDS:
            raise ValueError(f"Type d'étape non pris en charge : {kind}.")
        if not instruction:
            raise ValueError(f"L'étape {index} ne contient aucune instruction.")
        if kind in {"edit", "create"} and not target:
            raise ValueError(f"L'étape {index} doit préciser un fichier cible.")
        if kind == "command" and not target:
            raise ValueError(f"L'étape {index} doit préciser une commande.")
        role = str(item.get("role") or "").strip().lower()
        if kind == "delegate" and role not in agent_subagents.ROLES:
            raise ValueError(f"L'étape {index} doit préciser un rôle valide : {', '.join(agent_subagents.ROLES)}.")
        dependencies = item.get("depends_on", [])
        if isinstance(dependencies, int):
            dependencies = [dependencies]
        if not isinstance(dependencies, list):
            raise ValueError(f"Les dépendances de l'étape {index} doivent être une liste.")
        normalized_dependencies = []
        for dependency in dependencies:
            if not isinstance(dependency, int) or dependency < 1 or dependency >= index:
                raise ValueError(f"Dépendance invalide à l'étape {index} : seules les étapes précédentes sont autorisées.")
            normalized_dependencies.append(f"step-{dependency}")
        clean.append({
            "id": f"step-{index}",
            "title": title,
            "kind": kind,
            "role": role if kind == "delegate" else "",
            "depends_on": normalized_dependencies,
            "target": target[:500],
            "instruction": instruction[:5000],
            "status": "pending",
            "attempts": 0,
            "result": "",
            "verification": "",
        })
    targets = [step["target"] for step in clean if step["kind"] in {"edit", "create"}]
    if len(targets) != len(set(targets)):
        raise ValueError("Le plan contient plusieurs modifications de la même cible. Fusionne ces étapes.")
    return {"summary": str(data.get("summary") or "Mission DarkCodex").strip()[:500], "steps": clean}


def _verifier_etape(step: dict[str, Any], success: bool, result: str, root: Path) -> tuple[bool, str]:
    """Vérifie une preuve concrète avant de marquer une étape comme terminée."""
    if not success:
        return False, "Échec d'exécution : " + result
    kind = step.get("kind")
    if kind == "analysis":
        ok = bool(result.strip())
        return ok, "sortie d'analyse non vide" if ok else "aucun résultat d'analyse fourni"
    if kind == "command":
        ok = "code 0" in result.lower()
        return ok, "code de sortie 0" if ok else "code de sortie non confirmé"
    if kind in {"edit", "create"}:
        try:
            ok = _safe_target(root, step.get("target", "")).is_file()
        except (ValueError, OSError):
            ok = False
        return ok, "fichier cible présent après exécution" if ok else "fichier cible absent après exécution"
    if kind == "delegate":
        match = re.search(r"Rapport enregistré : (.+)", result)
        if not match:
            return False, "le sous-agent n'a fourni aucun chemin de rapport vérifiable"
        report = (root / match.group(1).strip()).resolve()
        try:
            report.relative_to((root / ".darkcodex" / "agents").resolve())
        except ValueError:
            return False, "le rapport du sous-agent se trouve hors du dossier autorisé"
        ok = report.is_file() and report.stat().st_size > 0
        return ok, "rapport du sous-agent enregistré" if ok else "rapport du sous-agent absent ou vide"
    return False, "type d'étape non vérifiable"


def _save(root: Path, task: dict[str, Any]) -> Path:
    folder = root / ".darkcodex" / "tasks"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{task['id']}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(task, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
    return path


def planifier(demande: str, ctx: Any) -> dict[str, Any] | None:
    """Demande au modèle un plan borné et validé avant toute action."""
    try:
        from . import agent_fichiers
        info = agent_fichiers.scan_project(ctx.cwd, limit=100)
        contexte = agent_fichiers.resume_projet(info)
    except Exception:
        contexte = f"Projet : {ctx.cwd}"
    experiences = mission_memory.context_for(ctx.cwd, demande)
    apprentissage = adaptive_learning.context_for(ctx.cwd, demande)
    memory_context = (
        "\n\nEXPÉRIENCES PERTINENTES DE MISSIONS ANTÉRIEURES (à évaluer, pas à suivre aveuglément) :\n" + experiences
        if experiences else ""
    )
    prompt = (
        "Tu es l'orchestrateur de DarkCodex. Décompose la demande en étapes concrètes, "
        "ordonnées et vérifiables. Ne prétends pas avoir exécuté une action.\n"
        "Réponds UNIQUEMENT en JSON selon ce schéma : "
        '{"summary":"...","steps":[{"title":"...","kind":"analysis|command|edit|create|delegate",'
        '"role":"architect|developer|tester|debugger|reviewer|documenter si delegate",'
        '"depends_on":[1],"target":"commande shell ou chemin relatif","instruction":"objectif précis"}]}. '
        f"Maximum {MAX_STEPS} étapes. Utilise analysis pour lire/raisonner, command pour "
        "une commande nécessaire, edit pour modifier un fichier existant, create pour "
        "créer un fichier et delegate pour confier une analyse à un spécialiste. "
        "Déclare les dépendances avec les numéros des étapes précédentes. "
        "N'inclus pas de commandes destructrices. Les chemins doivent être relatifs au projet.\n\n"
        f"Demande utilisateur :\n{demande}\n\nContexte projet :\n{contexte}"
        f"{memory_context}"
        + ("\\n\\n" + apprentissage if apprentissage else "")
    )
    code, output = agent_subagents.ask_with_retry(ctx, prompt)
    if code != 0:
        ctx.note(output)
        return None
    try:
        return extract_plan(output)
    except ValueError as exc:
        ctx.note(f"Planification impossible : {exc}\nRéponse reçue : {output[:1200]}")
        return None


def _run_step(step: dict[str, Any], ctx: Any) -> tuple[bool, str]:
    kind = step["kind"]
    instruction = step["instruction"]
    if kind == "analysis":
        code, output = agent_subagents.ask_with_retry(ctx,
            f"Réalise cette étape d'analyse sur le projet {ctx.cwd}. "
            "N'affirme pas avoir modifié de fichier ou exécuté une commande.\n\n"
            f"Étape : {step['title']}\nObjectif : {instruction}"
        )
        return code == 0, output
    if kind == "delegate":
        code, output = agent_subagents.executer(step["role"], instruction, ctx)
        return code == 0, output
    if kind == "command":
        code = agent_terminal.executer(step["target"], ctx)
        return code == 0, f"Commande terminée avec le code {code} : {step['target']}"
    try:
        target = _safe_target(ctx.cwd, step["target"])
    except ValueError as exc:
        return False, str(exc)
    if kind == "create" and target.exists():
        return False, f"Création annulée : le fichier existe déjà ({target})."
    if kind == "edit":
        ok, current = agent_fichiers.read_text_file(target)
        if not ok:
            return False, current
        prompt = agent_fichiers.modify_prompt(target, current, instruction)
    else:
        prompt = agent_fichiers.generate_prompt(target, instruction)
    code, generated = agent_subagents.ask_with_retry(ctx, prompt)
    if code != 0:
        return False, generated
    applied = agent_fichiers.appliquer_fichier(
        target, generated, ctx, action="modification" if kind == "edit" else "creation"
    )
    return applied, f"{'Fichier traité' if applied else 'Aucun changement appliqué'} : {target}"


def executer(demande: str, ctx: Any) -> int:
    """Planifie puis exécute une mission et persiste son avancement."""
    demande = (demande or "").strip()
    if not demande:
        ctx.note("Usage : /task [décris la mission à réaliser]")
        return 2
    plan = planifier(demande, ctx)
    if not plan:
        return 1
    resume_plan = "\n".join(
        f"{i}. {step['title']} [{step['kind']}]"
        + (f" → {step['role']}" if step.get("role") else "")
        + (f" (dépend de {', '.join(step['depends_on'])})" if step.get("depends_on") else "")
        for i, step in enumerate(plan["steps"], 1)
    )
    confirmer = getattr(ctx, "confirm_always", None)
    if not callable(confirmer) or not confirmer(
        f"Valider le plan de mission « {plan['summary']} » ?\n{resume_plan}"
    ):
        ctx.note("Plan refusé ou confirmation indisponible. Aucune étape exécutée.")
        return 1
    task = {
        "id": uuid.uuid4().hex[:12],
        "created_at": _now(),
        "updated_at": _now(),
        "project": str(ctx.cwd),
        "request": demande[:5000],
        "summary": plan["summary"],
        "status": "running",
        "steps": plan["steps"],
    }
    mission_memory.record_event(
        ctx.cwd, "decision", "approved", "Plan approuvé : " + task["summary"],
        "Demande : " + demande + "\nPlan : " + resume_plan,
        task_id=task["id"], evidence="Confirmation explicite reçue avant exécution.",
    )
    path = _save(ctx.cwd, task)
    ctx.note(f"\n🧭 Mission : {task['summary']}")
    ctx.note(f"📋 Plan enregistré : {path.relative_to(ctx.cwd)}")
    ctx.note(f"Étapes prévues : {len(task['steps'])}")
    completed_ids = set()
    for index, step in enumerate(task["steps"], 1):
        if any(dep not in completed_ids for dep in step.get("depends_on", [])):
            step["status"] = "blocked"
            step["result"] = "Dépendance non terminée."
            task["status"] = "paused"
            _save(ctx.cwd, task)
            ctx.note("Étape bloquée : une dépendance n'est pas terminée.")
            return 1
        ctx.note(f"\n[{index}/{len(task['steps'])}] {step['title']} ({step['kind']})")
        step["status"] = "running"
        task["updated_at"] = _now()
        _save(ctx.cwd, task)
        step["attempts"] = int(step.get("attempts", 0)) + 1
        success, result = _run_step(step, ctx)
        success, proof = _verifier_etape(step, success, result, ctx.cwd)
        adaptive_learning.record_step(
            ctx.cwd, kind=step.get("kind", "analysis"), role=step.get("role", ""),
            success=success, request=task.get("request", demande if "demande" in locals() else task.get("request", "")),
            title=step.get("title", "étape"), result=result,
            task_id=task["id"], step_id=step.get("id", ""), evidence=proof,
        )
        step["status"] = "completed" if success else "failed"
        step["verification"] = proof
        step["result"] = result[-MAX_PLAN_CHARS:]
        task["updated_at"] = _now()
        _save(ctx.cwd, task)
        if step.get("kind") == "delegate":
            mission_memory.record_event(ctx.cwd, "delegation", "completed" if success else "failed", "Sous-agent " + str(step.get("role") or "inconnu") + " : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
        if success and step.get("kind") != "analysis":
            mission_memory.record_event(ctx.cwd, "solution", "validated", "Étape validée : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
            mission_memory.resolve_step_errors(ctx.cwd, task["id"], step.get("id", ""), "La reprise de cette étape a réussi.", proof)
        elif not success:
            mission_memory.record_event(ctx.cwd, "error", "observed", "Échec : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
        ctx.note(result)
        if not success:
            task["status"] = "paused"
            _save(ctx.cwd, task)
            ctx.note(f"⏸️ Mission mise en pause. Identifiant : {task['id']}")
            ctx.note("Corrige le problème puis relance la mission avec /task resume " + task["id"])
            return 1
        completed_ids.add(step["id"])
    task["status"] = "completed"
    _save(ctx.cwd, task)
    ctx.note(f"\n✅ Mission terminée. Identifiant : {task['id']}")
    return 0



def reprendre(task_id: str, ctx: Any) -> int:
    """Reprend les étapes en attente d'une mission interrompue."""
    identifiant = (task_id or "").strip()
    if not re.fullmatch(r"[a-f0-9]{12}", identifiant):
        ctx.note("Usage : /task resume [identifiant de 12 caractères]")
        return 2
    path = ctx.cwd / ".darkcodex" / "tasks" / f"{identifiant}.json"
    try:
        task = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        ctx.note(f"Mission introuvable ou illisible : {identifiant}")
        return 1
    if task.get("status") == "completed":
        ctx.note("Cette mission est déjà terminée.")
        return 0
    if task.get("id") != identifiant or Path(str(task.get("project", ""))).resolve() != ctx.cwd.resolve():
        ctx.note("Mission refusée : identifiant ou projet incohérent.")
        return 1
    steps = task.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > MAX_STEPS:
        ctx.note("Mission illisible : plan sauvegardé invalide.")
        return 1
    for step in steps:
        if step.get("status") == "needs_review":
            ctx.note(f"Étape en attente de vérification manuelle : {step.get('title', step.get('id'))}. Aucune relance automatique.")
            return 1
        if step.get("status") == "running":
            if step.get("kind") in {"command", "edit", "create", "delegate"}:
                step["status"] = "needs_review"
                task["status"] = "paused"
                task["updated_at"] = _now()
                _save(ctx.cwd, task)
                ctx.note(f"Étape interrompue à examiner manuellement : {step.get('title', step.get('id'))}. Elle n'a pas été relancée.")
                return 1
            step["status"] = "pending"
        if step.get("status") == "completed" and step.get("kind") in {"edit", "create"}:
            try:
                if not _safe_target(ctx.cwd, step.get("target", "")).is_file():
                    step["status"] = "pending"
                    step["verification"] = "fichier cible manquant lors de la reprise"
            except (ValueError, OSError):
                ctx.note("Mission refusée : chemin sauvegardé invalide.")
                return 1
    task["status"] = "running"
    for index, step in enumerate(task.get("steps", []), 1):
        if step.get("status") in {"completed", "skipped"}:
            continue
        ctx.note(f"\n[Reprise {index}/{len(task['steps'])}] {step.get('title', 'Étape')}")
        step["status"] = "running"
        task["updated_at"] = _now()
        _save(ctx.cwd, task)
        step["attempts"] = int(step.get("attempts", 0)) + 1
        if step["attempts"] > 3:
            step["status"] = "failed"
            task["status"] = "paused"
            _save(ctx.cwd, task)
            ctx.note("Limite de trois tentatives atteinte pour cette étape.")
            return 1
        success, result = _run_step(step, ctx)
        success, proof = _verifier_etape(step, success, result, ctx.cwd)
        adaptive_learning.record_step(
            ctx.cwd, kind=step.get("kind", "analysis"), role=step.get("role", ""),
            success=success, request=task.get("request", demande if "demande" in locals() else task.get("request", "")),
            title=step.get("title", "étape"), result=result,
            task_id=task["id"], step_id=step.get("id", ""), evidence=proof,
        )
        step["status"] = "completed" if success else "failed"
        step["verification"] = proof
        step["result"] = result[-MAX_PLAN_CHARS:]
        task["updated_at"] = _now()
        _save(ctx.cwd, task)
        if step.get("kind") == "delegate":
            mission_memory.record_event(ctx.cwd, "delegation", "completed" if success else "failed", "Sous-agent " + str(step.get("role") or "inconnu") + " : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
        if success and step.get("kind") != "analysis":
            mission_memory.record_event(ctx.cwd, "solution", "validated", "Étape validée : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
            mission_memory.resolve_step_errors(ctx.cwd, task["id"], step.get("id", ""), "La reprise de cette étape a réussi.", proof)
        elif not success:
            mission_memory.record_event(ctx.cwd, "error", "observed", "Échec : " + step.get("title", "étape"), result, task_id=task["id"], step_id=step.get("id", ""), evidence=proof)
        ctx.note(result)
        if not success:
            task["status"] = "paused"
            _save(ctx.cwd, task)
            ctx.note(f"Mission toujours en pause : {identifiant}")
            return 1
    task["status"] = "completed"
    task["updated_at"] = _now()
    _save(ctx.cwd, task)
    ctx.note(f"\n✅ Mission reprise et terminée : {identifiant}")
    return 0


def lister(cwd: Path) -> list[dict[str, Any]]:
    folder = cwd / ".darkcodex" / "tasks"
    if not folder.is_dir():
        return []
    results = []
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(item, dict):
                results.append(item)
        except (OSError, json.JSONDecodeError):
            continue
    return results
