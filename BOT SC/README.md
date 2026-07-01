# 🤖 Secure Bot (Discord)

[![Library](https://img.shields.io/badge/library-discord.py-blue.svg)](https://github.com/Rapptz/discord.py)
[![Python](https://img.shields.io/badge/python-3.10+-yellow.svg)](https://www.python.org/)

**Secure Bot** est le compagnon automatisé de l'écosystème Secure Office sur Discord. Il permet de lier vos serveurs de communication aux opérations de sécurité et de recrutement.

## 🚀 Fonctionnalités

- **Alertes de Sécurité** : Notification instantanée dans les salons dédiés lors de déclenchement d'alertes FPCON ou d'intrusions détectées sur Roblox.
- **Gestion des Concours** : Commandes pour créer, lister et gérer les concours de recrutement directement depuis Discord.
- **Logs d'Accès** : Flux continu des logs d'accès pour une surveillance passive par les modérateurs.
- **Commandes Administrateur** : Interaction avec la base de données Supabase pour réinitialiser des accès ou vérifier le statut d'un utilisateur.

## 🛠️ Installation

1. **Prérequis** :
   - Python 3.10 ou supérieur.
   - Un token de bot Discord via le [Developer Portal](https://discord.com/developers/applications).

2. **Dépendances** :
   ```bash
   pip install -r requirements.txt
   ```

3. **Configuration** :
   - Créez un fichier `.env` basé sur `.env.example`.
   - Remplissez votre `DISCORD_TOKEN`, `SUPABASE_URL`, et `SUPABASE_KEY`.

4. **Lancement** :
   ```bash
   python bot.py
   ```

## 📂 Structure

- `bot.py` : Script principal contenant le client Discord et les gestionnaires de commandes.
- `discord_contests/` : Logique spécifique à la gestion des concours via Discord.
- `requirements.txt` : Liste des packages Python nécessaires.

---
Développé par l'équipe Secure Office.
