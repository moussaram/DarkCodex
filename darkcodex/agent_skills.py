"""Compétences réutilisables (Skills) pour DarkCodex."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

def _slug(value: str) -> str:
    raw = (value or "").strip()
    if raw in {".", ".."} or "/" in raw or "\\\\" in raw or raw.startswith("."):
        raise ValueError("Les chemins et préfixes de chemin ne sont pas autorisés dans un nom de compétence.")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw.lower()).strip("-_")
    if not slug or len(slug) > 48:
        raise ValueError("Nom de compétence invalide (1 à 48 caractères alphanumériques).")
    return slug

def repertoires(cwd: Path) -> list[Path]:
    return [cwd / ".darkcodex" / "skills", Path.home() / ".darkcodex" / "skills"]

def chemin(nom: str, cwd: Path) -> Path:
    slug = _slug(nom)
    for folder in repertoires(cwd):
        candidate = folder / slug / "SKILL.md"
        if candidate.is_file():
            return candidate
    return repertoires(cwd)[0] / slug / "SKILL.md"

def lister(cwd: Path) -> list[dict[str, str]]:
    results: dict[str, dict[str, str]] = {}
    for folder in repertoires(cwd):
        if not folder.is_dir():
            continue
        for skill_file in sorted(folder.glob("*/SKILL.md")):
            if skill_file.is_symlink():
                continue
            name = skill_file.parent.name
            try:
                content = skill_file.read_text(encoding="utf-8")
            except OSError:
                continue
            description = next(
                (line.split(":", 1)[1].strip() for line in content.splitlines()
                 if line.lower().startswith("description:")),
                "Compétence DarkCodex",
            )
            results.setdefault(name, {
                "name": name,
                "description": description[:180],
                "path": str(skill_file),
            })
    return list(results.values())

def creer(nom: str, cwd: Path, description: str = "") -> Path:
    slug = _slug(nom)
    path = repertoires(cwd)[0] / slug / "SKILL.md"
    if path.exists():
        raise FileExistsError(f"La compétence existe déjà : {slug}")
    path.parent.mkdir(parents=True, exist_ok=True)
    contenu = (
        f"# {slug}\n\n"
        f"description: {description.strip() or 'Compétence personnalisée DarkCodex'}\n\n"
        "## Instructions\n\n"
        "Décris ici les procédures, conventions, exemples et critères de validation "
        "que DarkCodex doit appliquer lorsqu'il utilise cette compétence.\n"
    )
    path.write_text(contenu, encoding="utf-8")
    return path

def lire(nom: str, cwd: Path) -> tuple[bool, str]:
    try:
        path = chemin(nom, cwd)
    except ValueError as exc:
        return False, str(exc)
    if not path.is_file() or path.is_symlink():
        return False, f"Compétence introuvable : {nom}"
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        return False, f"Impossible de lire la compétence : {exc}"
    if len(content) > 30000:
        return False, "Compétence trop volumineuse (limite 30 000 caractères)."
    return True, content

def utiliser(nom: str, mission: str, ctx: Any) -> int:
    ok, instructions = lire(nom, ctx.cwd)
    if not ok:
        ctx.note(instructions)
        return 1
    if not mission.strip():
        ctx.note(f"Usage : /skills use {nom} [mission]")
        return 2
    prompt = (
        f"Applique la compétence « {nom} » ci-dessous à la mission. "
        "Respecte les instructions et indique clairement les limites ou éléments manquants.\n\n"
        f"--- SKILL.md ---\n{instructions}\n--- FIN SKILL.md ---\n\n"
        f"Mission :\n{mission}"
    )
    code, output = ctx.ask(prompt)
    ctx.note(output)
    return code
