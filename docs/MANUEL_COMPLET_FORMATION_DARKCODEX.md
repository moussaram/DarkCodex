# MANUEL COMPLET DE FORMATION — DARKCODEX
**Guide technique de référence · Android/Termux · Linux · Windows**  
**Version documentaire : 7 décembre 2026**

> Ce manuel décrit les commandes présentes dans le code source de DarkCodex au moment de sa rédaction. Les commandes affichées par `/help`, les fonctions réellement routées dans `darkcodex/cli.py` et les sous-commandes des agents ont été distinguées. Une commande peut dépendre du système, du plan, d'un outil externe ou d'une configuration. Ne supposez jamais qu'une commande est disponible si votre version ne la reconnaît pas.

## 1. Comprendre DarkCodex

DarkCodex est un assistant IA de développement utilisable depuis un terminal. Il peut répondre aux questions, analyser un projet, lire et modifier des fichiers, lancer des commandes, gérer Git, produire et exécuter des tests, utiliser des compétences, déléguer à des sous-agents et organiser des missions en plusieurs étapes.

Il ne remplace ni le jugement du développeur, ni les tests, ni les sauvegardes. Une réponse plausible n'est pas une preuve d'exécution. Vérifiez toujours les fichiers, les sorties du terminal et les résultats des tests.

### 1.1 Les principaux composants
- **CLI** : interface terminal et commandes.
- **Agent fichiers** : analyse, création, correction et refactorisation de fichiers.
- **Agent terminal** : installation, build, démarrage, lint et exécution de commandes.
- **Agent de débogage** : diagnostic, correction et revue de code.
- **Agent Git** : état, diff, historique, branches, commit, push et pull.
- **Agent de tests** : génération et lancement de tests.
- **Mémoire locale** : données stockées dans SQLite et fichiers locaux.
- **Mémoire cloud** : synchronisation des conversations et souvenirs lorsque le compte est connecté et le serveur disponible.
- **MCP, hooks, processus, skills, sous-agents et orchestrateur** : extensions et automatisation.

## 2. Installation et premier démarrage

### Android avec Termux
1. Installer Termux depuis une source fiable et le mettre à jour.
2. Installer les outils de base : `pkg update && pkg upgrade`, puis `pkg install python git`.
3. Cloner le dépôt officiel et entrer dans son dossier.
4. Installer DarkCodex selon les instructions du README et du paquet de la version utilisée.
5. Lancer `darkcodex` ou `darkcodex chat`.
6. Connecter le compte avec `/login` si l'assistant demande une connexion.
7. Dans le dossier du projet à travailler, lancer `/projet .`.

Les noms de paquets et la procédure peuvent changer. Si une étape échoue, utilisez `darkcodex doctor` et consultez le README de la version installée.

### Linux
Préparer Python, pip, Git et un environnement virtuel. Installer le paquet selon le README, activer l'environnement puis lancer `darkcodex`. Ne lancez pas les opérations de développement en administrateur sans nécessité.

### Windows
Utiliser PowerShell, installer Python et Git, vérifier que le répertoire Scripts de Python est dans PATH, puis installer DarkCodex selon le README. Fermer et rouvrir PowerShell après toute modification de PATH.

### Vérifier l'installation
```bash
darkcodex --version
darkcodex doctor
darkcodex handshake
darkcodex
```
- `--version` affiche la version.
- `doctor` inspecte Python, la configuration, les fournisseurs IA, la clé et le handshake.
- `handshake` écrit puis valide le fichier local d'identification et affiche le mode et l'état Pro.

## 3. Lancer DarkCodex : commandes générales du terminal

Les commandes suivantes sont des sous-commandes CLI (à saisir dans le terminal système, pas dans le chat interactif).

