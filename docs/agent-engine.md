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

## Processus en arrière-plan

- `/process start [commande]` : lancer un serveur ou une tâche en arrière-plan.
- `/process list` : voir les PID et états connus.
- `/process stop [id]` : arrêter un processus géré.
- `/process logs [id]` : lire son journal.

Les processus et journaux sont conservés sous `.darkcodex/processes/`. Le démarrage demande une confirmation et l'arrêt exige une confirmation explicite.

## Hooks de cycle de vie

Les hooks du projet sont enregistrés dans `.darkcodex/hooks.json`. Les événements disponibles sont `before_command`, `after_command`, `before_task` et `after_task`.

- `/hooks list`
- `/hooks add [event] [commande]`

Les hooks de commande s'exécutent avant ou après une commande shell. Chaque hook demande une confirmation et possède un délai maximal de 20 secondes.

## Worktrees Git

- `/git worktree list`
- `/git worktree add [branche]`
- `/git worktree remove [branche]`

Les worktrees créés par DarkCodex sont placés dans `.darkcodex/worktrees/`. La suppression nécessite une confirmation explicite.

## Budget de contexte

Le paramètre `max_context_chars` limite la taille du contexte envoyé au modèle (40 000 caractères par défaut). Lorsqu'il est dépassé, DarkCodex conserve le début et la fin du contexte et marque la partie compactée.

## Serveurs MCP

DarkCodex peut lancer des serveurs MCP locaux via stdio. Les serveurs utilisateur sont définis dans `~/.darkcodex/mcp.json`; une configuration de projet dans `.darkcodex/mcp.json` peut remplacer un serveur utilisateur du même nom.

Exemple de configuration :

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/chemin/du/projet"]
    }
  }
}
```

Commandes :

- `/mcp list` : serveurs configurés.
- `/mcp add [nom] [commande] [arguments]` : enregistrer un serveur dans la configuration utilisateur.
- `/mcp tools [serveur]` : découvrir les outils.
- `/mcp call [serveur] [outil] [JSON]` : appeler un outil après confirmation explicite.

Le client utilise le transport stdio MCP, initialise la session, découvre les outils et limite l'attente à 30 secondes. Les outils distants ne sont jamais appelés automatiquement sans commande explicite.
