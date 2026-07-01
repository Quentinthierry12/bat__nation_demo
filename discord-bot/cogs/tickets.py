"""
Cog pour le système de tickets (appeals et reports)
"""
import discord
from discord import app_commands
from discord.ext import commands
import os
from utils.database import Database
from utils.embeds import EmbedBuilder
from utils.permissions import PermissionChecker

class ReportTicketView(discord.ui.View):
    """Vue pour créer un ticket de report avec bouton"""
    def __init__(self, db: Database):
        super().__init__(timeout=None)
        self.db = db
    
    @discord.ui.button(label="Créer un ticket de signalement", style=discord.ButtonStyle.danger, emoji="🚨")
    async def create_report_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Bouton pour créer un ticket de report"""
        # Créer un modal pour les détails du report
        modal = ReportModal(self.db)
        await interaction.response.send_modal(modal)

class ReportModal(discord.ui.Modal, title="Signaler un joueur"):
    """Modal pour signaler un joueur"""
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
    
    reported_roblox_id = discord.ui.TextInput(
        label="ID Roblox du joueur signalé",
        placeholder="Entrez l'ID Roblox du joueur à signaler",
        required=True
    )
    
    reason = discord.ui.TextInput(
        label="Raison du signalement",
        placeholder="Expliquez pourquoi vous signalez ce joueur...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=1000
    )
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            reported_roblox_id = int(self.reported_roblox_id.value)
            
            # Créer un canal de ticket
            guild = interaction.guild
            category = discord.utils.get(guild.categories, name="Tickets")
            
            if not category:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(read_messages=False),
                    guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True),
                }
                category = await guild.create_category("Tickets", overwrites=overwrites)
            
            # Récupérer les rôles autorisés pour les tickets
            ticket_roles_env = os.getenv('TICKET_ROLES', '')
            ticket_role_ids = [r.strip() for r in ticket_roles_env.split(',') if r.strip()]
            
            # Créer les permissions pour le canal
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True),
                interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True)
            }
            
            # Ajouter les rôles autorisés
            for role_id_str in ticket_role_ids:
                try:
                    role_id = int(role_id_str)
                    role = guild.get_role(role_id)
                    if role:
                        overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
                except (ValueError, AttributeError):
                    pass
            
            # Créer le canal de ticket
            ticket_channel = await guild.create_text_channel(
                f"report-{interaction.user.name}",
                category=category,
                overwrites=overwrites
            )
            
            # Créer le ticket dans la base de données
            ticket = await self.db.create_ticket(
                ticket_type='report',
                discord_user_id=str(interaction.user.id),
                discord_username=str(interaction.user),
                reason=self.reason.value,
                reported_roblox_user_id=reported_roblox_id,
                discord_channel_id=str(ticket_channel.id)
            )
            
            # Récupérer le casier de la personne signalée
            stats = await self.db.get_user_stats(reported_roblox_id)
            sanctions = await self.db.get_user_sanctions(reported_roblox_id, active_only=True)
            
            # Créer l'embed avec le casier
            embed = EmbedBuilder().create_profile_embed(
                roblox_id=reported_roblox_id,
                roblox_username=stats.get('roblox_username', 'Unknown') if stats else 'Unknown',
                stats=stats,
                sanctions=sanctions,
                website_url=os.getenv('WEBSITE_URL', '')
            )
            embed.title = "Ticket de Signalement"
            embed.color = discord.Color.red()
            embed.add_field(
                name="Raison du signalement",
                value=self.reason.value,
                inline=False
            )
            embed.add_field(
                name="Signalé par",
                value=interaction.user.mention,
                inline=True
            )
            embed.set_footer(text=f"Ticket ID: {ticket.get('id', 'N/A')[:8]}")
            
            await ticket_channel.send(f"{interaction.user.mention}", embed=embed)
            
            await interaction.response.send_message(
                f"Votre ticket de signalement a été créé: {ticket_channel.mention}",
                ephemeral=True
            )
        except ValueError:
            await interaction.response.send_message(
                "L'ID Roblox doit être un nombre.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur: {str(e)}",
                ephemeral=True
            )

class AppealTicketView(discord.ui.View):
    """Vue pour les tickets d'appels avec sélection de sanction"""
    def __init__(self, db: Database):
        super().__init__(timeout=None)
        self.db = db
    
    @discord.ui.select(
        placeholder="Sélectionnez le type de sanction...",
        options=[
            discord.SelectOption(label="Avertissement (Warn)", value="warn", emoji="⚠️"),
            discord.SelectOption(label="Expulsion (Kick)", value="kick", emoji="👢"),
            discord.SelectOption(label="Ban", value="ban", emoji="🔨"),
            discord.SelectOption(label="Mute", value="mute", emoji="🔇"),
        ]
    )
    async def select_sanction(self, interaction: discord.Interaction, select: discord.ui.Select):
        """Sélection du type de sanction pour l'appel"""
        sanction_type = select.values[0]
        
        # Créer un modal pour les détails de l'appel
        modal = AppealModal(self.db, sanction_type)
        await interaction.response.send_modal(modal)