| Commande | Utilité et comportement |
|---|---|
| `darkcodex` | Lance le chat interactif par défaut. |
| `darkcodex chat` | Lance le chat. |
| `darkcodex chat --cwd CHEMIN` | Ouvre le chat en utilisant le dossier indiqué comme projet courant. |
| `darkcodex chat --provider auto` | Choisit automatiquement le fournisseur configuré/détecté. |
| `darkcodex ask "QUESTION"` | Pose une question ponctuelle, affiche la réponse puis termine. |
| `darkcodex ask "QUESTION" --context` | Ajoute le contexte des fichiers du projet et la mémoire enregistrée. |
| `darkcodex ask "QUESTION" --cwd CHEMIN` | Pose la question en prenant CHEMIN comme dossier courant. |
| `darkcodex ask "QUESTION" --provider auto` | Choisit automatiquement le fournisseur. |
| `darkcodex scan --limit 40` | Affiche les fichiers du projet retenus pour le contexte, avec une limite. |
| `darkcodex run COMMANDE` | Exécute une commande système dans le projet et journalise la commande, le code retour et une partie de la sortie. |
| `darkcodex init` | Crée les notes locales DarkCodex du projet. |
| `darkcodex memory add CLE "VALEUR" --tags preference` | Ajoute une entrée à la mémoire persistante. |
| `darkcodex memory search MOT` | Recherche dans les entrées mémorisées. |
| `darkcodex config` | Affiche la configuration CLI. |
| `darkcodex config CLE` | Affiche une valeur de configuration. |
| `darkcodex config CLE VALEUR` | Modifie une valeur de configuration. |
| `darkcodex doctor` | Diagnostique l'installation et les fournisseurs détectés. |
| `darkcodex handshake` | Crée/actualise et valide le handshake local. |
| `darkcodex update` | Vérifie et installe une mise à jour via le mécanisme de mise à jour. |
| `darkcodex --version` | Affiche la version installée. |
| `darkcodex --help` | Affiche l'aide générale argparse et les sous-commandes disponibles. |

Le fournisseur `auto` choisit selon la configuration : intégration DarkCodex si la clé configurée est présente, sinon Codex CLI si détecté, sinon mode local. Les choix explicites possibles dans le code comprennent `darkcodex`, `gemini`, `gemini_cli`, `codex` et `local`. Un fournisseur nécessite ses propres identifiants et outils.

### Configuration connue
Le fichier utilisateur se trouve dans `~/.darkcodex/config.json` (ou le répertoire défini par `DARKCODEX_HOME`). Les valeurs par défaut du code comprennent :
- `provider` : `auto`
- `model` : `gemini-2.5-flash`
- `api_key_env` : `DARKCODEX_API_KEY`
- `api_key_file` : fichier local de clé
- `api_timeout_seconds` : 1200
- `editor` : variable `EDITOR`, sinon nano
- `max_context_files` : 12
- `max_context_chars` : 40000
- `confirm_always` : false
- `chat_include_files` : true

Ne partagez jamais le contenu de la clé API, de `auth.json`, des fichiers `.env`, des clés privées ou des identifiants.

## 4. Commandes du chat interactif

Saisissez ces commandes après le démarrage du chat. Une commande commence par `/`. Une phrase sans commande est traitée comme une demande adressée à l'IA, si le compte et le fournisseur sont opérationnels.

### 4.1 Aide, sortie et affichage
| Commande | Utilité |
|---|---|
| `/help` | Affiche le catalogue d'aide des agents et des commandes. |
| `/exit` | Quitte le chat. |
| `/quit` | Alias de sortie. |
| `/clear` | Efface l'écran du terminal et réaffiche le bandeau. |

### 4.2 Modes d'autonomie
| Commande | Utilité et limites |
|---|---|
| `/mode` | Affiche le mode actuel. |
| `/mode suggest` | Mode prudent : DarkCodex propose les actions et demande confirmation avant les opérations concernées. À privilégier pour apprendre et sur un projet important. |
| `/mode autoedit` | Modifie automatiquement les fichiers ; demande encore confirmation pour les commandes terminal sensibles ou exécutées. Réservé aux comptes Pro dans le code actuel. |
| `/mode fullauto` | Enchaîne les actions avec autonomie étendue et affichage en temps réel. Réservé aux comptes Pro dans le code actuel. À utiliser uniquement dans un environnement sauvegardé et contrôlé. |

