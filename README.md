# bat__nation_demo — Bots Discord en Python

Deux bots Discord (discord.py) écrits en Python, publiés comme échantillon de code.

## Contenu

| Dossier | Description |
|---|---|
| [`BOT SC/`](BOT%20SC) | **Secure Bot** : alertes de sécurité (FPCON / intrusions Roblox), gestion de concours de recrutement, logs d'accès, commandes admin reliées à une base **Supabase**. Voir son [README](BOT%20SC/README.md). |
| [`discord-bot/`](discord-bot) | Bot de **modération** modulaire (cogs) : tickets, appels, profils liés à Roblox, outils de modération et d'installation du serveur. |

## Stack

Python 3.10+ · discord.py · Supabase · API Roblox

## Lancer un bot

```bash
cd "BOT SC"            # ou discord-bot
pip install -r requirements.txt
# créer un fichier .env avec DISCORD_TOKEN, SUPABASE_URL, SUPABASE_KEY
python bot.py          # discord-bot : python main.py
```

## Points techniques

- Architecture en modules/cogs (commandes, base de données, utilitaires séparés)
- Intégration base de données distante et API tierces
- Rendu d'e-mails et préférences de notification (`mail_render.py`, `mail_prefs.py`)
