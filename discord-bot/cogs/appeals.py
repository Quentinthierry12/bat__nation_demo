"""
Cog pour la gestion des appels de ban
"""
import os
import discord
from discord import app_commands
from discord.ext import commands, tasks
from utils.database import Database
from utils.permissions import PermissionChecker
from utils.embeds import EmbedBuilder

APPEAL_CHANNEL_ID = int(os.getenv("APPEAL_CHANNEL_ID", 0))

class Appeals(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = Database()
        self.permissions = PermissionChecker()
        self.embeds = EmbedBuilder()
        self.supabase_listener_appeals.start()

    def cog_unload(self):
        self.supabase_listener_appeals.cancel()

    @tasks.loop(seconds=5)
    async def supabase_listener_appeals(self):
        """Écoute les nouveaux appels sur Supabase et envoie une notification"""
        try:
            # Cette approche simule un listener. Pour une vraie prod, utilisez les webhooks Supabase.
            # On récupère les appels "pending" qui n'ont pas encore été notifiés.
            appeals = await self.db.get_unnotified_appeals() # Nouvelle fonction à créer dans database.py
            if appeals:
                channel = self.bot.get_channel(APPEAL_CHANNEL_ID)
                if channel:
                    for appeal in appeals:
                        embed = self.embeds.create_appeal_embed(appeal)
                        await channel.send("📢 Nouvel appel reçu !", embed=embed)
                        await self.db.mark_appeal_as_notified(appeal['id']) # Nouvelle fonction
        except Exception as e:
            print(f"Erreur dans le listener d'appels Supabase: {e}")

    @supabase_listener_appeals.before_loop
    async def before_supabase_listener(self):
        await self.bot.wait_until_ready()
    
    @app_commands.command(name="appeal", description="Créer un appel de ban")
    @app_commands.describe(
        roblox_id="Votre ID Roblox",
        reason="Pourquoi pensez-vous que le ban est injustifié?"
    )
    async def appeal(self, interaction: discord.Interaction, roblox_id: int, reason: str):
        """Commande pour créer un appel de ban"""
        try:
            # Récupérer les sanctions actives de l'utilisateur
            sanctions = await self.db.get_user_sanctions(roblox_id, active_only=True)
            ban_sanctions = [s for s in sanctions if s.get('action_type') == 'ban']
            
            if not ban_sanctions:
                embed = self.embeds.create_error_embed(
                    "Aucun ban actif",
                    "Vous n'avez pas de ban actif. Vous ne pouvez pas faire d'appel."
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Utiliser la première sanction de ban
            sanction_id = ban_sanctions[0].get('id')
            roblox_username = ban_sanctions[0].get('roblox_username', 'Unknown')
            
            # Créer l'appel
            appeal = await self.db.create_appeal(
                roblox_user_id=roblox_id,
                roblox_username=roblox_username,
                discord_user_id=str(interaction.user.id),
                discord_username=str(interaction.user),
                sanction_id=sanction_id,
                reason=reason
            )
            
            embed = self.embeds.create_appeal_embed(appeal)
            embed.set_author(name=f"Appel créé par {interaction.user.display_name}",
                           icon_url=interaction.user.display_avatar.url)
            
            await interaction.response.send_message(
                "✅ Votre appel a été créé avec succès. Un modérateur va examiner votre demande.",
                embed=embed,
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors de la création de l'appel: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="appeal-review", description="Examiner un appel de ban (modérateurs)")
    @app_commands.describe(
        appeal_id="L'ID de l'appel à examiner",
        status="Le statut (approved ou denied)",
        review_notes="Notes sur la décision (optionnel)"
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="Approuvé", value="approved"),
        app_commands.Choice(name="Refusé", value="denied")
    ])
    async def appeal_review(self, interaction: discord.Interaction, appeal_id: str,
                           status: app_commands.Choice[str], review_notes: str = None):
        """Commande pour examiner un appel de ban"""
        if not self.permissions.can_review_appeals(interaction.user):
            await interaction.response.send_message(
                "❌ Vous n'avez pas les permissions nécessaires.",
                ephemeral=True
            )
            return
        
        try:
            success = await self.db.review_appeal(
                appeal_id=appeal_id,
                reviewer_id=str(interaction.user.id),
                status=status.value,
                review_notes=review_notes
            )
            
            if success:
                # Récupérer l'appel mis à jour
                appeals = await self.db.get_appeals()
                appeal = next((a for a in appeals if a.get('id') == appeal_id), None)
                
                if appeal:
                    embed = self.embeds.create_appeal_embed(appeal)
                    embed.set_author(name=f"Examiné par {interaction.user.display_name}",
                                   icon_url=interaction.user.display_avatar.url)
                    
                    await interaction.response.send_message(
                        f"✅ L'appel a été {status.value} avec succès.",
                        embed=embed
                    )
                else:
                    await interaction.response.send_message(
                        f"✅ L'appel a été {status.value} avec succès.",
                        ephemeral=True
                    )
            else:
                embed = self.embeds.create_error_embed(
                    "Erreur",
                    "Impossible de trouver ou de mettre à jour cet appel."
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur: {str(e)}",
                ephemeral=True
            )
    
    @app_commands.command(name="appeal-list", description="Liste les appels de ban (modérateurs)")
    @app_commands.describe(status="Filtrer par statut (optionnel)")
    @app_commands.choices(status=[
        app_commands.Choice(name="En attente", value="pending"),
        app_commands.Choice(name="Approuvé", value="approved"),
        app_commands.Choice(name="Refusé", value="denied")
    ])
    async def appeal_list(self, interaction: discord.Interaction, status: app_commands.Choice[str] = None):
        """Commande pour lister les appels de ban"""
        if not self.permissions.can_review_appeals(interaction.user):
            await interaction.response.send_message(
                "❌ Vous n'avez pas les permissions nécessaires.",
                ephemeral=True
            )
            return
        
        try:
            appeals = await self.db.get_appeals(status=status.value if status else None)
            
            if not appeals:
                embed = self.embeds.create_success_embed(
                    "Aucun appel",
                    f"Aucun appel {'en attente' if not status else status.name.lower()} trouvé."
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            embed = discord.Embed(
                title=f"📋 Liste des appels ({len(appeals)})",
                description=f"Statut: {status.name if status else 'Tous'}",
                color=discord.Color.blue()
            )
            
            for i, appeal in enumerate(appeals[:10], 1):
                appeal_id_short = appeal.get('id', 'N/A')[:8]
                embed.add_field(
                    name=f"{i}. {appeal.get('roblox_username', 'Unknown')} - {appeal.get('status', 'pending').upper()}",
                    value=f"**ID:** `{appeal_id_short}`\n**Raison:** {appeal.get('reason', 'N/A')[:50]}...",
                    inline=False
                )
            
            if len(appeals) > 10:
                embed.set_footer(text=f"Affichage de 10 sur {len(appeals)} appels")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur: {str(e)}",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(Appeals(bot))
