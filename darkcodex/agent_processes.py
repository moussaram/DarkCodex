"""Gestion des processus de développement en arrière-plan."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def _folder(cwd: Path) -> Path:
    path = cwd / ".darkcodex" / "processes"
    path.mkdir(parents=True, exist_ok=True)
    return path

def _record_path(cwd: Path, ident: str) -> Path:
    if not ident or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789-" for ch in ident):
        raise ValueError("Identifiant de processus invalide.")
    return _folder(cwd) / f"{ident}.json"

def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return False

def lister(cwd: Path) -> list[dict]:
    results = []
    folder = cwd / ".darkcodex" / "processes"
    if not folder.is_dir():
        return results
    for path in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(item, dict):
                continue
            item["running"] = _alive(int(item.get("pid") or -1))
            results.append(item)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return results

def demarrer(command: str, ctx: Any) -> int:
    command = (command or "").strip()
    if not command:
        ctx.note("Usage : /process start [commande]")
        return 2
    if not ctx.confirm_always(
        f"CONFIRMATION EXPLICITE REQUISE — démarrer un processus persistant en arrière-plan : {command} ?"
    ):
        ctx.note("Démarrage annulé.")
        return 1
    ident = uuid.uuid4().hex[:10]
    folder = _folder(ctx.cwd)
    log_path = folder / f"{ident}.log"
    record_path = folder / f"{ident}.json"
    log_file = log_path.open("ab")
    try:
        proc = subprocess.Popen(
            command,
            cwd=str(ctx.cwd),
            shell=True,
            stdin=subprocess.DEVNULL,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=(os.name == "posix"),
            creationflags=(getattr(subprocess, "DETACHED_PROCESS", 0) if os.name == "nt" else 0),
        )
    except OSError as exc:
        log_file.close()
        ctx.note(f"Impossible de démarrer le processus : {exc}")
        return 1
    finally:
        try:
            log_file.close()
        except OSError:
            pass
    record = {
        "id": ident,
        "pid": proc.pid,
        "command": command,
        "cwd": str(ctx.cwd),
        "log": str(log_path.relative_to(ctx.cwd)),
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ctx.note(f"Processus démarré : {ident} (PID {proc.pid})")
    ctx.note(f"Journal : {record['log']}")
    return 0

def arreter(ident: str, ctx: Any) -> int:
    try:
        path = _record_path(ctx.cwd, ident)
        record = json.loads(path.read_text(encoding="utf-8"))
        pid = int(record["pid"])
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        ctx.note(f"Processus introuvable : {exc}")
        return 1
    if not _alive(pid):
        ctx.note(f"Le processus {ident} n'est plus actif.")
        return 0
    if not ctx.confirm_always(f"Arrêter le processus {ident} (PID {pid}) ?"):
        ctx.note("Arrêt annulé.")
        return 1
    try:
        if os.name == "posix":
            os.killpg(pid, signal.SIGTERM)
        else:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        ctx.note(f"Échec de l'arrêt : {exc}")
        return 1
    record["stopped_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ctx.note(f"Signal d'arrêt envoyé au processus {ident}.")
    return 0

def afficher_logs(ident: str, ctx: Any, limit: int = 12000) -> int:
    try:
        record = json.loads(_record_path(ctx.cwd, ident).read_text(encoding="utf-8"))
        path = ctx.cwd / str(record["log"])
        path.resolve().relative_to(ctx.cwd.resolve())
        output = path.read_text(encoding="utf-8", errors="replace")[-limit:]
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        ctx.note(f"Journal introuvable : {exc}")
        return 1
    ctx.note(output or "(journal vide)")
    return 0
