# Discord Contests Commands
# Commandes slash pour la gestion des concours dans Discord

import asyncio
from datetime import datetime, timezone
from typing import Optional, List
import discord
from discord import app_commands
from discord.ext import commands
import sys
import os

# Ajouter le dossier parent au path pour importer les modules locaux
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from discord_contests import integration
from discord_contests.database import (
    get_guild_contest_config,
    get_active_contests,
    get_contest_candidates_count,
    get_contest_questions_count
)
from discord_contests.utils import (
    format_contest_embed,
    format_questions_embed,
    format_participants_embed,
    is_contest_active,
    should_create_thread
)


# ============================================================
# COMMANDES SLASH
# ============================================================

@app_commands.command(
    name="create_forum_contests",
    description="Crée un salon forum pour les concours (Admin uniquement)"
)
@app_commands.default_permissions(administrator=True)
async def create_forum_contests(interaction: discord.Interaction):
    """
    Crée un salon de type Forum pour les concours sur le serveur.
    Nécessite les permissions d'administrateur.
    """
    await interaction.response.defer(ephemeral=True)
    
    guild = interaction.guild
    guild_id = str(guild.id)
    
    # Vérifier que le serveur est enregistré
    server_config = get_guild_contest_config(guild_id)
    if not server_config:
        embed = discord.Embed(
            title="Serveur non configuré",
            description="Ce serveur n'est pas enregistré dans le système Secure Concours.\nUtilisez d'abord `/register_server` dans le bot principal.",
            color=0xFF0000
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return
    
    # Vérifier si un forum existe déjà
    forum_channel = None
    if server_config.get('contest_forum_channel_id'):
        forum_channel = guild.get_channel(int(server_config['contest_forum_channel_id']))
        if forum_channel and isinstance(forum_channel, discord.ForumChannel):
            embed = discord.Embed(
                title="Forum existant",
                description=f"Un forum de concours existe déjà : {forum_channel.mention}",
                color=0xFFFF00
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
    
    try:
        # Créer le salon Forum
        forum_overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                send_messages=True,
                read_messages=True,
                create_public_threads=True,
                create_private_threads=False,
                embed_links=True,
                attach_files=False
            ),
            guild.me: discord.PermissionOverwrite(
                send_messages=True,
                manage_messages=True,
                manage_threads=True,
                embed_links=True
            )
        }
        
        forum_channel = await guild.create_forum(
            name="concours-secures",
            topic="Forum dédié aux concours sécurisés du DoD. Utilisez /update_contests pour rafraîchir.",
            overwrites=forum_overwrites,
            reason="Secure Concours Integration"
        )
        
        # Mettre à jour la configuration du serveur
        integration.supabase.table('discord_servers')\
            .update({
                'contest_forum_channel_id': str(forum_channel.id),
                'contest_forum_enabled': True,
                'updated_at': datetime.now(timezone.utc).isoformat()
            })\
            .eq('server_id', guild_id)\
            .execute()
        
        # Créer un thread de bienvenue dans le forum
        welcome_thread = await forum_channel.create_thread(
            name="Bienvenue et informations",
            content="Bienvenue sur le forum des concours sécurisés.",
            embed=welcome_embed,
            auto_archive_duration=10080  # 7 jours
        )
        
        # Le thread est créé, on peut le laisser ouvert
        # (Pas besoin de le gérer dans la sync, il restera toujours)
        
        # Confirmation à l'administrateur
        success_embed = discord.Embed(
            title="Forum créé avec succès",
            description=(
                f"Le forum {forum_channel.mention} a été créé.\n\n"
                f"Les threads des concours actifs seront générés automatiquement "
                f"dans les prochaines minutes, ou vous pouvez lancer une mise à jour manuelle "
                f"avec `/update_contests`."
            ),
            color=0x00FF00
        )
        await interaction.followup.send(embed=success_embed, ephemeral=True)
        
    except discord.Forbidden:
        error_embed = discord.Embed(
            title="Permission manquante",
            description=(
                "Je n'ai pas les permissions nécessaires pour créer un salon forum.\n"
                "Vérifiez que le bot a la permission **Gérer les salons** et "
                "**Créer des salons** sur ce serveur."
            ),
            color=0xFF0000
        )
        await interaction.followup.send(embed=error_embed, ephemeral=True)
    except Exception as e:
        error_embed = discord.Embed(
            title="Erreur lors de la création",
            description=f"Une erreur est survenue : `{str(e)}`",
            color=0xFF0000
        )
        await interaction.followup.send(embed=error_embed, ephemeral=True)


