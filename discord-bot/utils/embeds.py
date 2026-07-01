"""
Module pour créer des embeds Discord professionnels et interactifs
"""
import discord
from typing import Optional, List, Dict
from datetime import datetime

class EmbedBuilder:
    @staticmethod
    def get_color_for_action(action_type: str) -> discord.Color:
        """Retourne la couleur appropriée selon le type d'action"""
        colors = {
            'ban': discord.Color.red(),
            'warn': discord.Color.orange(),
            'kick': discord.Color.yellow(),
            'mute': discord.Color.blue(),
            'unban': discord.Color.green(),
            'info': discord.Color.blue(),
            'success': discord.Color.green(),
            'error': discord.Color.red()
        }
        return colors.get(action_type.lower(), discord.Color.blue())
    
    @staticmethod
    def create_sanction_embed(sanction: Dict, moderator: Optional[discord.Member] = None) -> discord.Embed:
        """Crée un embed pour une sanction"""
        action_type = sanction.get('action_type', 'unknown').upper()
        color = EmbedBuilder.get_color_for_action(sanction.get('action_type', 'info'))
        
        embed = discord.Embed(
            title=f"{action_type} - {sanction.get('roblox_username', 'Unknown')}",
            description=f"**ID Roblox:** `{sanction.get('roblox_user_id', 'N/A')}`",
            color=color,
            timestamp=datetime.fromisoformat(sanction.get('created_at', datetime.now().isoformat()).replace('Z', '+00:00'))
        )
        
        embed.add_field(name="Raison", value=sanction.get('reason', 'Aucune raison spécifiée'), inline=False)
        
        if sanction.get('moderator_username'):
            embed.add_field(name="Modérateur", value=sanction.get('moderator_username'), inline=True)
        
        
        if sanction.get('team_restrictions'):
            restrictions_text = ", ".join([f"{team}: {reason}" for team, reason in sanction['team_restrictions'].items()])
            embed.add_field(name="Restrictions d'équipe", value=restrictions_text, inline=False)
            
        if sanction.get('end_date'):
            end_date = datetime.fromisoformat(sanction.get('end_date').replace('Z', '+00:00'))
            embed.add_field(name="Expire le", value=f"<t:{int(end_date.timestamp())}:F>", inline=True)
        else:
            embed.add_field(name="Type", value="Permanent" if action_type == 'BAN' else "Temporaire", inline=True)
        
        embed.set_footer(text=f"Sanction ID: {sanction.get('id', 'N/A')[:8]}")
        return embed
    
    @staticmethod
    def create_profile_embed(roblox_id: int, roblox_username: str, 
                            stats: Optional[Dict] = None, 
                            sanctions: Optional[List[Dict]] = None,
                            website_url: str = "") -> discord.Embed:
        """Crée un embed pour le profil d'un utilisateur"""
        embed = discord.Embed(
            title=f"Profil Roblox - {roblox_username}",
            description=f"**ID Roblox:** `{roblox_id}`",
            color=discord.Color.blue()
        )
        
        if stats:
            playtime_hours = stats.get('total_playtime_minutes', 0) // 60
            embed.add_field(
                name="Temps de jeu",
                value=f"{playtime_hours}h {stats.get('total_playtime_minutes', 0) % 60}min",
                inline=True
            )
            
            if stats.get('last_join'):
                last_join = datetime.fromisoformat(stats.get('last_join').replace('Z', '+00:00'))
                embed.add_field(
                    name="Dernière connexion",
                    value=f"<t:{int(last_join.timestamp())}:R>",
                    inline=True
                )
            
            embed.add_field(
                name="Statistiques",
                value=f"Sanctions: {stats.get('total_sanctions', 0)}\n"
                      f"Bans: {stats.get('total_bans', 0)}\n"
                      f"Warns: {stats.get('total_warns', 0)}\n"
                      f"Kicks: {stats.get('total_kicks', 0)}",
                inline=False
            )
        
        if sanctions:
            active_sanctions = [s for s in sanctions if s.get('is_active', True)]
            if active_sanctions:
                sanctions_text = "\n".join([
                    f"• {s.get('action_type', 'unknown').upper()}: {s.get('reason', 'N/A')[:50]}"
                    for s in active_sanctions[:5]
                ])
                embed.add_field(
                    name=f"Sanctions actives ({len(active_sanctions)})",
                    value=sanctions_text if len(sanctions_text) < 1024 else sanctions_text[:1020] + "...",
                    inline=False
                )
        
        if website_url:
            profile_url = f"{website_url}/roblox/{roblox_id}"
            embed.add_field(
                name="Lien du profil",
                value=f"[Voir le casier complet]({profile_url})",
                inline=False
            )
        
        return embed
    
    @staticmethod
    def create_appeal_embed(appeal: Dict) -> discord.Embed:
        """Crée un embed pour un appel de ban"""
        status_colors = {
            'pending': discord.Color.orange(),
            'approved': discord.Color.green(),
            'denied': discord.Color.red()
        }
        
        status_emojis = {
            'pending': '⏳',
            'approved': '✅',
            'denied': '❌'
        }
        
        status = appeal.get('status', 'pending')
        color = status_colors.get(status, discord.Color.blue())
        emoji = status_emojis.get(status, '📋')
        
        embed = discord.Embed(
            title=f"{emoji} Appel de ban - {appeal.get('roblox_username', 'Unknown')}",
            description=f"**ID Roblox:** `{appeal.get('roblox_user_id', 'N/A')}`",
            color=color
        )
        
        embed.add_field(name="Raison de l'appel", value=appeal.get('reason', 'N/A'), inline=False)
        
        if appeal.get('discord_username'):
            embed.add_field(name="Demandeur", value=appeal.get('discord_username'), inline=True)
        
        embed.add_field(name="Statut", value=status.upper(), inline=True)
        
        if appeal.get('reviewed_by'):
            embed.add_field(name="Examiné par", value=f"<@{appeal.get('reviewed_by')}>", inline=True)
        
        if appeal.get('review_notes'):
            embed.add_field(name="Notes", value=appeal.get('review_notes'), inline=False)
        
        created_at = datetime.fromisoformat(appeal.get('created_at', datetime.now().isoformat()).replace('Z', '+00:00'))
        embed.timestamp = created_at
        embed.set_footer(text=f"Appel ID: {appeal.get('id', 'N/A')[:8]}")
        
        return embed
    
    @staticmethod
    def create_ticket_embed(ticket_type: str, title: str, description: str, 
                           color: discord.Color = discord.Color.blue()) -> discord.Embed:
        """Crée un embed générique pour les tickets"""
        embed = discord.Embed(
            title=title,
            description=description,
            color=color
        )
        return embed
    
    @staticmethod
    def create_success_embed(title: str, description: str) -> discord.Embed:
        """Crée un embed de succès"""
        return discord.Embed(
            title=f"{title}",
            description=description,
            color=discord.Color.green()
        )
    
    @staticmethod
    def create_error_embed(title: str, description: str) -> discord.Embed:
        """Crée un embed d'erreur"""
        return discord.Embed(
            title=f"{title}",
            description=description,
            color=discord.Color.red()
        )

