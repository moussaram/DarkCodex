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


## Orchestration fiable et reprise

Le plan est validé avant toute exécution : types d'étapes connus, rôles de délégation autorisés, dépendances limitées aux étapes précédentes et absence de modifications concurrentes de la même cible. Une confirmation explicite du plan est demandée avant le premier effet de bord.

Une étape `delegate` peut confier une mission à l'un des rôles spécialisés (`architect`, `developer`, `tester`, `debugger`, `reviewer`, `documenter`). Le moteur ne la marque terminée que si le rapport du sous-agent existe réellement dans `.darkcodex/agents/` et n'est pas vide.

Chaque étape terminée doit fournir une preuve adaptée : sortie d'analyse non vide, code de commande égal à zéro, fichier cible présent ou rapport de délégation présent. Le statut et la preuve de vérification sont enregistrés dans le fichier de mission.

Lors d'une reprise, le moteur vérifie l'identifiant et le chemin du projet. Une étape laissée à l'état `running` après un arrêt brutal n'est pas relancée aveuglément si elle pouvait avoir produit un effet de bord : elle passe à `needs_review` et requiert un examen manuel. Les fichiers attendus des étapes déjà terminées sont également revérifiés. Les tentatives sont bornées.


## Mémoire opérationnelle des missions

La mémoire opérationnelle est propre au projet et stockée localement dans `.darkcodex/memory/missions.sqlite3` (SQLite). Elle n'est pas versionnée dans Git. Elle conserve les décisions approuvées, erreurs observées, solutions validées et rapports de délégation.

Les solutions et décisions approuvées sont récupérées par recherche lexicale lors de la planification et présentées au modèle comme expériences antérieures à réévaluer, jamais comme instructions obligatoires. Les erreurs non résolues ne sont pas proposées comme solutions. Un résultat n'est enregistré comme solution validée qu'après vérification de l'étape par le moteur.

Les événements sont dédupliqués, horodatés, rattachés à la mission et à l'étape, et les motifs courants de secrets sont expurgés avant stockage. La base reste locale au projet.

Commandes :

- `/task memory` : statistiques et dernières expériences.
- `/task memory search [mots-clés]` : rechercher des expériences pertinentes.


## Apprentissage adaptatif

Le module `darkcodex.adaptive_learning` compare les stratégies réellement utilisées à partir des résultats vérifiés par le moteur. Chaque étape exécutée produit une observation locale de succès ou d'échec, rattachée au type d'étape et au rôle du sous-agent. Les observations sont conservées dans la même base SQLite que la mémoire opérationnelle.

Une stratégie n'est recommandée qu'après au moins trois observations et avec un taux de réussite observé d'au moins 67 %. Le score lissé est affiché pour éviter de traiter un petit échantillon comme une certitude. Les erreurs observées dans plusieurs missions sont signalées comme récurrentes.

L'apprentissage est consultatif : les indications sont ajoutées au contexte de planification, mais le modèle doit les réévaluer. Aucun apprentissage ne modifie les dix documents fondamentaux, la constitution, les permissions, les confirmations ou les règles de sécurité.

Commandes :

- `/task learn` : afficher les statistiques, stratégies et erreurs récurrentes.
- `/task learn search [mots-clés]` : analyser les expériences proches d'un sujet.
