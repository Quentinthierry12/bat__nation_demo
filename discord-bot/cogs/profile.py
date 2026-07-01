"""
Cog pour la commande /profile
"""
import discord
from discord import app_commands
from discord.ext import commands
import os
from utils.database import Database
from utils.embeds import EmbedBuilder

class Profile(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = Database()
        self.embeds = EmbedBuilder()
        self.website_url = os.getenv('WEBSITE_URL', 'https://your-website.com')
    
    @app_commands.command(name="profile", description="Génère un lien vers le profil d'un utilisateur Roblox")
    @app_commands.describe(roblox_id="L'ID Roblox de l'utilisateur")
    async def profile(self, interaction: discord.Interaction, roblox_id: int):
        """Commande /profile pour générer un lien vers le casier d'un utilisateur"""
        try:
            # Récupérer les statistiques et sanctions
            stats = await self.db.get_user_stats(roblox_id)
            sanctions = await self.db.get_user_sanctions(roblox_id, active_only=True)
            
            # Récupérer le nom d'utilisateur depuis les stats ou la première sanction
            roblox_username = "Unknown"
            if stats:
                roblox_username = stats.get('roblox_username', 'Unknown')
            elif sanctions:
                roblox_username = sanctions[0].get('roblox_username', 'Unknown')
            
            # Créer l'embed
            embed = self.embeds.create_profile_embed(
                roblox_id=roblox_id,
                roblox_username=roblox_username,
                stats=stats,
                sanctions=sanctions,
                website_url=self.website_url
            )
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors de la récupération du profil: {str(e)}",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Profile(bot))

