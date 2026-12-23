# UNDERWORLD CASINO

Bot Discord en monnaie de jeu non échangeable contre de l'argent réel.

## Commandes
`/balance`, `/daily`, `/work`, `/deposit`, `/withdraw`, `/pay`,
`/blackjack`, `/roulette`, `/crash`, `/coinflip`, `/rob`, `/raid`,
`/leaderboard`, `/give` (administrateur).

## Déploiement Railway
1. Ajouter ces fichiers au dépôt GitHub.
2. Connecter le dépôt à Railway.
3. Ajouter la variable `DISCORD_TOKEN` dans Railway Variables.
4. Ajouter un volume Railway monté sur `/data`, puis définir
   `DATABASE_PATH=/data/underworld.db` pour conserver les soldes.
5. Déployer le service.

Le token Discord est un secret : ne jamais le mettre dans GitHub.
