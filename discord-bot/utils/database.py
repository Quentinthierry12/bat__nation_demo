"""
Module de gestion de la base de données Supabase
"""
from supabase import create_client, Client
import os
from typing import Optional, List, Dict
from datetime import datetime

class Database:
    def __init__(self):
        url = os.getenv('SUPABASE_URL')
        key = os.getenv('SUPABASE_KEY')
        if not url or not key:
            raise ValueError("SUPABASE_URL et SUPABASE_KEY doivent être définis dans les variables d'environnement")
        self.supabase: Client = create_client(url, key)
    
    async def get_user_sanctions(self, roblox_user_id: int, active_only: bool = True) -> List[Dict]:
        """Récupère toutes les sanctions d'un utilisateur Roblox"""
        query = self.supabase.table('moderation_roblox_tablename')\
            .select('*')\
            .eq('roblox_user_id', roblox_user_id)
        
        if active_only:
            query = query.eq('is_active', True)
        
        response = query.order('created_at', desc=True).execute()
        return response.data if response.data else []
    
    async def add_sanction(self, roblox_user_id: int, roblox_username: str, 
                          moderator_id: str, moderator_username: str, 
                          action_type: str, reason: str, end_date: Optional[datetime] = None,
                          team_restrictions: Optional[Dict] = None) -> Dict:
        """Ajoute une sanction à la base de données"""
        data = {
            'roblox_user_id': roblox_user_id,
            'roblox_username': roblox_username,
            'moderator_id': moderator_id,
            'moderator_username': moderator_username,
            'action_type': action_type,
            'reason': reason,
            'is_active': True
        }
        
        if end_date:
            data['end_date'] = end_date.isoformat()

        if team_restrictions:
            data['team_restrictions'] = team_restrictions
        
        response = self.supabase.table('moderation_roblox_tablename')\
            .insert(data)\
            .execute()
        return response.data[0] if response.data else {}
    
    async def remove_sanction(self, sanction_id: str, moderator_id: str) -> bool:
        """Désactive une sanction (la retire)"""
        try:
            response = self.supabase.table('moderation_roblox_tablename')\
                .update({'is_active': False})\
                .eq('id', sanction_id)\
                .execute()
            return len(response.data) > 0
        except Exception:
            return False
    
    async def get_user_stats(self, roblox_user_id: int) -> Optional[Dict]:
        """Récupère les statistiques d'un utilisateur (casier)"""
        response = self.supabase.table('user_stats')\
            .select('*')\
            .eq('roblox_user_id', roblox_user_id)\
            .execute()
        return response.data[0] if response.data else None
    
    async def update_user_stats(self, roblox_user_id: int, roblox_username: str, 
                               playtime_minutes: Optional[int] = None, 
                               last_join: Optional[datetime] = None) -> Dict:
        """Met à jour les statistiques d'un utilisateur"""
        data = {
            'roblox_user_id': roblox_user_id,
            'roblox_username': roblox_username
        }
        
        if playtime_minutes is not None:
            data['total_playtime_minutes'] = playtime_minutes
        
        if last_join:
            data['last_join'] = last_join.isoformat()
        
        # Essayer de mettre à jour, sinon créer
        response = self.supabase.table('user_stats')\
            .upsert(data, on_conflict='roblox_user_id')\
            .execute()
        return response.data[0] if response.data else {}
    
    async def create_appeal(self, roblox_user_id: int, roblox_username: str,
                           discord_user_id: str, discord_username: str,
                           sanction_id: Optional[str], reason: str) -> Dict:
        """Crée un appel de ban"""
        data = {
            'roblox_user_id': roblox_user_id,
            'roblox_username': roblox_username,
            'discord_user_id': discord_user_id,
            'discord_username': discord_username,
            'sanction_id': sanction_id,
            'reason': reason,
            'status': 'pending'
        }
        response = self.supabase.table('ban_appeals')\
            .insert(data)\
            .execute()
        return response.data[0] if response.data else {}
    
    async def get_appeals(self, status: Optional[str] = None) -> List[Dict]:
        """Récupère les appels de ban"""
        query = self.supabase.table('ban_appeals').select('*')
        if status:
            query = query.eq('status', status)
        response = query.order('created_at', desc=True).execute()
        return response.data if response.data else []
    
    async def get_unnotified_appeals(self) -> List[Dict]:
        """Récupère les appels en attente qui n'ont pas été notifiés."""
        response = self.supabase.table('ban_appeals')\
            .select('*')\
            .eq('status', 'pending')\
            .is_('notified_at', 'null')\
            .execute()
        return response.data if response.data else []

    async def mark_appeal_as_notified(self, appeal_id: str) -> bool:
        """Marque un appel comme ayant été notifié."""
        try:
            response = self.supabase.table('ban_appeals')\
                .update({'notified_at': datetime.now().isoformat()})\
                .eq('id', appeal_id)\
                .execute()
            return len(response.data) > 0
        except Exception:
            return False

    async def review_appeal(self, appeal_id: str, reviewer_id: str, 
                           status: str, review_notes: Optional[str] = None) -> bool:
        """Examine un appel de ban"""
        try:
            data = {
                'status': status,
                'reviewed_by': reviewer_id,
                'reviewed_at': datetime.now().isoformat()
            }
            if review_notes:
                data['review_notes'] = review_notes
            
            response = self.supabase.table('ban_appeals')\
                .update(data)\
                .eq('id', appeal_id)\
                .execute()
            return len(response.data) > 0
        except Exception:
            return False
    
    async def create_ticket(self, ticket_type: str, discord_user_id: str, 
                           discord_username: str, reason: str,
                           roblox_user_id: Optional[int] = None,
                           reported_roblox_user_id: Optional[int] = None,
                           sanction_type: Optional[str] = None,
                           discord_channel_id: Optional[str] = None) -> Dict:
        """Crée un ticket (appeal ou report)"""
        data = {
            'ticket_type': ticket_type,
            'discord_user_id': discord_user_id,
            'discord_username': discord_username,
            'reason': reason,
            'status': 'open'
        }
        
        if roblox_user_id:
            data['roblox_user_id'] = roblox_user_id
        if reported_roblox_user_id:
            data['reported_roblox_user_id'] = reported_roblox_user_id
        if sanction_type:
            data['sanction_type'] = sanction_type
        if discord_channel_id:
            data['discord_channel_id'] = discord_channel_id
        
        response = self.supabase.table('tickets')\
            .insert(data)\
            .execute()
        return response.data[0] if response.data else {}
    
    async def update_ticket(self, ticket_id: str, **kwargs) -> bool:
        """Met à jour un ticket"""
        try:
            response = self.supabase.table('tickets')\
                .update(kwargs)\
                .eq('id', ticket_id)\
                .execute()
            return len(response.data) > 0
        except Exception:
            return False
    
    async def get_tickets(self, ticket_type: Optional[str] = None, status: Optional[str] = None) -> List[Dict]:
        """Récupère les tickets"""
        query = self.supabase.table('tickets').select('*')
        if ticket_type:
            query = query.eq('ticket_type', ticket_type)
        if status:
            query = query.eq('status', status)
        response = query.order('created_at', desc=True).execute()
        return response.data if response.data else []
    
    async def get_user_by_discord_id(self, discord_user_id: str) -> Optional[Dict]:
        """Récupère l'utilisateur Discord et son lien Roblox"""
        response = self.supabase.table('discord_users')\
            .select('*')\
            .eq('discord_user_id', discord_user_id)\
            .execute()
        return response.data[0] if response.data else None
    
    async def link_discord_roblox(self, discord_user_id: str, discord_username: str,
                                 roblox_user_id: int, roblox_username: str) -> Dict:
        """Lie un utilisateur Discord à un utilisateur Roblox"""
        data = {
            'discord_user_id': discord_user_id,
            'discord_username': discord_username,
            'roblox_user_id': roblox_user_id,
            'roblox_username': roblox_username,
            'verified': True,
            'verified_at': datetime.now().isoformat()
        }
        response = self.supabase.table('discord_users')\
            .upsert(data, on_conflict='discord_user_id')\
            .execute()
        return response.data[0] if response.data else {}
