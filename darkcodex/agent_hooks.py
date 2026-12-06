"""Hooks de projet exécutés autour des commandes de développement."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

EVENTS = {"before_command", "after_command", "before_task", "after_task"}
TIMEOUT_SECONDS = 20

def fichier(cwd: Path) -> Path:
    return cwd / ".darkcodex" / "hooks.json"

def charger(cwd: Path) -> dict[str, list[str]]:
    path = fichier(cwd)
    if not path.is_file() or path.is_symlink():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    result = {}
    for event, commands in data.items():
        if event in EVENTS and isinstance(commands, list):
            result[event] = [str(command).strip() for command in commands if str(command).strip()][:20]
    return result

def ajouter(event: str, command: str, cwd: Path) -> Path:
    event = event.strip()
    command = command.strip()
    if event not in EVENTS:
        raise ValueError("Événement inconnu. Disponibles : " + ", ".join(sorted(EVENTS)))
    if not command or len(command) > 1000:
        raise ValueError("Commande de hook vide ou trop longue.")
    path = fichier(cwd)
    data = charger(cwd)
    data.setdefault(event, [])
    if command in data[event]:
        raise ValueError("Ce hook existe déjà.")
    if len(data[event]) >= 20:
        raise ValueError("Maximum 20 hooks par événement.")
    data[event].append(command)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path

def executer(event: str, ctx: Any, env_extra: dict[str, str] | None = None) -> bool:
    """Retourne False si un hook échoue ou si l'utilisateur annule."""
    hooks = charger(ctx.cwd).get(event, [])
    for command in hooks:
        if not ctx.confirm_command(f"Exécuter le hook {event} : {command} ?"):
            ctx.note(f"Hook annulé : {event}")
            return False
        try:
            proc = subprocess.run(
                command,
                cwd=str(ctx.cwd),
                shell=True,
                text=True,
                capture_output=True,
                timeout=TIMEOUT_SECONDS,
                env={**__import__("os").environ, **(env_extra or {})},
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            ctx.note(f"Échec du hook {event} : {exc}")
            return False
        output = ((proc.stdout or "") + (proc.stderr or "")).strip()
        if output:
            ctx.note(output[-6000:])
        if proc.returncode != 0:
            ctx.note(f"Hook {event} terminé avec le code {proc.returncode}.")
            return False
    return True

def afficher(cwd: Path) -> list[tuple[str, str]]:
    return [(event, command) for event, commands in charger(cwd).items() for command in commands]
