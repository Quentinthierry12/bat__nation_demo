# Discord Register — Messages préfaits envoyés en DM via /dm_preset.
# Chaque preset : un embed (titre + description + étapes) et, si besoin, un bouton
# "Se connecter à Secure Office".

import discord
from discord_register.utils import LOGIN_URL


def _login_view() -> discord.ui.View:
    v = discord.ui.View(timeout=None)
    v.add_item(discord.ui.Button(
        label="Se connecter à Secure Office",
        style=discord.ButtonStyle.link,
        url=LOGIN_URL,
    ))
    return v


# clé -> définition. `login=True` ajoute le bouton de connexion web.
PRESETS = {
    "reconnect_web": {
        "label": "Se reconnecter via le web",
        "title": "Reconnecte-toi à Secure Office",
        "color": 0xf59e0b,
        "login": True,
        "desc": ("Pour **synchroniser ton compte** sur **{guild}**, tu dois te reconnecter "
                 "une fois sur le web avec ton compte **Discord**. Ça relie tes données à ton "
                 "compte sécurisé."),
        "fields": [
            ("1⃣ Connexion", "Clique sur **Se connecter à Secure Office** ci-dessous."),
            ("2⃣ Discord", "Connecte-toi avec **Discord** et autorise l'accès."),
            ("3⃣ Terminé", "Tes données sont automatiquement resynchronisées. Tu peux relancer **/register** si besoin."),
        ],
    },
    "account_reset": {
        "label": "Compte réinitialisé — reconnexion + /register",
        "title": "Ton compte Secure Office a été réinitialisé",
        "color": 0xef4444,
        "login": True,
        "desc": ("Ton compte sur **{guild}** a été remis à zéro. Pour le recréer, reconnecte-toi "
                 "sur le web puis refais ton enregistrement."),
        "fields": [
            ("1⃣ Reconnexion", "Clique sur **Se connecter à Secure Office** et connecte-toi avec **Discord**."),
            ("2⃣ /register", "Reviens sur le serveur et lance **/register** pour recréer ta fiche."),
        ],
    },
    "register_reminder": {
        "label": "Rappel : faire /register",
        "title": "Pense à t'enregistrer",
        "color": 0x4f46e5,
        "login": False,
        "desc": ("Tu n'es pas encore dans l'organigramme de **{guild}**. Lance **/register** "
                 "sur le serveur pour rejoindre l'organigramme militaire."),
        "fields": [
            ("Pré-requis", "Connecte-toi d'abord une fois sur le web (le bot te donnera le lien si besoin)."),
            ("Puis", "Tape **/register** identité grade email."),
        ],
    },
    "email_setup": {
        "label": "Configurer ton email de notifications",
        "title": "Configure ton adresse de notifications",
        "color": 0x10b981,
        "login": False,
        "desc": ("Choisis l'adresse qui recevra tes notifications militaires (promotions, etc.) "
                 "sur **{guild}**."),
        "fields": [
            ("Commande", "Lance **/notif_email** sur le serveur et sélectionne ton adresse."),
        ],
    },
    "welcome": {
        "label": "Bienvenue / onboarding",
        "title": "Bienvenue sur Secure Office",
        "color": 0x4f46e5,
        "login": True,
        "desc": ("Bienvenue sur **{guild}** ! Voici comment démarrer en 2 étapes."),
        "fields": [
            ("1⃣ Connexion web", "Clique sur **Se connecter à Secure Office** et connecte-toi avec **Discord**."),
            ("2⃣ /register", "Lance **/register** sur le serveur pour créer ta fiche militaire."),
        ],
    },
    "maintenance": {
        "label": "Maintenance — reconnexion requise",
        "title": "Maintenance Secure Office",
        "color": 0xf59e0b,
        "login": True,
        "desc": ("Une maintenance a eu lieu sur **{guild}**. Par sécurité, reconnecte-toi une "
                 "fois sur le web pour réactiver ta session."),
        "fields": [
            ("Reconnexion", "Clique sur **Se connecter à Secure Office** ci-dessous."),
        ],
    },
}


def preset_keys() -> list:
    return list(PRESETS.keys())


def build_preset(key: str, guild_name: str = "Secure Office"):
    """Retourne (embed, view|None) pour le preset demandé, ou (None, None) si inconnu."""
    p = PRESETS.get(key)
    if not p:
        return None, None
    embed = discord.Embed(
        title=p["title"],
        description=p["desc"].format(guild=guild_name),
        color=p.get("color", 0x4f46e5),
    )
    for name, value in p.get("fields", []):
        embed.add_field(name=name, value=value, inline=False)
    embed.set_footer(text="DoD Secure Office • Military Organigram")
    view = _login_view() if p.get("login") else None
    return embed, view
