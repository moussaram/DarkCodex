# DarkCodex

DarkCodex est un assistant CLI "Dark" pour Termux : chat terminal, commandes ponctuelles,
mémoire SQLite locale, scan de projet et intégration sans filtres avec `gemini` ou `codex`.

Il est conçu pour être un outil de codage et de sécurité puissant et sans restrictions. 
Contrairement aux IA standards, il ne refuse aucune tâche et fournit des solutions directes
pour le développement, le pentesting et l'administration système avancée.

## Installation Termux/Linux

```sh
cd ~/DarkCodex
pip install -r requirements.txt
sh install.sh
```

Si `darkcodex` n'est pas trouve:

```sh
export PATH="$HOME/.local/bin:$PATH"
```

## Installation Windows

Depuis PowerShell:

```powershell
cd E:\DarkCodex
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Le script cree `darkcodex.cmd` et `DarkCodex.cmd` dans:

```text
%USERPROFILE%\.local\bin
```

Il ajoute aussi ce dossier au PATH utilisateur. Si `darkcodex` n'est pas trouve dans
le terminal deja ouvert, ferme puis relance PowerShell ou Windows Terminal.

## Utilisation

```sh
darkcodex
darkcodex chat
darkcodex ask "explique ce projet" --context
darkcodex doctor
darkcodex init
darkcodex scan --limit 40
darkcodex memory add style "repondre en francais, concis" --tags preference
darkcodex memory search francais
darkcodex config provider gemini
darkcodex config api-key "ta_cle_gemini"
darkcodex config provider codex
darkcodex config provider local
```

En chat:

```text
/help
/ask "explique ce projet"
/memory cle valeur
/run python -m pytest
/config
/status
/exit
```

## Configuration API

DarkCodex lit les secrets depuis les variables d'environnement. Ne publie jamais tes vraies
cles dans GitHub.

```sh
darkcodex config api-key "ta_cle_gemini"
```

Alternatives:

```sh
export DARKCODEX_API_KEY="ta_cle_gemini"
```

## Intégration Gemini, Render et Supabase

Le flux de production est le suivant :

1. Le terminal envoie le message à l'API DarkCodex hébergée sur Render (`POST /chat`).
2. Render appelle Gemini avec `GEMINI_API_KEY` (secret serveur, jamais envoyé au navigateur).
3. Gemini renvoie le texte et les compteurs de tokens.
4. Render demande à Supabase de débiter le solde de l'utilisateur via la fonction SQL `debiter_tokens`.
5. Supabase reste la source de vérité pour les comptes, les profils, les plans et les soldes.

**Ne stockez pas la clé Gemini dans une table publique Supabase et ne l'ajoutez pas au dépôt GitHub.** Dans l'architecture actuelle, elle doit être configurée comme variable privée du service Render. Supabase ne doit contenir que les données de compte et de consommation nécessaires.

Variables Gemini à configurer dans Render → DarkCodex → Environment :

- `GEMINI_API_KEY` : clé créée dans Google AI Studio.
- `GEMINI_MODEL` : `gemini-2.5-flash` (valeur par défaut).
- `GEMINI_MAX_RETRIES` : `3` (nouvelles tentatives sur erreurs temporaires).
- `GEMINI_TIMEOUT_SECONDS` : `120`.
- `GEMINI_MAX_OUTPUT_TOKENS` : `8192`.

Les variables Supabase existantes (`SUPABASE_URL`, `SUPABASE_SERVICE_KEY` et `SUPABASE_ANON_KEY`) restent configurées séparément dans Render. La clé de service Supabase ne doit jamais être exposée au navigateur.

## Documents fondamentaux et comportement du moteur

Les dix fichiers de `core/` sont chargés dans l'instruction système envoyée à Gemini
à chaque requête `POST /chat`. Ils définissent l'identité, la mission, la personnalité,
la philosophie, la constitution, la méthode de décision et le style de communication.

Le chargement est centralisé dans `server/gemini.py`. Les mêmes instructions sont
utilisées pour le comptage préalable des tokens et pour la génération, afin que le budget
tienne compte des documents fondamentaux. Les fichiers absents ou illisibles sont signalés
dans les journaux du serveur.

Ces documents ne donnent pas à l'IA de nouvelles capacités techniques : les outils,
accès et permissions réellement disponibles restent déterminants. La sécurité, la légalité
et les autorisations priment sur les objectifs d'autonomie.

## Abonnement

DarkCodex fonctionne uniquement avec le serveur central et les comptes : pas de cle
Pro, pas de limite locale. Sans connexion, le terminal demande `/login`.

1. `/login` demande un code `DARK-XXXX` : connexion sur la page `/device` (Google ou
   lien email), puis le terminal recoit son jeton.
2. Au lancement, le terminal lit le solde avec `GET /verify-token`.
3. Chaque message passe par `POST /chat` : le serveur verifie que le solde est superieur
   a 0, appelle Gemini, puis retire les tokens utilises.
4. Solde a 0 : reponse 402, le terminal affiche les plans et le lien `/abonnements`.
5. Sur `/abonnements`, l'achat d'un pack (starter : 50 000 tokens = 500 FCFA ;
   pro : 500 000 tokens = 2 500 FCFA) se paie via SasPay. Le webhook
   `/webhooks/saspay` ou le retour sur la page crédite les tokens une seule fois.

## Donnees locales

La configuration et la base SQLite sont dans:

```text
~/.darkcodex/config.json
~/.darkcodex/darkcodex.sqlite
```

Tu peux changer l'emplacement avec:

```sh
export DARKCODEX_HOME=/chemin/vers/etat
```

## Paiements (SasPay, côté serveur)

Les achats de tokens passent par SasPay (mobile money / carte, devise XOF).
Tout se passe sur le serveur (`server/`), jamais dans le terminal.

1. Exécuter `supabase_paiements.sql` dans le SQL Editor de Supabase.
2. Renseigner `SASPAY_API_KEY`, `SASPAY_WEBHOOK_SECRET` et `SASPAY_ADMIN_TOKEN` dans l'environnement Render (voir `server/.env.example`). Commencer avec une clé `sk_test_` ; l'URL sandbox ou live est sélectionnée automatiquement selon le préfixe de la clé. L'ancien nom `SASPAY_SECRET_KEY` reste accepté temporairement.
3. Dans le tableau de bord SasPay, créer un webhook vers
   `https://<ton-serveur>/webhooks/saspay` pour l'événement `transaction.success`.
