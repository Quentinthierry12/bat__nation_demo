"""
Cog pour les commandes d'initialisation et de configuration
"""
import discord
from discord import app_commands
from discord.ext import commands
import os
from utils.database import Database
from utils.embeds import EmbedBuilder
from utils.permissions import PermissionChecker
from cogs.tickets import AppealTicketView, ReportTicketView

class Setup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = Database()
        self.embeds = EmbedBuilder()
        self.permissions = PermissionChecker()
        self.enable_appeal_tickets = os.getenv('ENABLE_APPEAL_TICKETS', 'false').lower() == 'true'
        self.enable_report_tickets = os.getenv('ENABLE_REPORT_TICKETS', 'false').lower() == 'true'
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Vérifie les permissions administrateur"""
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                "Vous devez être administrateur pour utiliser cette commande.",
                ephemeral=True
            )
            return False
        return True
    
    @app_commands.command(name="setup-embeds", description="Initialise les embeds interactifs dans le canal actuel")
    @app_commands.describe(
        embed_type="Type d'embed à initialiser",
        channel="Canal où créer l'embed (optionnel, utilise le canal actuel si non spécifié)"
    )
    @app_commands.choices(embed_type=[
        app_commands.Choice(name="Tickets d'appels", value="appeal_tickets"),
        app_commands.Choice(name="Tickets de signalement", value="report_tickets"),
        app_commands.Choice(name="Système de tickets général", value="general_tickets")
    ])
    async def setup_embeds(self, interaction: discord.Interaction, 
                          embed_type: app_commands.Choice[str],
                          channel: discord.TextChannel = None):
        """Commande pour initialiser les embeds interactifs"""
        if not await self.interaction_check(interaction):
            return
        
        target_channel = channel or interaction.channel
        
        try:
            if embed_type.value == "appeal_tickets":
                if not self.enable_appeal_tickets:
                    await interaction.response.send_message(
                        "Les tickets d'appels sont désactivés dans les variables d'environnement.",
                        ephemeral=True
                    )
                    return
                
                view = AppealTicketView(self.db)
                embed = self.embeds.create_ticket_embed(
                    'appeal',
                    "🎫 Système d'appels",
                    "Utilisez le menu déroulant ci-dessous pour créer un appel de sanction.\n\n"
                    "**Comment ça marche:**\n"
                    "1. Sélectionnez le type de sanction (Warn, Kick, Ban, Mute)\n"
                    "2. Remplissez le formulaire avec votre ID Roblox et la raison de votre appel\n"
                    "3. Un modérateur examinera votre demande"
                )
                embed.set_footer(text="Les appels sont traités dans les plus brefs délais")
                
                await target_channel.send(embed=embed, view=view)
                await interaction.response.send_message(
                    f"Embed d'appels créé dans {target_channel.mention}",
                    ephemeral=True
                )
            
            elif embed_type.value == "report_tickets":
                if not self.enable_report_tickets:
                    await interaction.response.send_message(
                        "Les tickets de signalement sont désactivés dans les variables d'environnement.",
                        ephemeral=True
                    )
                    return
                
                view = ReportTicketView(self.db)
                embed = self.embeds.create_ticket_embed(
                    'report',
                    " Système de signalement",
                    "Cliquez sur le bouton ci-dessous pour créer un ticket de signalement.\n\n"
                    "**Comment signaler:**\n"
                    "1. Cliquez sur le bouton \"Créer un ticket de signalement\"\n"
                    "2. Entrez l'ID Roblox du joueur à signaler\n"
                    "3. Expliquez la raison du signalement\n"
                    "4. Un canal privé sera créé pour votre ticket\n"
                    "5. Un modérateur examinera votre signalement"
                )
                embed.set_footer(text="Les signalements sont traités dans les plus brefs délais")
                embed.color = discord.Color.red()
                
                await target_channel.send(embed=embed, view=view)
                await interaction.response.send_message(
                    f"Embed de signalement créé dans {target_channel.mention}",
                    ephemeral=True
                )
            
            elif embed_type.value == "general_tickets":
                embed = self.embeds.create_ticket_embed(
                    'general',
                    "Système de tickets",
                    "Bienvenue dans le système de tickets!\n\n"
                    "**Types de tickets disponibles:**\n"
                    f"{'✅' if self.enable_appeal_tickets else '❌'} Appels de sanctions\n"
                    f"{'✅' if self.enable_report_tickets else '❌'} Signalements de joueurs\n\n"
                    "Utilisez les commandes appropriées pour créer un ticket."
                )
                
                await target_channel.send(embed=embed)
                await interaction.response.send_message(
                    f"Embed général de tickets créé dans {target_channel.mention}",
                    ephemeral=True
                )
        
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur lors de la création de l'embed: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="setup-tickets", description="Configure le système de tickets dans les canaux spécifiés")
    async def setup_tickets(self, interaction: discord.Interaction):
        """Commande pour configurer automatiquement les tickets dans les canaux configurés"""
        if not await self.interaction_check(interaction):
            return
        
        appeal_channel_id = os.getenv('APPEAL_CHANNEL_ID')
        report_channel_id = os.getenv('REPORT_CHANNEL_ID')
        
        results = []
        
        # Configurer le canal d'appels
        if appeal_channel_id and self.enable_appeal_tickets:
            try:
                appeal_channel = self.bot.get_channel(int(appeal_channel_id))
                if appeal_channel:
                    view = AppealTicketView(self.db)
                    embed = self.embeds.create_ticket_embed(
                        'appeal',
                        "🎫 Système d'appels",
                        "Utilisez le menu déroulant ci-dessous pour créer un appel de sanction."
                    )
                    await appeal_channel.send(embed=embed, view=view)
                    results.append(f"Canal d'appels configuré: {appeal_channel.mention}")
                else:
                    results.append(f"Canal d'appels introuvable (ID: {appeal_channel_id})")
            except Exception as e:
                results.append(f"Erreur canal d'appels: {str(e)}")
        
        # Configurer le canal de signalements
        if report_channel_id and self.enable_report_tickets:
            try:
                report_channel = self.bot.get_channel(int(report_channel_id))
                if report_channel:
                    view = ReportTicketView(self.db)
                    embed = self.embeds.create_ticket_embed(
                        'report',
                        "Système de signalement",
                        "Cliquez sur le bouton ci-dessous pour créer un ticket de signalement."
                    )
                    embed.color = discord.Color.red()
                    await report_channel.send(embed=embed, view=view)
                    results.append(f"Canal de signalements configuré: {report_channel.mention}")
                else:
                    results.append(f"Canal de signalements introuvable (ID: {report_channel_id})")
            except Exception as e:
                results.append(f"Erreur canal de signalements: {str(e)}")
        
        if not results:
            await interaction.response.send_message(
                "Aucun canal configuré. Vérifiez vos variables d'environnement.",
                ephemeral=True
            )
        else:
            embed = discord.Embed(
                title="Configuration des tickets",
                description="\n".join(results),
                color=discord.Color.green()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Setup(bot))