Si le compte n'a pas le droit d'utiliser un mode payant, DarkCodex peut refuser le changement ou revenir à `suggest`. Les modes ne dispensent jamais de vérifier les résultats.

### 4.3 Demandes IA et configuration
| Commande | Utilité |
|---|---|
| `/ask QUESTION` | Envoie une question ponctuelle au moteur IA avec le contexte de projet. |
| `/config` | Ouvre/affiche les réglages de la session selon le gestionnaire de configuration. |
| `/config CLE VALEUR` | Modifie un paramètre pris en charge par le gestionnaire de chat. |
| `/contexte TEXTE` | Enregistre une description durable du contexte du projet. |
| `/dicter` | Lance la dictée vocale et remplace la ligne de saisie par le texte reconnu ; nécessite Termux:API et les permissions requises sur Android. |

### 4.4 Compte et connexion
| Commande | Utilité |
|---|---|
| `/login` | Lance la liaison du terminal au compte via un code de connexion affiché dans le navigateur. |
| `/logout` | Déconnecte le compte local et quitte le chat. |
| `/solde` | Affiche le plan et le solde de tokens. |
| `/plans` | Affiche les plans et le lien de la page d'abonnement. |
| `/status` | Affiche l'état du compte/solde si connecté, sinon le statut local. |
| `/parrainer` | Affiche le code de parrainage, les filleuls et les tokens gagnés. |
| `/parrainer utiliser DK-XXXXXX` | Utilise le code de parrainage d'un autre utilisateur, sous réserve des conditions du serveur. |

### 4.5 Tokens et maîtrise du coût
| Commande | Utilité |
|---|---|
| `/cout` | Affiche les tokens mesurés ou estimés utilisés pendant la session, la limite et le seuil de confirmation. |
| `/limite` | Affiche le plafond de tokens actuel. |
| `/limite 20000` | Définit un plafond de session de 20 000 tokens. |
| `/limite off` | Désactive le plafond de session. |

Un token est une unité de traitement du texte. Les questions longues, les extraits de fichiers et les réponses longues augmentent la consommation. Préparez une demande claire et limitez le contexte aux fichiers utiles.

## 5. Analyse, lecture et modification des projets

| Commande | Syntaxe | Fonction |
|---|---|---|
| `/projet` | `/projet [chemin]` | Analyse la structure du projet, en produit un résumé et demande à l'IA d'en expliquer l'organisation. Sans chemin, utilise le dossier courant. |
| `/lire` | `/lire fichier.py` | Lit un fichier texte et demande une analyse ou explication de son contenu. |
| `/expliquer` | `/expliquer fichier.py` | Explique le fichier, ses responsabilités et son fonctionnement. |
| `/corriger` | `/corriger fichier.py` | Demande une correction complète du fichier ; crée une sauvegarde avant l'écriture. |
| `/generer` | `/generer chemin "description"` | Génère le contenu d'un fichier à partir d'une description et l'écrit. |
| `/modifier` | `/modifier fichier.py instruction` | Modifie un fichier selon l'instruction fournie. |
| `/creer` | `/creer chemin "description"` | Génère un nouveau fichier selon sa description. |
| `/refactoriser` | `/refactoriser fichier.py` | Réorganise/améliore le code sans changer intentionnellement son comportement. |
| `/resume` | `/resume dossier` | Produit un résumé d'un dossier ou d'un projet et peut enregistrer les faits utiles en mémoire. |

