# Discord Contests Database Queries
# Fonctions d'accès à la base de données pour les concours
# Ce module évite les dépendances circulaires entre commands.py et tasks.py

from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from discord_contests import integration


def get_guild_contest_config(guild_id: str) -> Optional[dict]:
    """
    Récupère la configuration du forum concours pour un serveur Discord.
    
    Args:
        guild_id: ID du serveur Discord
    
    Returns:
        Dictionnaire de configuration ou None
    """
    try:
        response = integration.supabase.table('discord_servers')\
            .select('*')\
            .eq('server_id', guild_id)\
            .single()\
            .execute()
        return response.data if response.data else None
    except Exception as e:
        print(f"Erreur config serveur {guild_id}: {e}")
        return None


def get_active_contests() -> List[dict]:
    """
    Récupère tous les concours actifs avec leurs modules, questions et candidats.
    
    Returns:
        Liste des concours actifs
    """
    try:
        response = integration.supabase.table('concour_contests')\
            .select('''
                *,
                agency:concour_agencies(*),
                modules:concour_modules(
                    *,
                    questions:concour_questions(
                        *,
                        qcm_options:concour_qcm_options(*)
                    )
                ),
                candidates:concour_candidates(*)
            ''')\
            .eq('status', 'active')\
            .order('start_date', {'ascending': True})\
            .execute()
        return response.data or []
    except Exception as e:
        print(f"Erreur récupération concours actifs: {e}")
        return []


def get_contest_candidates_count(contest_id: str) -> int:
    """Compte le nombre de candidats inscrits à un concours."""
    try:
        response = integration.supabase.table('concour_candidates')\
            .select('id', count='exact')\
            .eq('contest_id', contest_id)\
            .execute()
        return response.count or 0
    except Exception as e:
        print(f"Erreur comptage candidats: {e}")
        return 0


def get_contest_questions_count(contest: dict) -> int:
    """Compte le nombre total de questions dans un concours."""
    count = 0
    for module in contest.get('modules', []):
        count += len(module.get('questions', []))
    return count
