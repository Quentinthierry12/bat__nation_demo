# Discord Contests Tasks
# Tâches périodiques pour la synchronisation des concours

import asyncio
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import discord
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
    is_contest_active
)


def get_thread_metadata(thread: discord.Thread) -> Dict[str, Any]:
    """
    Extrait les métadonnées d'un thread (ID du concours, dernière mise à jour).
    
    Args:
        thread: Thread Discord
    
    Returns:
        Dictionnaire avec contest_id et last_updated (si présents)
    """
    metadata = {}
    # Chercher l'ID du concours dans le nom du thread
    # Format: "Nom du Concours [ID: xxx]"
    thread_name = thread.name
    if '[ID:' in thread_name:
        try:
            id_part = thread_name.split('[ID:')[1].split(']')[0].strip()
            metadata['contest_id'] = id_part
        except:
            pass
    
    # Chercher la date de dernière mise à jour dans le premier message
    # (stocké dans l'embed footer timestamp)
    # Cette information pourrait être stockée dans des archived messages ou metadata
    # Pour l'instant, on se base sur le timestamp du thread
    
    return metadata


async def find_contest_thread_in_forum(forum_channel: discord.ForumChannel, contest_id: str) -> Optional[discord.Thread]:
    """
    Recherche un thread associé à un concours dans le forum.
    """
    for thread in forum_channel.threads:
        if not thread.archived and not thread.locked and contest_id[:8] in thread.name:
            return thread
    return None


def find_guild_for_contest(contest: Dict[str, Any]) -> Optional[discord.Guild]:
    """
    Trouve le serveur Discord qui a configuré les concours pour un concours donné.
    Pour l'instant, on suppose que tous les serveurs enregistrés peuvent voir
    tous les concours actifs (modèle simple). Pour un modèle plus avancé,
    il faudrait une table de liaison contest_servers.
    
    Args:
        contest: Données du concours
    
    Returns:
        L'objet Guild Discord ou None
    """
    # Pour l'instant, on parcourt tous les serveurs où le bot est présent
    # et qui ont le forum concours activé
    for guild in bot.guilds:
        guild_id = str(guild.id)
        config = get_guild_contest_config(guild_id)
        if config and config.get('contest_forum_channel_id'):
            return guild
    
    return None


async def update_contest_thread(contest: Dict[str, Any], thread: discord.Thread) -> bool:
    """
    Met à jour un thread de concours avec les dernières données.
    Modifie le message initial et ajoute/met à jour les embeds des questions et participants.
    
    Args:
        contest: Données du concours
        thread: Thread Discord à mettre à jour
    
    Returns:
        True si la mise à jour a réussi
    """
    try:
        participants_count = get_contest_candidates_count(contest['id'])
        questions_count = get_contest_questions_count(contest)
        
        # Créer les embeds
        main_embed = format_contest_embed(
            contest,
            questions_count=questions_count,
            participants_count=participants_count
        )
        
        questions_embed = format_questions_embed(
            contest,
            contest.get('modules', []),
            []
        )
        
        candidates = contest.get('candidates', [])
        participants_embed = format_participants_embed(contest, candidates)
        
        # Récupérer les messages existants dans le thread
        messages = []
        async for msg in thread.history(limit=10, oldest_first=True):
            messages.append(msg)
        
        # Éditer ou créer les embeds (on attend 3 messages précis)
        if len(messages) >= 1:
            await messages[0].edit(embed=main_embed)
        else:
            await thread.send(embed=main_embed)
        
        if len(messages) >= 2:
            await messages[1].edit(embed=questions_embed)
        else:
            await thread.send(embed=questions_embed)
        
        if len(messages) >= 3:
            await messages[2].edit(embed=participants_embed)
        else:
            await thread.send(embed=participants_embed)
        
        # Supprimer les messages supplémentaires au-delà des 3 premiers (nettoyage)
        if len(messages) > 3:
            for extra_msg in messages[3:]:
                try:
                    await extra_msg.delete()
                except:
                    pass  # Ignore les erreurs de suppression (déjà supprimé, permissions)
        
        print(f"[{datetime.now()}] Thread mis à jour pour concours {contest['id'][:8]}")
        return True
        
    except Exception as e:
        print(f"Erreur lors de la mise à jour du thread {thread.id}: {e}")
        return False


async def create_contest_thread(contest: Dict[str, Any], forum_channel: discord.ForumChannel) -> Optional[discord.Thread]:
    """
    Crée un nouveau thread pour un concours dans le forum.
    
    Args:
        contest: Données du concours
        forum_channel: Canal forum où créer le thread
    
    Returns:
        Le thread créé ou None en cas d'erreur
    """
    try:
        participants_count = get_contest_candidates_count(contest['id'])
        questions_count = get_contest_questions_count(contest)
        
        # Créer les embeds
        main_embed = format_contest_embed(
            contest,
            questions_count=questions_count,
            participants_count=participants_count
        )
        
        questions_embed = format_questions_embed(
            contest,
            contest.get('modules', []),
            []
        )
        
        candidates = contest.get('candidates', [])
        participants_embed = format_participants_embed(contest, candidates)
        
        # Créer le thread avec le premier embed
        thread_title = f"{contest['name']} [ID: {contest['id'][:8]}]"
        
        thread_with_msg = await forum_channel.create_thread(
            name=thread_title,
            content="Ce thread est généré automatiquement et synchronisé avec la base de données Secure Concours.\n"
                    "Les informations ci-dessous sont mises à jour chaque heure.",
            embed=main_embed,
            auto_archive_duration=10080  # 7 jours d'inactivité
        )
        
        thread = thread_with_msg.thread  # L'objet Thread
        
        # Ajouter les embeds supplémentaires
        await thread.send(embed=questions_embed)
        await thread.send(embed=participants_embed)
        
        print(f"[{datetime.now()}] Thread créé pour concours {contest['id'][:8]}: {thread.name}")
        
        return thread
        
    except Exception as e:
        print(f"Erreur lors de la création du thread pour concours {contest['id']}: {e}")
        return None