**Attention sur les variantes :** `/lire`, `/corriger`, `/expliquer`, `/generer` et `/resume` sont traitées par le routeur historique de l'agent fichiers. Les commandes `/modifier`, `/creer` et `/refactoriser` passent par le routeur principal. Utilisez la syntaxe montrée et contrôlez toujours le fichier après une écriture.

### Exemple de demande efficace
```text
/projet .
/lire server/auth.py
Explique le flux de connexion, identifie les risques et ne modifie aucun fichier.
```
Puis, après lecture du diagnostic :
```text
/modifier server/auth.py Corrige uniquement le contrôle du jeton expiré.
Conserve les interfaces existantes et ajoute les tests nécessaires.
```

## 6. Recherche, transactions et historique des modifications

| Commande | Utilité |
|---|---|
| `/search texte` | Recherche un texte dans les fichiers du projet et affiche fichier, ligne et extrait. |
| `/search texte --glob "*.py"` | Limite la recherche aux fichiers correspondant au motif glob. |
| `/workspace diff cible.py proposition.txt` | Prépare une transaction et affiche le diff sans encore modifier le fichier cible. |
| `/workspace apply ID` | Applique une transaction après confirmation. |
| `/workspace undo ID` | Restaure l'état antérieur d'une transaction appliquée après confirmation. |
| `/historique` | Affiche les dernières modifications enregistrées par l'historique local. |
| `/diff` | Affiche le diff de la dernière modification enregistrée. |
| `/diff fichier.py` | Limite le diff au fichier indiqué. |
| `/annuler` | Demande confirmation puis annule la dernière modification suivie par l'historique. |

`/annuler` ne remplace pas Git et ne peut annuler que les changements enregistrés dans le mécanisme d'historique de DarkCodex. Avant une tâche risquée, faites un commit ou une copie de sauvegarde.

## 7. Agent terminal : commandes système

| Commande | Fonction |
|---|---|
| `/run commande` | Exécute une commande dans le dossier du projet, affiche sa sortie et journalise le résultat. |
| `/install` | Détecte le gestionnaire de dépendances du projet et lance l'installation adaptée. |
| `/build` | Détecte et lance la commande de compilation/build adaptée au projet. |
| `/start` | Détecte et lance la commande de démarrage adaptée. |
| `/test` | Lance les tests via le détecteur de l'agent terminal. |
| `/lint` | Détecte et lance un outil de lint/qualité si disponible. |
| `/auto description` | Planifie une séquence de travail automatisée : analyse, proposition de fichiers et commandes, application et vérification selon le mode. |

Les commandes détectées dépendent des fichiers du projet : `package.json`, `pyproject.toml`, `requirements.txt`, fichiers Flutter, Rust, Go et outils installés. Si aucun gestionnaire ou script n'est reconnu, la commande peut indiquer qu'aucune commande n'a été détectée.

**Sécurité :** DarkCodex possède un filtre de commandes interdites et des demandes de confirmation. N'exécutez pas de commande destructive ou provenant d'une source inconnue. Lisez chaque commande proposée avant de l'autoriser.

### Exemple de cycle de développement
```text
/projet .
/install
/lint
/tests run
/build
/start
```
Le cycle exact varie selon la technologie. Vérifiez chaque code de sortie et testez l'application réellement.

## 8. Débogage et revue de code

| Commande | Utilité |
|---|---|
| `/debug description de l'erreur` | Analyse un message d'erreur ou un symptôme, recherche une cause probable et peut identifier un fichier/une ligne. |
| `/fix fichier` | Demande à l'agent de débogage de corriger le fichier cible. |
| `/review fichier` | Effectue une revue du fichier : qualité, erreurs potentielles, sécurité et maintenabilité. |

Méthode recommandée :
1. Reproduire l'erreur et conserver le message complet.
2. Lancer `/debug` avec le contexte, la commande exécutée et le résultat attendu.
3. Demander une explication avant la correction si la cause n'est pas claire.
4. Appliquer le correctif avec `/fix` ou `/modifier`.
5. Lire le diff avec `/diff`.
6. Lancer les tests et reproduire le scénario initial.

