"""
Module de gestion des permissions Discord
"""
import discord
import os
from typing import List

class PermissionChecker:
    def __init__(self):
        self.moderator_role_id = os.getenv('MODERATOR_ROLE_ID')
    
    def has_moderator_role(self, member: discord.Member) -> bool:
        """Vérifie si un membre a le rôle modérateur"""
        if not self.moderator_role_id:
            # Si pas de rôle défini, vérifier les permissions administrateur
            return member.guild_permissions.administrator
        
        try:
            role_id = int(self.moderator_role_id)
            return any(role.id == role_id for role in member.roles)
        except (ValueError, AttributeError):
            return member.guild_permissions.administrator
    
    def can_moderate(self, member: discord.Member) -> bool:
        """Vérifie si un membre peut modérer"""
        return self.has_moderator_role(member) or member.guild_permissions.administrator
    
    def can_review_appeals(self, member: discord.Member) -> bool:
        """Vérifie si un membre peut examiner les appels"""
        return self.can_moderate(member)
    
    def can_manage_tickets(self, member: discord.Member) -> bool:
        """Vérifie si un membre peut gérer les tickets"""
        return self.can_moderate(member)