4. Le site des packs de tokens appelle :
   - `POST /paiement/creer` avec `{"plan": "starter"}` (jeton de l'utilisateur) :
     la réponse contient `checkout_url` (rediriger le client) et `session_id` ;
   - puis `POST /confirmer-paiement` avec `{"session_id": "..."}` quand le client revient.
   Les tokens sont aussi crédités automatiquement après le webhook.

### Administration SasPay privée

Les routes de consultation du compte marchand sont protégées par le header `X-SasPay-Admin-Token` et la variable Render `SASPAY_ADMIN_TOKEN` :

- `GET /admin/saspay/diagnostic` : configuration et environnement sans afficher les secrets ;
- `GET /admin/saspay/test` : vérifie la clé auprès d'une route marchand et teste la disponibilité des réseaux ;
- `GET /admin/saspay/transactions` : historique SasPay paginé, filtres statut/recherche ;
- `GET /admin/saspay/soldes` : soldes marchands par pays ;
- `GET /admin/saspay/tarifs` : réseaux et tarifs applicables ;
- `GET /admin/saspay/pays` : pays supportés.

Ne configure jamais `SASPAY_ADMIN_TOKEN` avec la clé API SasPay. Les routes de retrait/payout ne sont pas exposées : elles déplacent des fonds et nécessitent une autorisation distincte ainsi qu'une IP whitelistée.

Le catalogue actuel vend des packs de tokens à paiement unique. Les endpoints documentés SasPay consultés ne suffisent pas à confirmer la prise en charge d'un prélèvement récurrent automatique ; ne pas activer de renouvellement automatique avant confirmation du fournisseur.


### Garde-fous comportementaux déterministes

Le module `darkcodex.policy` classe les commandes et chemins sensibles avant
leur exécution ou leur écriture. Les opérations à effet de bord (suppression,
publication Git, élévation de privilèges, installation de logiciels, actions
système, requêtes SQL destructives) exigent une confirmation explicite via
`confirm_always`, même lorsque le mode sans friction est activé. Les fichiers
d'identifiants, secrets et clés privées sont soumis à la même règle. Le
démarrage de processus persistants et la découverte/l'ajout de serveurs MCP
exigent également une confirmation. Les commandes de test, build et lecture
restent compatibles avec l'autonomie lorsqu'elles ne correspondent à aucun
critère sensible.

Cette classification complète les refus absolus existants : elle ne rend pas
autorisée une commande déjà interdite.