class AppealModal(discord.ui.Modal, title="Créer un appel"):
    """Modal pour créer un appel avec détails"""
    def __init__(self, db: Database, sanction_type: str):
        super().__init__()
        self.db = db
        self.sanction_type = sanction_type
    
    roblox_id = discord.ui.TextInput(
        label="ID Roblox",
        placeholder="Entrez votre ID Roblox",
        required=True
    )
    
    reason = discord.ui.TextInput(
        label="Raison de l'appel",
        placeholder="Expliquez pourquoi vous pensez que cette sanction est injuste...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=1000
    )
    
    async def on_submit(self, interaction: discord.Interaction):
        try:
            roblox_id = int(self.roblox_id.value)
            
            # Vérifier les sanctions actives
            sanctions = await self.db.get_user_sanctions(roblox_id, active_only=True)
            relevant_sanctions = [s for s in sanctions if s.get('action_type') == self.sanction_type]
            
            if not relevant_sanctions:
                await interaction.response.send_message(
                    f"Vous n'avez pas de sanction active de type `{self.sanction_type}`.",
                    ephemeral=True
                )
                return
            
            sanction_id = relevant_sanctions[0].get('id')
            roblox_username = relevant_sanctions[0].get('roblox_username', 'Unknown')
            
            # Créer un canal de ticket
            guild = interaction.guild
            category = discord.utils.get(guild.categories, name="Tickets")
            
            if not category:
                overwrites = {
                    guild.default_role: discord.PermissionOverwrite(read_messages=False),
                    guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True),
                }
                category = await guild.create_category("Tickets", overwrites=overwrites)
            
            # Récupérer les rôles autorisés pour les tickets
            ticket_roles_env = os.getenv('TICKET_ROLES', '')
            ticket_role_ids = [r.strip() for r in ticket_roles_env.split(',') if r.strip()]
            
            # Créer les permissions pour le canal
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(read_messages=False),
                guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True),
                interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True)
            }
            
            # Ajouter les rôles autorisés
            for role_id_str in ticket_role_ids:
                try:
                    role_id = int(role_id_str)
                    role = guild.get_role(role_id)
                    if role:
                        overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)
                except (ValueError, AttributeError):
                    pass
            
            # Créer le canal de ticket
            ticket_channel = await guild.create_text_channel(
                f"appeal-{interaction.user.name}",
                category=category,
                overwrites=overwrites
            )
            
            # Créer le ticket dans la base de données
            ticket = await self.db.create_ticket(
                ticket_type='appeal',
                discord_user_id=str(interaction.user.id),
                discord_username=str(interaction.user),
                reason=self.reason.value,
                roblox_user_id=roblox_id,
                sanction_type=self.sanction_type,
                discord_channel_id=str(ticket_channel.id)
            )
            
            # Récupérer le casier de la personne qui fait l'appel
            stats = await self.db.get_user_stats(roblox_id)
            sanctions = await self.db.get_user_sanctions(roblox_id, active_only=True)
            
            # Créer l'embed avec le casier
            embed = EmbedBuilder().create_profile_embed(
                roblox_id=roblox_id,
                roblox_username=roblox_username,
                stats=stats,
                sanctions=sanctions,
                website_url=os.getenv('WEBSITE_URL', '')
            )
            embed.title = "Ticket d'Appel"
            embed.color = discord.Color.orange()
            embed.add_field(
                name="Type de sanction",
                value=self.sanction_type.upper(),
                inline=True
            )
            embed.add_field(
                name="Raison de l'appel",
                value=self.reason.value,
                inline=False
            )
            embed.add_field(
                name="Créé par",
                value=interaction.user.mention,
                inline=True
            )
            embed.set_footer(text=f"Ticket ID: {ticket.get('id', 'N/A')[:8]}")
            
            await ticket_channel.send(f"{interaction.user.mention}", embed=embed)
            
            await interaction.response.send_message(
                f"Votre ticket d'appel a été créé: {ticket_channel.mention}",
                ephemeral=True
            )
        except ValueError:
            await interaction.response.send_message(
                "L'ID Roblox doit être un nombre.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"Erreur: {str(e)}",
                ephemeral=True
            )

class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = Database()
        self.embeds = EmbedBuilder()
        self.permissions = PermissionChecker()
        self.enable_appeal_tickets = os.getenv('ENABLE_APPEAL_TICKETS', 'false').lower() == 'true'
        self.enable_report_tickets = os.getenv('ENABLE_REPORT_TICKETS', 'false').lower() == 'true'
        self.appeal_channel_id = os.getenv('APPEAL_CHANNEL_ID')
        self.report_channel_id = os.getenv('REPORT_CHANNEL_ID')
    
    @app_commands.command(name="create-appeal-ticket", description="Crée un ticket d'appel (interactif)")
    async def create_appeal_ticket(self, interaction: discord.Interaction):
        """Commande pour créer un ticket d'appel interactif"""
        if not self.enable_appeal_tickets:
            await interaction.response.send_message(
                "Les tickets d'appels sont désactivés.",
                ephemeral=True
            )
            return
        
        view = AppealTicketView(self.db)
        embed = self.embeds.create_ticket_embed(
            'appeal',
            "Créer un appel",
            "Sélectionnez le type de sanction pour laquelle vous souhaitez faire un appel."
        )
        
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
    
    @app_commands.command(name="create-report-ticket", description="Crée un ticket de signalement (interactif)")
    async def create_report_ticket(self, interaction: discord.Interaction):
        """Commande pour créer un ticket de signalement interactif"""
        if not self.enable_report_tickets:
            await interaction.response.send_message(
                "Les tickets de signalement sont désactivés.",
                ephemeral=True
            )
            return
        
        modal = ReportModal(self.db)
        await interaction.response.send_modal(modal)

async def setup(bot):
    await bot.add_cog(Tickets(bot))