## 9. Git et GitHub

Toutes les opérations passent par `/git` et l'agent Git.

| Commande | Fonction |
|---|---|
| `/git status` | Affiche l'état du dépôt et l'explique. |
| `/git diff` | Affiche et résume les modifications non commitées. |
| `/git log` | Résume les derniers commits. |
| `/git branches` | Affiche les branches locales et distantes. |
| `/git commit message` | Prépare et effectue un commit avec le message donné ; le mode et les confirmations influencent l'exécution. |
| `/git push` | Envoie les commits locaux vers le dépôt distant après les contrôles/confirmations prévus. |
| `/git pull` | Récupère et intègre les changements distants. |
| `/git branch nom` | Crée une nouvelle branche. |
| `/git worktree list` | Liste les worktrees. |
| `/git worktree add branche` | Crée un worktree isolé pour la branche. |
| `/git worktree remove branche` | Supprime le worktree associé à la branche. |
| `/git explain HASH` | Explique un commit précis. |
| `/git resume` | Résume les changements du dépôt. |

Git doit être configuré avec un remote et des identifiants valides pour push/pull. Un commit local ne signifie pas que le code est déployé. Après un push, vérifiez l'état de la plateforme de déploiement et les logs.

## 10. Tests automatisés

| Commande | Fonction |
|---|---|
| `/tests run` | Détecte le framework et lance les tests avec confirmation. En cas d'échec, affiche les détails et peut analyser/corriger selon le mode. |
| `/tests ecrire fichier.py` | Analyse le fichier et génère un fichier de tests dans le dossier de tests approprié. |

Frameworks détectés dans le code :
- Python : pytest ou unittest.
- JavaScript : Jest ou script npm test.
- Flutter : flutter test.
- Rust : cargo test.
- Go : go test ./....

L'agent distingue notamment : aucun test détecté, erreur de lancement/import/compilation, tests échoués, couverture faible et tests réussis. Il peut effectuer jusqu'à trois tentatives de correction automatisée dans les cas pris en charge. Une génération de tests ne garantit pas leur pertinence : relisez les cas et vérifiez qu'ils testent le comportement attendu.

## 11. Sessions et consignes de projet

| Commande | Fonction |
|---|---|
| `/session save [nom]` | Sauvegarde les messages, modifications et commandes de la session dans les données de session locales ; demande confirmation. |
| `/session list` | Liste les sessions sauvegardées. |
| `/session resume [nom]` | Reprend une session sauvegardée. Sans nom, le mécanisme choisit la session par défaut/la plus récente selon son implémentation. |
| `/init` | Génère un fichier `AGENTS.md` contenant des consignes de projet que DarkCodex peut charger au démarrage. |

Dans `AGENTS.md`, documentez les commandes de test, la structure, les conventions, les règles de sécurité, les fichiers sensibles à ne pas toucher et les critères de validation.

## 12. Mémoire et langues

### Mémoire
| Commande | Fonction |
|---|---|
| `/memory CLE VALEUR` | Ajoute une connaissance à la mémoire persistante depuis le chat. |
| `/memoire` | Affiche le résumé de la mémoire locale. |
| `/oublier` | Efface la mémoire locale gérée par le module mémoire. |
| `/contexte TEXTE` | Enregistre le contexte du projet. |
| `darkcodex memory add CLE VALEUR --tags TAGS` | Ajoute une entrée SQLite depuis le terminal système. |
| `darkcodex memory search MOT --limit 20` | Recherche dans la mémoire locale. |
| `/task memory` | Affiche les statistiques et expériences opérationnelles enregistrées pour les missions. |
| `/task memory search MOTS` | Recherche une expérience opérationnelle liée à une mission. |

Il existe plusieurs niveaux : mémoire de préférences/faits, historique des messages, sessions sauvegardées et mémoire opérationnelle des missions. Ils ne sont pas interchangeables. La synchronisation cloud nécessite une session valide et un serveur accessible. N'y stockez pas de secrets, mots de passe ou clés privées.

