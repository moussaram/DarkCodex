# DarkCodex Agent Engine

## Missions multi-étapes

La commande `/task` transforme une demande en plan JSON de 1 à 8 étapes. Chaque étape est enregistrée dans `.darkcodex/tasks/<id>.json`.

Types d'étapes pris en charge :

- `analysis` : analyse guidée du projet par le modèle.
- `command` : exécution via l'agent terminal existant, avec ses contrôles de confirmation.
- `edit` : génération puis application d'une modification à un fichier existant.
- `create` : génération d'un nouveau fichier.

Commandes :

- `/task [mission]` : planifier et exécuter.
- `/task list` : afficher les missions récentes.
- `/task resume [id]` : reprendre une mission interrompue.

Les plans sont validés avant exécution. Les chemins de fichiers doivent rester dans le projet et les liens symboliques sont rejetés. Les modifications passent par l'agent de fichiers existant afin de conserver les sauvegardes et confirmations.

## Sous-agents spécialisés

- `/agents list`
- `/agents run [architect|developer|tester|debugger|reviewer|documenter] [mission]`
- `/agents team [mission]`
- `/agents reports`

L'équipe exécute les rôles en séquence : architecte, développeur, testeur, auditeur et documentaliste. Chaque rapport est conservé dans `.darkcodex/agents/`.

## Skills réutilisables

Les compétences sont des fichiers Markdown `SKILL.md`. Elles peuvent être définies au niveau du projet dans `.darkcodex/skills/<nom>/SKILL.md` ou au niveau utilisateur dans `~/.darkcodex/skills/<nom>/SKILL.md`.

- `/skills list`
- `/skills create [nom] [description]`
- `/skills show [nom]`
- `/skills use [nom] [mission]`

Les skills projet sont prioritaires sur les skills utilisateur portant le même nom.
