"""Recherche locale bornée et transactions de fichiers réversibles."""
from __future__ import annotations

import difflib
import fnmatch
import hashlib
import json
import os
import uuid
from pathlib import Path

IGNORED_DIRS = {".git", ".darkcodex", "__pycache__", "node_modules", ".venv", "venv", "dist", "build", ".pytest_cache", ".idea", ".vscode"}
MAX_FILE_BYTES = 256_000
MAX_RESULTS = 100
SECRET_NAMES = {".env", ".env.local", "auth.json", "credentials.json"}


def _safe_text(path: Path) -> bool:
    name = path.name.lower()
    return (path.is_file() and not path.is_symlink()
            and path.stat().st_size <= MAX_FILE_BYTES
            and name not in SECRET_NAMES and not name.startswith(".env")
            and path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".db", ".sqlite", ".pyc", ".pem", ".key"})


def rechercher(root: Path, query: str, glob: str = "*", limit: int = MAX_RESULTS) -> list[dict]:
    """Recherche insensible à la casse dans le contenu, en respectant les dossiers ignorés."""
    root = root.resolve()
    needle = (query or "").strip().casefold()
    if not needle:
        raise ValueError("La recherche ne peut pas être vide.")
    results = []
    bounded = max(1, min(int(limit), MAX_RESULTS))
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS and not (Path(current) / d).is_symlink())
        for name in sorted(files):
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            if not fnmatch.fnmatch(rel, glob) or not _safe_text(path):
                continue
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except (OSError, UnicodeError):
                continue
            for number, line in enumerate(lines, 1):
                if needle in line.casefold():
                    results.append({"path": rel, "line": number, "text": line.strip()[:500]})
                    if len(results) >= bounded:
                        return results
    return results


def preparer_diff(root: Path, relative: str, new_content: str) -> dict:
    """Prépare une proposition sans toucher au fichier et sauvegarde les deux versions."""
    root = root.resolve()
    lexical = root / relative
    if lexical.is_symlink():
        raise ValueError("Les liens symboliques ne sont pas modifiés.")
    target = lexical.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Le chemin sort du dossier du projet.") from exc
    if target.is_symlink() or not target.is_file() or not _safe_text(target):
        raise ValueError("Fichier absent, symbolique, binaire ou protégé.")
    old = target.read_text(encoding="utf-8")
    backup_dir = root / ".darkcodex" / "transactions"
    backup_dir.mkdir(parents=True, exist_ok=True)
    ident = uuid.uuid4().hex[:12]
    backup = backup_dir / f"{ident}.json"
    data = {"id": ident, "path": target.relative_to(root).as_posix(),
            "before": old, "after": new_content,
            "before_hash": hashlib.sha256(old.encode()).hexdigest(),
            "after_hash": hashlib.sha256(new_content.encode()).hexdigest(),
            "status": "pending"}
    backup.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    data["diff"] = "\n".join(difflib.unified_diff(old.splitlines(), new_content.splitlines(),
                        fromfile="avant/" + relative, tofile="apres/" + relative, lineterm=""))
    return data


def appliquer(root: Path, ident: str) -> Path:
    data = _transaction(root, ident)
    if data["status"] != "pending":
        raise ValueError("Cette proposition n'est plus en attente.")
    target = _transaction_target(root, data)
    if not target.is_file() or target.is_symlink():
        raise ValueError("Le fichier cible n'est plus disponible.")
    current = target.read_text(encoding="utf-8")
    if hashlib.sha256(current.encode()).hexdigest() != data["before_hash"]:
        raise ValueError("Le fichier a changé depuis l'aperçu. Recréez le diff.")
    temp = target.with_name(target.name + ".darkcodex-tmp")
    temp.write_text(data["after"], encoding="utf-8")
    os.replace(temp, target)
    data["status"] = "applied"
    _write_transaction(root, ident, data)
    return target


def annuler(root: Path, ident: str) -> Path:
    data = _transaction(root, ident)
    if data["status"] != "applied":
        raise ValueError("Cette transaction n'a pas été appliquée ou a déjà été annulée.")
    target = _transaction_target(root, data)
    if not target.is_file() or target.is_symlink():
        raise ValueError("Le fichier cible n'est plus disponible.")
    current = target.read_text(encoding="utf-8")
    if hashlib.sha256(current.encode()).hexdigest() != data["after_hash"]:
        raise ValueError("Annulation refusée : le fichier a été modifié après la transaction.")
    temp = target.with_name(target.name + ".darkcodex-undo")
    temp.write_text(data["before"], encoding="utf-8")
    os.replace(temp, target)
    data["status"] = "undone"
    _write_transaction(root, ident, data)
    return target


def _transaction(root: Path, ident: str) -> dict:
    if not ident or any(c not in "0123456789abcdef" for c in ident) or len(ident) != 12:
        raise ValueError("Identifiant de transaction invalide.")
    path = root.resolve() / ".darkcodex" / "transactions" / f"{ident}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Transaction introuvable ou illisible.") from exc
    return data


def _transaction_target(root: Path, data: dict) -> Path:
    base = root.resolve()
    relative = Path(str(data.get("path") or ""))
    if relative.is_absolute() or not relative.parts or any(part in {"..", ""} for part in relative.parts):
        raise ValueError("Chemin de transaction invalide.")
    lexical = base / relative
    if lexical.is_symlink():
        raise ValueError("Les liens symboliques ne sont pas modifiés.")
    target = lexical.resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError("Le chemin de transaction sort du projet.") from exc
    if not _safe_text(target):
        raise ValueError("La transaction vise un fichier protégé ou non textuel.")
    return target


def _write_transaction(root: Path, ident: str, data: dict) -> None:
    path = root.resolve() / ".darkcodex" / "transactions" / f"{ident}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