### Langues
| Commande | Fonction |
|---|---|
| `/langues` | Liste les langues disponibles. |
| `/langue fr` | Définit le français comme langue active. |
| `/langue en` | Définit l'anglais comme langue active. |
| `/traduire texte` | Traduit le texte vers la langue active. |

Les codes présents dans le code source comprennent `fr`, `en`, `fon`, `yor`, `diu` et `wol`. La qualité et la couverture des traductions peuvent varier selon les chaînes réellement traduites.

## 13. Skills : compétences réutilisables

| Commande | Fonction |
|---|---|
| `/skills list` | Liste les compétences locales et leurs descriptions. |
| `/skills create nom description` | Crée une compétence personnalisée dans le dossier de skills du projet ou de l'utilisateur. |
| `/skills show nom` | Affiche le contenu d'une compétence. |
| `/skills use nom mission` | Charge une compétence et l'applique à la mission fournie. |

Une skill est une procédure réutilisable, pas un plugin magique. Écrivez des instructions précises, les entrées nécessaires, les étapes et les critères de réussite. N'exécutez que des compétences dont vous comprenez les actions.

## 14. Sous-agents spécialisés

| Commande | Fonction |
|---|---|
| `/agents list` | Liste les rôles disponibles. |
| `/agents run ROLE mission` | Demande à un spécialiste de traiter une mission et enregistre un rapport. |
| `/agents team mission` | Fait collaborer plusieurs spécialistes sur une même mission. |
| `/agents reports` | Liste les rapports récents du projet. |

Rôles définis dans le code :
- `architect` : architecture, dépendances et conception.
- `developer` : implémentation et maintenabilité.
- `tester` : scénarios de test, limites et régressions.
- `debugger` : causes racines et diagnostic reproductible.
- `reviewer` : sécurité, qualité, performance et maintenabilité.
- `documenter` : documentation technique et procédures.

Exemple : `/agents run reviewer Audite le module d'authentification sans modifier les fichiers.`

## 15. Orchestrateur de missions multi-étapes

| Commande | Fonction |
|---|---|
| `/task mission détaillée` | Planifie puis exécute une mission en étapes dépendantes. |
| `/task list` | Liste les missions enregistrées. |
| `/task resume IDENTIFIANT` | Reprend une mission interrompue à partir de son identifiant. |
| `/task memory` | Affiche les statistiques et les expériences récentes. |
| `/task memory search MOTS` | Recherche dans les expériences enregistrées. |
| `/task learn` | Affiche le rapport d'apprentissage adaptatif et les stratégies évaluées. |
| `/task learn search MOTS` | Filtre le rapport d'apprentissage sur une recherche. |

Les plans peuvent contenir des étapes d'analyse, commande, modification, création ou délégation. Une étape peut être en attente, en cours, terminée ou nécessiter une revue. L'orchestrateur ne doit pas être considéré comme une garantie de réussite : inspectez les rapports et vérifiez les résultats.

## 16. Serveurs MCP et outils externes

| Commande | Fonction |
|---|---|
| `/mcp list` | Liste les serveurs MCP configurés. |
| `/mcp add nom commande arguments...` | Enregistre un serveur MCP de type stdio dans la configuration. |
| `/mcp tools serveur` | Démarre le serveur indiqué pour découvrir les outils qu'il expose. |
| `/mcp call serveur outil '{"cle":"valeur"}'` | Appelle un outil MCP avec des arguments JSON objet après confirmation. |

Exemple de principe :
```text
/mcp add mon-serveur npx -y paquet-mcp
/mcp tools mon-serveur
/mcp call mon-serveur nom_outil '{"query":"documentation"}'
```
Les noms de paquet et arguments sont propres au serveur choisi. Un serveur MCP est un programme externe : vérifiez sa provenance, ses permissions et les données qu'il peut lire ou modifier. L'appel d'outil demande une confirmation dans le code.