@app_commands.command(
    name="update_contests",
    description="Met à jour les threads des concours dans le forum (Admin)"
)
@app_commands.default_permissions(administrator=True)
async def update_contests(interaction: discord.Interaction):
    """
    Force la mise à jour des threads de concours dans le forum.
    Crée les threads manquants pour les concours actifs.
    """
    await interaction.response.defer(ephemeral=True)
    
    guild = interaction.guild
    guild_id = str(guild.id)
    
    # Récupérer la configuration
    server_config = get_guild_contest_config(guild_id)
    if not server_config or not server_config.get('contest_forum_channel_id'):
        embed = discord.Embed(
            title="Forum non configuré",
            description="Aucun forum de concours n'est configuré pour ce serveur.\nUtilisez d'abord `/create_forum_contests`.",
            color=0xFF0000
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return
    
    forum_channel = guild.get_channel(int(server_config['contest_forum_channel_id']))
    if not forum_channel or not isinstance(forum_channel, discord.ForumChannel):
        embed = discord.Embed(
            title="Canal introuvable",
            description="Le canal forum configuré n'existe plus ou n'est pas un forum.\nVeuillez reconfigurer avec `/create_forum_contests`.",
            color=0xFF0000
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return
    
    # Récupérer les concours actifs
    active_contests = get_active_contests()
    
    if not active_contests:
        embed = discord.Embed(
            title="Aucun concours actif",
            description="Il n'y a pas de concours actifs dans la base de données.",
            color=0xFFFF00
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return
    
    # Récupérer les threads existants dans le forum
    existing_threads = {}
    async for thread in forum_channel.threads(archived=False, locked=False):
        if thread.name.startswith(''):
            # Extraire l'ID du concours depuis le nom du thread
            # Format: "Nom du Concours [ID: xxx]"
            thread_title = thread.name
            existing_threads[thread_title] = thread
    
    created_count = 0
    updated_count = 0
    
    # Traiter chaque concours
    for contest in active_contests:
        thread_title = f"{contest['name']} [ID: {contest['id'][:8]}]"
        should_update = should_create_thread(contest, None)  # On force la création
        
        if thread_title in existing_threads:
            # Mise à jour du thread existant
            thread = existing_threads[thread_title]
            try:
                await update_contest_thread(contest, thread)
                updated_count += 1
            except Exception as e:
                print(f"Erreur mise à jour thread {thread.id}: {e}")
        else:
            # Création d'un nouveau thread
            try:
                participants_count = get_contest_candidates_count(contest['id'])
                questions_count = get_contest_questions_count(contest)
                
                # Embed principal
                main_embed = format_contest_embed(
                    contest,
                    questions_count=questions_count,
                    participants_count=participants_count
                )
                
                # Créer le thread
                thread = await forum_channel.create_thread(
                    name=thread_title,
                    content="Thread automatiquement généré pour le concours. Utilisez `/update_contests` pour rafraîchir.",
                    embed=main_embed,
                    auto_archive_duration=10080  # 7 jours
                )
                
                # Ajouter l'embed des questions en message suivant
                questions_embed = format_questions_embed(
                    contest,
                    contest.get('modules', []),
                    []
                )
                await thread.send(embed=questions_embed)
                
                # Ajouter l'embed des participants
                candidates = contest.get('candidates', [])
                participants_embed = format_participants_embed(contest, candidates)
                await thread.send(embed=participants_embed)
                
                created_count += 1
                
            except Exception as e:
                print(f"Erreur création thread pour concours {contest['id']}: {e}")
    
    # Résumé
    summary_embed = discord.Embed(
        title="Mise à jour terminée",
        description=(
            f"**Concours traités :** {len(active_contests)}\n"
            f"**Threads créés :** {created_count}\n"
            f"**Threads mis à jour :** {updated_count}"
        ),
        color=0x00FF00,
        timestamp=datetime.now(timezone.utc)
    )
    
    await interaction.followup.send(embed=summary_embed, ephemeral=True)


@app_commands.command(
    name="list_contests",
    description="Liste tous les concours actifs (Admin)"
)
@app_commands.default_permissions(administrator=True)
async def list_contests(interaction: discord.Interaction):
    """
    Liste tous les concours actifs avec leurs informations.
    """
    await interaction.response.defer(ephemeral=True)
    
    active_contests = get_active_contests()
    
    if not active_contests:
        embed = discord.Embed(
            title="Aucun concours actif",
            description="Il n'y a pas de concours actifs dans la base de données.",
            color=0xFFFF00
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        return
    
    embed = discord.Embed(
        title="Concours Actifs",
        description=f"**{len(active_contests)}** concours actif(s) dans la base de données",
        color=0x0099FF,
        timestamp=datetime.now(timezone.utc)
    )
    
    for contest in active_contests[:10]:  # Limiter à 10 concours
        start_date = contest.get('start_date', 'Non définie')
        end_date = contest.get('end_date', 'Non définie')
        
        # Formatter les dates
        try:
            if start_date:
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                start_fmt = f"<t:{int(start_dt.timestamp())}:R>"
            else:
                start_fmt = "N/A"
        except:
            start_fmt = start_date or "N/A"
        
        participants_count = get_contest_candidates_count(contest['id'])
        questions_count = get_contest_questions_count(contest)
        
        embed.add_field(
            name=f"{contest['name']}",
            value=(
                f"**ID:** `{contest['id'][:8]}`\n"
                f"**Début:** {start_fmt}\n"
                f"**Fin:** {end_date or 'N/A'}\n"
                f"**Participants:** {participants_count}\n"
                f"**Questions:** {questions_count}\n"
                f"**Type:** {('Public' if contest['type'] == 'public' else 'Privé')}"
            ),
            inline=True
        )
    
    if len(active_contests) > 10:
        embed.add_field(
            name="Note",
            value=f"*Affichage des 10 premiers sur {len(active_contests)} concours*",
            inline=False
        )
    
    embed.set_footer(text="Secure Concours Integration")
    
    await interaction.followup.send(embed=embed, ephemeral=True)


@app_commands.command(
    name="contest_info",
    description="Affiche les détails d'un concours spécifique"
)
@app_commands.describe(
    contest_id="L'ID du concours (8 premiers caractères)"
)
async def contest_info(interaction: discord.Interaction, contest_id: str):
    """
    Affiche les informations détaillées d'un concours.
    """
    await interaction.response.defer(ephemeral=True)
    
    try:
        # Rechercher le concours par ID (partiel)
        response = integration.supabase.table('concour_contests')\
            .select('''
                *,
                agency:concour_agencies(*)
            ''')\
            .ilike('id', f'{contest_id}%')\
            .limit(1)\
            .execute()
        
        if not response.data:
            embed = discord.Embed(
                title="Concours introuvable",
                description=f"Aucun concours trouvé avec l'ID contenant '{contest_id}'",
                color=0xFF0000
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        contest = response.data[0]
        
        # Récupérer les modules et questions
        modules_response = integration.supabase.table('concour_modules')\
            .select('*, questions:concour_questions(*, qcm_options:concour_qcm_options(*))')\
            .eq('contest_id', contest['id'])\
            .order('order_position', {'ascending': True})\
            .execute()
        
        modules = modules_response.data or []
        
        participants_count = get_contest_candidates_count(contest['id'])
        questions_count = sum(len(m.get('questions', [])) for m in modules)
        
        # Créer l'embed
        embed = discord.Embed(
            title=f"{contest['name']}",
            description=contest.get('description', 'Aucune description')[:300],
            color=0x0099FF if contest['status'] == 'active' else 0xFF0000,
            timestamp=datetime.now(timezone.utc)
        )
        
        embed.add_field(name="ID", value=f"`{contest['id']}`", inline=True)
        embed.add_field(name="Statut", value=get_contest_status_text(contest), inline=True)
        embed.add_field(name="Type", value=('Public' if contest['type'] == 'public' else 'Privé'), inline=True)
        
        if contest.get('start_date'):
            embed.add_field(name="Début", value=contest['start_date'], inline=True)
        if contest.get('end_date'):
            embed.add_field(name="Fin", value=contest['end_date'], inline=True)
        
        embed.add_field(name="Participants", value=str(participants_count), inline=True)
        embed.add_field(name="Questions", value=str(questions_count), inline=True)
        
        if contest.get('agency'):
            embed.add_field(name="Agence", value=contest['agency']['name'], inline=True)
        
        # Liste des modules
        if modules:
            modules_text = []
            for m in modules:
                q_count = len(m.get('questions', []))
                pts = m.get('max_score', 0)
                modules_text.append(f"• **{m['title']}** - {q_count} questions, {pts} pts")
            embed.add_field(
                name="Modules",
                value="\n".join(modules_text[:5]) + ("\n..." if len(modules_text) > 5 else ""),
                inline=False
            )
        
        embed.set_footer(text="Secure Concours • DoD Bot")
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
    except Exception as e:
        error_embed = discord.Embed(
            title="Erreur",
            description=f"Une erreur est survenue : `{str(e)}`",
            color=0xFF0000
        )
        await interaction.followup.send(embed=error_embed, ephemeral=True)


# ============================================================
# COMMANDES DE CONTRÔLE
# ============================================================

@app_commands.command(
    name="contest_stats",
    description="Statistiques globales des concours (Admin)"
)
@app_commands.default_permissions(administrator=True)
async def contest_stats(interaction: discord.Interaction):
    """
    Affiche les statistiques globales des concours.
    """
    await interaction.response.defer(ephemeral=True)
    
    try:
        # Nombre total de concours
        total_contests = integration.supabase.table('concour_contests')\
            .select('id', count='exact')\
            .execute()
        
        # Concours actifs
        active_contests = integration.supabase.table('concour_contests')\
            .select('id', count='exact')\
            .eq('status', 'active')\
            .execute()
        
        # Total candidats
        total_candidates = integration.supabase.table('concour_candidates')\
            .select('id', count='exact')\
            .execute()
        
        # Candidats actifs (started ou completed)
        active_candidates = integration.supabase.table('concour_candidates')\
            .select('id', count='exact')\
            .in_('status', ['started', 'completed', 'evaluated'])\
            .execute()
        
        embed = discord.Embed(
            title="Statistiques Globales - Concours",
            color=0x0099FF,
            timestamp=datetime.now(timezone.utc)
        )
        
        embed.add_field(name="Concours totaux", value=str(total_contests.count or 0), inline=True)
        embed.add_field(name="Concours actifs", value=str(active_contests.count or 0), inline=True)
        embed.add_field(name="Candidats totaux", value=str(total_candidates.count or 0), inline=True)
        embed.add_field(name="Candidats actifs", value=str(active_candidates.count or 0), inline=True)
        embed.add_field(name="Taux d'activité", 
                       value=f"{(active_candidates.count / max(total_candidates.count, 1) * 100):.1f}%" if total_candidates.count else "N/A",
                       inline=True)
        
        embed.set_footer(text="Secure Concours • DoD Bot")
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
    except Exception as e:
        error_embed = discord.Embed(
            title="Erreur",
            description=f"Erreur lors de la récupération des stats: `{e}`",
            color=0xFF0000
        )
        await interaction.followup.send(embed=error_embed, ephemeral=True)


# Fonction utilitaire pour obtenir le statut formaté
def get_contest_status_text(contest: dict) -> str:
    """Retourne le texte formaté du statut."""
    status_map = {
        'draft': '**Brouillon**',
        'active': '**Actif**',
        'closed': '**Clôturé**',
        'archived': '**Archivé**'
    }
    return status_map.get(contest.get('status', ''), 'Inconnu')
