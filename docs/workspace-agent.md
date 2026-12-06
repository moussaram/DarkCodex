# Espace de travail agentique — recherche, diff et reprise

## Recherche dans le projet

- `/search texte` recherche sans tenir compte de la casse dans les fichiers texte du projet.
- `/search texte --glob "*.py"` limite les résultats à un motif de fichiers.
- La sortie est bornée à 100 correspondances et les dossiers générés, dépendances et fichiers secrets sont ignorés.

## Modifications réversibles

1. Placez le contenu proposé dans un fichier temporaire du projet.
2. Lancez `/workspace diff chemin/cible.py chemin/proposition.py`.
3. Vérifiez l'aperçu unifié et l'identifiant de transaction.
4. Appliquez avec `/workspace apply IDENTIFIANT` après confirmation.
5. Restaurez avec `/workspace undo IDENTIFIANT` si nécessaire.

Chaque transaction conserve avant/après et leurs empreintes SHA-256. L'application est refusée si le fichier cible a changé depuis l'aperçu ; l'annulation est refusée si le fichier a été modifié après l'application. Les écritures passent par un fichier temporaire puis un remplacement atomique.

## Équipe de sous-agents

`/agents team mission` exécute les cinq rôles indépendants avec au plus trois tâches simultanées. Les rapports sont affichés dans l'ordre des rôles et une synthèse est écrite dans `.darkcodex/agents/`. Une erreur d'un agent est capturée et signalée sans effacer les rapports réussis.

## Limites de validation

Les tests automatisés vérifient la recherche, les transactions, la concurrence et les erreurs locales. Le déploiement Render et un test réel sur Termux doivent encore être contrôlés dans leurs environnements respectifs ; une CI verte ne remplace pas ces vérifications.