## 17. Hooks de projet

| Commande | Fonction |
|---|---|
| `/hooks list` | Liste les hooks configurés dans le projet. |
| `/hooks add before_command COMMANDE` | Ajoute une commande exécutée avant une commande terminal. |
| `/hooks add after_command COMMANDE` | Ajoute une commande exécutée après une commande terminal. |
| `/hooks add before_task COMMANDE` | Ajoute une commande exécutée avant une tâche. |
| `/hooks add after_task COMMANDE` | Ajoute une commande exécutée après une tâche. |

Un hook est un script automatique. Testez-le manuellement avant de l'ajouter et évitez les suppressions, déploiements ou opérations irréversibles automatiques.

## 18. Processus en arrière-plan

| Commande | Fonction |
|---|---|
| `/process start commande` | Démarre une commande en arrière-plan et enregistre son identifiant, PID et journal. |
| `/process list` | Liste les processus suivis et indique s'ils sont actifs. |
| `/process stop ID` | Arrête un processus suivi. |
| `/process logs ID` | Affiche le journal du processus. |

Exemple :
```text
/process start python server.py
/process list
/process logs IDENTIFIANT
/process stop IDENTIFIANT
```
Vérifiez le port, le dossier de travail et les variables d'environnement avant le lancement d'un serveur.

## 19. Comment obtenir de meilleurs résultats

### 19.1 La formule d'une bonne demande
Une demande efficace contient :
1. **Contexte** : nom du projet, technologie, environnement et fichiers concernés.
2. **Objectif** : résultat précis à obtenir.
3. **Problème observé** : message d'erreur complet et étapes pour le reproduire.
4. **Contraintes** : ce qui ne doit pas être modifié, versions, compatibilité et sécurité.
5. **Méthode** : analyse d'abord, puis proposition, modification, tests.
6. **Validation** : critères permettant de dire que le travail est terminé.

### 19.2 Exemple de demande complète
```text
Je travaille sur une API FastAPI avec PostgreSQL.
Le problème se trouve dans server/auth.py : un jeton expiré n'est pas refusé.
Analyse d'abord le flux d'authentification et les tests existants.
Ne modifie pas le schéma de base de données.
Propose la cause, puis corrige uniquement les fichiers nécessaires.
Ajoute des tests pour jeton valide, expiré et malformé.
Exécute les tests, affiche le diff et indique précisément les résultats.
```

