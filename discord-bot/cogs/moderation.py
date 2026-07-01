"""
Cog pour les commandes de modération
"""
import discord
from discord import app_commands
from discord.ext import commands
from utils.database import Database
from utils.permissions import PermissionChecker
from utils.embeds import EmbedBuilder
from datetime import datetime, timedelta
import json

class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = Database()
        self.permissions = PermissionChecker()
        self.embeds = EmbedBuilder()
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Vérifie les permissions avant d'exécuter une commande"""
        if not self.permissions.can_moderate(interaction.user):
            await interaction.response.send_message(
                "Vous n'avez pas les permissions nécessaires pour utiliser cette commande.",
                ephemeral=True
            )
            return False
        return True
    
    @app_commands.command(name="ban", description="Bannit un utilisateur Roblox")
    @app_commands.describe(
        roblox_id="L'ID Roblox de l'utilisateur",
        roblox_username="Le nom d'utilisateur Roblox",
        reason="La raison du ban",
        duration_days="Durée du ban en jours (optionnel, permanent si non spécifié)",
        team_restrictions='Restrictions d\'équipe au format JSON. Ex: {"Police": "Freekill"}'
    )
    async def ban(self, interaction: discord.Interaction, roblox_id: int, 
                  roblox_username: str, reason: str, duration_days: int = None,
                  team_restrictions: str = None):
        """Commande pour bannir un utilisateur Roblox"""
        if not await self.interaction_check(interaction):
            return
        
        try:
            end_date = None
            if duration_days:
                end_date = datetime.now() + timedelta(days=duration_days)

            restrictions = None
            if team_restrictions:
                try:
                    restrictions = json.loads(team_restrictions)
                except json.JSONDecodeError:
                    await interaction.response.send_message(
                        "Le format des restrictions d'équipe est un JSON invalide.",
                        ephemeral=True
                    )
                    return
            
            sanction = await self.db.add_sanction(
                roblox_user_id=roblox_id,
                roblox_username=roblox_username,
                moderator_id=str(interaction.user.id),
                moderator_username=str(interaction.user),
                action_type='ban',
                reason=reason,
                end_date=end_date,
                team_restrictions=restrictions
            )
            
            embed = self.embeds.create_sanction_embed(sanction, interaction.user)
            embed.set_author(name=f"Modérateur: {interaction.user.display_name}", 
                           icon_url=interaction.user.display_avatar.url)
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur lors de l'ajout de la sanction: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="warn", description="Avertit un utilisateur Roblox")
    @app_commands.describe(
        roblox_id="L'ID Roblox de l'utilisateur",
        roblox_username="Le nom d'utilisateur Roblox",
        reason="La raison de l'avertissement",
        team_restrictions='Restrictions d\'équipe au format JSON. Ex: {"Police": "Freekill"}'
    )
    async def warn(self, interaction: discord.Interaction, roblox_id: int,
                   roblox_username: str, reason: str, team_restrictions: str = None):
        """Commande pour avertir un utilisateur Roblox"""
        if not await self.interaction_check(interaction):
            return
        
        try:
            restrictions = None
            if team_restrictions:
                try:
                    restrictions = json.loads(team_restrictions)
                except json.JSONDecodeError:
                    await interaction.response.send_message(
                        "Le format des restrictions d'équipe est un JSON invalide.",
                        ephemeral=True
                    )
                    return

            sanction = await self.db.add_sanction(
                roblox_user_id=roblox_id,
                roblox_username=roblox_username,
                moderator_id=str(interaction.user.id),
                moderator_username=str(interaction.user),
                action_type='warn',
                reason=reason,
                team_restrictions=restrictions
            )
            
            embed = self.embeds.create_sanction_embed(sanction, interaction.user)
            embed.set_author(name=f"Modérateur: {interaction.user.display_name}",
                           icon_url=interaction.user.display_avatar.url)
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur lors de l'ajout de la sanction: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="kick", description="Expulse un utilisateur Roblox")
    @app_commands.describe(
        roblox_id="L'ID Roblox de l'utilisateur",
        roblox_username="Le nom d'utilisateur Roblox",
        reason="La raison de l'expulsion",
        team_restrictions='Restrictions d\'équipe au format JSON. Ex: {"Police": "Freekill"}'
    )
    async def kick(self, interaction: discord.Interaction, roblox_id: int,
                   roblox_username: str, reason: str, team_restrictions: str = None):
        """Commande pour expulser un utilisateur Roblox"""
        if not await self.interaction_check(interaction):
            return
        
        try:
            restrictions = None
            if team_restrictions:
                try:
                    restrictions = json.loads(team_restrictions)
                except json.JSONDecodeError:
                    await interaction.response.send_message(
                        "Le format des restrictions d'équipe est un JSON invalide.",
                        ephemeral=True
                    )
                    return

            sanction = await self.db.add_sanction(
                roblox_user_id=roblox_id,
                roblox_username=roblox_username,
                moderator_id=str(interaction.user.id),
                moderator_username=str(interaction.user),
                action_type='kick',
                reason=reason,
                team_restrictions=restrictions
            )
            
            embed = self.embeds.create_sanction_embed(sanction, interaction.user)
            embed.set_author(name=f"Modérateur: {interaction.user.display_name}",
                           icon_url=interaction.user.display_avatar.url)
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur lors de l'ajout de la sanction: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="lookup", description="Recherche les sanctions d'un utilisateur Roblox")
    @app_commands.describe(
        roblox_id="L'ID Roblox de l'utilisateur",
        show_inactive="Afficher aussi les sanctions inactives"
    )
    async def lookup(self, interaction: discord.Interaction, roblox_id: int,
                    show_inactive: bool = False):
        """Commande pour rechercher les sanctions d'un utilisateur"""
        try:
            sanctions = await self.db.get_user_sanctions(roblox_id, active_only=not show_inactive)
            
            if not sanctions:
                embed = self.embeds.create_success_embed(
                    "Aucune sanction",
                    f"Aucune sanction {'active' if not show_inactive else ''} trouvée pour l'ID `{roblox_id}`"
                )
                await interaction.response.send_message(embed=embed)
                return
            
            # Créer un embed avec les sanctions
            embed = discord.Embed(
                title=f"Sanctions - ID: {roblox_id}",
                description=f"**Total:** {len(sanctions)} sanction(s)",
                color=discord.Color.orange()
            )
            
            for i, sanction in enumerate(sanctions[:10], 1):  # Limiter à 10 sanctions
                action_type = sanction.get('action_type', 'unknown').upper()
                reason = sanction.get('reason', 'N/A')[:100]
                created_at = datetime.fromisoformat(
                    sanction.get('created_at', datetime.now().isoformat()).replace('Z', '+00:00')
                )
                
                status = " Actif" if sanction.get('is_active', True) else "❌ Inactif"
                
                embed.add_field(
                    name=f"{i}. {action_type} - {status}",
                    value=f"**Raison:** {reason}\n**Date:** <t:{int(created_at.timestamp())}:R>",
                    inline=False
                )
            
            if len(sanctions) > 10:
                embed.set_footer(text=f"Affichage de 10 sur {len(sanctions)} sanctions")
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur lors de la recherche: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="remove-sanction", description="Retire une sanction (la désactive)")
    @app_commands.describe(sanction_id="L'ID de la sanction à retirer")
    async def remove_sanction(self, interaction: discord.Interaction, sanction_id: str):
        """Commande pour retirer une sanction"""
        if not await self.interaction_check(interaction):
            return
        
        try:
            success = await self.db.remove_sanction(sanction_id, str(interaction.user.id))
            
            if success:
                embed = self.embeds.create_success_embed(
                    "Sanction retirée",
                    f"La sanction `{sanction_id[:8]}` a été désactivée avec succès."
                )
            else:
                embed = self.embeds.create_error_embed(
                    "Erreur",
                    "Impossible de trouver ou de retirer cette sanction."
                )
            
            await interaction.response.send_message(embed=embed)
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur: {str(e)}",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Moderation(bot))