def should_cleanup_contest(contest: Dict[str, Any]) -> bool:
    """
    Détermine si un concours doit être retiré du forum (plus actif).
    
    Args:
        contest: Données du concours
    
    Returns:
        True si le concours n'est plus actif et peut être archivé
    """
    return not is_contest_active(contest)


async def archive_contest_thread(thread: discord.Thread, reason: str = "Concours terminé"):
    """
    Archive un thread de concours (le verrouille et le marque comme archivé).
    
    Args:
        thread: Thread à archiver
        reason: Raison de l'archivage
    """
    try:
        # archiver (auto_archive) après verrouillage
        await thread.edit(archived=True, locked=True, reason=reason)
        print(f"[{datetime.now()}] Thread {thread.id} archivé: {reason}")
    except Exception as e:
        print(f"Erreur lors de l'archivage du thread {thread.id}: {e}")


# ============================================================
# BOUCLE PRINCIPALE DE SYNCHRONISATION
# ============================================================

async def sync_contests_task():
    """
    Tâche principale de synchronisation des concours.
    Exécutée périodiquement (toutes les heures).
    """
    print(f"[{datetime.now()}] Début de la synchronisation des concours...")
    
    try:
        # Récupérer tous les serveurs avec forum activé
        servers_with_forum = []
        for guild in integration.bot.guilds:
            config = get_guild_contest_config(str(guild.id))
            if config and config.get('contest_forum_channel_id'):
                servers_with_forum.append((guild, config))
        
        if not servers_with_forum:
            print("Aucun serveur avec forum de concours configuré.")
            return
        
        # Récupérer tous les concours actifs
        active_contests = get_active_contests()
        active_contest_ids = {c['id'] for c in active_contests}
        
        for guild, config in servers_with_forum:
            forum_channel_id = int(config['contest_forum_channel_id'])
            forum_channel = guild.get_channel(forum_channel_id)
            
            if not forum_channel or not isinstance(forum_channel, discord.ForumChannel):
                print(f"Forum introuvable sur {guild.name} (ID: {forum_channel_id})")
                continue
            
            print(f"Synchronisation sur {guild.name} - {forum_channel.name}")
            
            # Récupérer tous les threads actifs du forum
            existing_threads = [
                thread for thread in forum_channel.threads
                if not thread.archived and not thread.locked
            ]
            
            # Pour chaque thread existant, vérifier s'il correspond à un concours actif
            threads_to_archive = []
            for thread in existing_threads:
                # Extraire l'ID du concours du nom du thread
                thread_contest_id = None
                if '[ID:' in thread.name:
                    try:
                        id_part = thread.name.split('[ID:')[1].split(']')[0].strip()
                        thread_contest_id = id_part
                    except:
                        pass
                
                if thread_contest_id:
                    # Vérifier si ce concours est toujours actif
                    is_active = any(c['id'].startswith(thread_contest_id) for c in active_contests)
                    if not is_active:
                        threads_to_archive.append((thread, "Concours plus actif"))
                else:
                    # Thread sans ID de concours, on l'archive (proprement)
                    threads_to_archive.append((thread, "Thread non reconnu"))
            
            # Archiver les threads obsolètes
            for thread, reason in threads_to_archive:
                try:
                    await archive_contest_thread(thread, reason)
                except Exception as e:
                    print(f"Erreur archivage thread {thread.id}: {e}")
            
            # Créer/mettre à jour les threads pour les concours actifs
            for contest in active_contests:
                # Vérifier si un thread existe déjà pour ce concours
                existing_thread = await find_contest_thread_in_forum(forum_channel, contest['id'])
                
                if existing_thread:
                    # Mettre à jour
                    await update_contest_thread(contest, existing_thread)
                else:
                    # Créer un nouveau thread
                    await create_contest_thread(contest, forum_channel)
        
        print(f"[{datetime.now()}] Synchronisation terminée avec succès.")
        
    except Exception as e:
        print(f"[{datetime.now()}] Erreur lors de la synchronisation : {e}")
        import traceback
        traceback.print_exc()


# ============================================================
# DÉMARRAGE DE LA TÂCHE
# ============================================================

async def start_contests_task():
    """
    Démarre la tâche de synchronisation périodique des concours.
    À appeler depuis bot.py dans l'événement on_ready.
    """
    print("Démarrage de la tâche de synchronisation des concours...")
    
    while True:
        try:
            await sync_contests_task()
        except Exception as e:
            print(f"Erreur dans la boucle de synchronisation : {e}")
        
        # Attendre 1 heure avant la prochaine synchronisation
        await asyncio.sleep(3600)  # 3600 secondes = 1 heure