### 19.3 Méthode de travail recommandée
1. Ouvrir le bon dossier.
2. Lancer `/projet .`.
3. Lire les fichiers concernés avec `/lire`.
4. Demander un diagnostic et un plan avant toute grosse modification.
5. Utiliser le mode `suggest) pour conserver le contrôle.
6. Faire une sauvegarde Git.
7. Modifier une petite partie à la fois.
8. Examiner `/diff`.
9. Exécuter `/tests run`, `/lint` et le build adapté.
10. Tester manuellement l'application.
11. Committer puis pousser seulement après validation.

### 19.4 Réduire la consommation de tokens
- Poser une question précise au lieu de demander « améliore tout ».
- Indiquer les fichiers pertinents plutôt que d'envoyer tout le dépôt.
- Demander un résumé avant de demander une refonte.
- Fractionner les travaux en étapes.
- Définir un plafond avec `/limite`.
- Surveiller `/cout` et `/solde`.

## 20. Sécurité et protection du travail

- Ne jamais coller une clé API, un mot de passe, un jeton d'accès, un fichier `.env` ou une clé privée dans une demande.
- Le scanner de contexte ignore plusieurs répertoires volumineux et fichiers sensibles connus, mais cela ne remplace pas une vérification manuelle.
- Ne pas exécuter une commande terminal ou un serveur MCP sans comprendre ses effets.
- Conserver le mode `suggest` tant que l'on ne maîtrise pas les opérations.
- Sauvegarder avec Git avant les changements importants.
- Examiner chaque diff et chaque fichier généré.
- Tester sur une copie ou une branche avant la production.
- Ne pas confondre push GitHub et déploiement réussi.
- Ne pas considérer les réponses de l'IA comme des preuves : vérifier dans le terminal et sur l'application.

## 21. Dépannage

| Symptôme | Vérifications et actions |
|---|---|
| `darkcodex: command not found` | Vérifier l'installation, l'environnement Python actif et PATH ; rouvrir le terminal. |
| `doctor` signale un fournisseur absent | Vérifier la configuration du fournisseur, sa CLI et la clé requise. |
| Connexion refusée/expirée | Vérifier Internet, lancer `/login`, puis `/status`. |
| Solde insuffisant | Consulter `/solde` et la page `/plans`. |
| Le projet n'est pas compris | Vérifier le dossier courant, lancer `/projet .`, donner les fichiers et utiliser `/contexte`. |
| Fichier introuvable | Vérifier le chemin relatif depuis le dossier du projet et son orthographe. |
| Aucun test détecté | Vérifier le framework et la présence des tests/configurations attendues. |
| Build ou lint introuvable | Installer les dépendances et vérifier les scripts/fichiers de configuration du projet. |
| Commande bloquée | Lire le motif du filtre de sécurité ; ne pas contourner aveuglément la protection. |
| MCP ne démarre pas | Vérifier la commande, les arguments, le runtime et les logs du serveur MCP. |
| Processus bloqué | Utiliser `/process list`, consulter `/process logs ID`, puis arrêter si nécessaire. |
| Modifications inattendues | Arrêter l'automatisation, consulter `/diff` et `/historique`, restaurer via `/annuler` ou Git. |

## 22. Référence : commandes à connaître

### Dans le chat
`/help`, `/exit`, `/quit`, `/clear`, `/mode`, `/ask`, `/config`, `/memory`, `/memoire`, `/oublier`, `/contexte`, `/langues`, `/langue`, `/traduire`, `/dicter`, `/login`, `/logout`, `/solde`, `/plans`, `/status`, `/parrainer`, `/cout`, `/limite`, `/projet`, `/lire`, `/corriger`, `/expliquer`, `/generer`, `/resume`, `/modifier`, `/creer`, `/refactoriser`, `/search`, `/workspace`, `/historique`, `/diff`, `/annuler`, `/run`, `/install`, `/build`, `/start`, `/test`, `/lint`, `/auto`, `/debug`, `/fix`, `/review`, `/git`, `/tests`, `/session`, `/init`, `/skills`, `/agents`, `/task`, `/mcp`, `/hooks`, `/process`.

### En terminal système
`darkcodex`, `darkcodex chat`, `darkcodex ask`, `darkcodex scan`, `darkcodex run`, `darkcodex init`, `darkcodex memory add`, `darkcodex memory search`, `darkcodex config`, `darkcodex doctor`, `darkcodex handshake`, `darkcodex update`, `darkcodex --version`, `darkcodex --help`.

## 23. Note de compatibilité et transparence

Le code source contient des commandes historiques et des commandes récentes. Certaines lignes de l'aide imprimée ne correspondent pas toujours exactement aux chemins de traitement du routeur : par exemple, `/ask` est traité dans le chat et la CLI ponctuelle, tandis que plusieurs noms historiques sont traités par un routeur séparé. Si une commande listée ici n'est pas reconnue par votre version, lancez `/help`, vérifiez `darkcodex --help` et mettez à jour DarkCodex. La disponibilité des actions dépend également du plan, du système d'exploitation, des programmes installés, du réseau et des permissions.

**Fin du manuel.** Apprendre une commande signifie comprendre son utilité, les données qu'elle utilise, les changements qu'elle peut effectuer, les confirmations qu'elle demande et la manière de vérifier son résultat.
