"""
Point d'entrée principal du bot Discord
"""
import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

# Configuration des intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True

# Créer le bot avec les commandes slash
bot = commands.Bot(command_prefix='!', intents=intents)

@bot.event
async def on_ready():
    print(f'{bot.user} est connecté!')
    print(f'Bot ID: {bot.user.id}')
    print(f'Serveurs: {len(bot.guilds)}')
    
    # Charger les cogs
    try:
        await bot.load_extension('cogs.moderation')
        await bot.load_extension('cogs.appeals')
        await bot.load_extension('cogs.profile')
        await bot.load_extension('cogs.tickets')
        await bot.load_extension('cogs.setup')
        print('Tous les cogs ont été chargés avec succès!')
    except Exception as e:
        print(f'Erreur lors du chargement des cogs: {e}')
    
    # Synchroniser les commandes slash
    try:
        synced = await bot.tree.sync()
        print(f'{len(synced)} commande(s) slash synchronisée(s)!')
    except Exception as e:
        print(f'Erreur lors de la synchronisation des commandes: {e}')

@bot.event
async def on_command_error(ctx, error):
    """Gestion des erreurs de commandes"""
    if isinstance(error, commands.CommandNotFound):
        return
    elif isinstance(error, commands.MissingPermissions):
        await ctx.send("Vous n'avez pas les permissions nécessaires pour cette commande.")
    else:
        print(f'Erreur: {error}')

if __name__ == '__main__':
    token = os.getenv('DISCORD_TOKEN')
    if not token:
        print("DISCORD_TOKEN n'est pas défini dans les variables d'environnement!")
        exit(1)
    
    bot.run(token)

