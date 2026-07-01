# Discord Contests Integration
# utilitaires de formatage des embeds et gestion des threads

from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import discord


def format_contest_embed(contest: Dict[str, Any], questions_count: int = 0, participants_count: int = 0) -> discord.Embed:
    """
    Génère un embed Discord pour un concours actif.
    
    Args:
        contest: Données du concours (depuis Supabase)
        questions_count: Nombre de questions
        participants_count: Nombre de participants inscrits
    
    Returns:
        Embed Discord formaté
    """
    # Déterminer la couleur selon le statut
    status_colors = {
        'active': 0x00FF00,
        'draft': 0xFFFF00,
        'closed': 0xFF0000,
        'archived': 0x888888
    }
    color = status_colors.get(contest.get('status', 'draft'), 0x888888)
    
    # Créer l'embed principal
    embed = discord.Embed(
        title=f"{contest.get('name', 'Concours')}",
        description=contest.get('description', 'Aucune description disponible')[:200] + ('...' if len(contest.get('description', '')) > 200 else ''),
        color=color,
        timestamp=datetime.now(timezone.utc)
    )
    
    # Informations de base
    start_date = contest.get('start_date')
    end_date = contest.get('end_date')
    
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            embed.add_field(
                name="Début",
                value=f"<t:{int(start_dt.timestamp())}:F>",
                inline=True
            )
        except:
            embed.add_field(name="Début", value=start_date, inline=True)
    
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            embed.add_field(
                name="Fin",
                value=f"<t:{int(end_dt.timestamp())}:F>",
                inline=True
            )
        except:
            embed.add_field(name="Fin", value=end_date, inline=True)
    
    # Type de concours
    contest_type = "Public" if contest.get('type') == 'public' else "Privé"
    embed.add_field(name="Type", value=contest_type, inline=True)
    
    # Statistiques
    if participants_count > 0:
        embed.add_field(
            name="Participants",
            value=f"{participants_count} inscrit(s)",
            inline=True
        )
    
    if questions_count > 0:
        embed.add_field(
            name="Questions",
            value=f"{questions_count} question(s)",
            inline=True
        )
    
    # Niveau d'accréditation requis
    if contest.get('required_accreditation_level'):
        level = contest['required_accreditation_level']
        embed.add_field(
            name="Niveau requis",
            value=f"Niveau {level}",
            inline=True
        )
    
    # Agence (si présente)
    if contest.get('agency'):
        agency = contest['agency']
        embed.add_field(
            name="Agence",
            value=agency.get('name', 'Non spécifiée'),
            inline=True
        )
    
    # Footer avec l'ID du concours
    embed.set_footer(text=f"ID: {contest.get('id', 'N/A')} | Secure Concours")
    
    return embed


def format_questions_embed(contest: Dict[str, Any], modules: List[Dict[str, Any]], questions: List[Dict[str, Any]]) -> discord.Embed:
    """
    Génère un embed Discord avec la liste des questions d'un concours.
    
    Args:
        contest: Données du concours
        modules: Liste des modules avec leurs questions
        questions: Liste plate des questions (optionnel, pour un affegi plus détaillé)
    
    Returns:
        Embed Discord formaté
    """
    embed = discord.Embed(
        title=f"Questions - {contest.get('name', 'Concours')}",
        description="Liste des questions par module",
        color=0x0099FF,
        timestamp=datetime.now(timezone.utc)
    )
    
    if not modules:
        embed.add_field(
            name="Aucun module",
            value="Ce concours ne contient pas encore de modules.",
            inline=False
        )
        return embed
    
    total_points = 0
    total_questions = 0
    
    for module in modules:
        module_title = module.get('title', 'Sans titre')
        module_type = module.get('module_type', 'unknown')
        module_questions = module.get('questions', [])
        
        points_module = sum(q.get('points', 0) for q in module_questions)
        total_points += points_module
        total_questions += len(module_questions)
        
        if module_questions:
            questions_list = []
            for idx, q in enumerate(module_questions, 1):
                points = q.get('points', 0)
                q_type = "QCM" if q.get('question_type') == 'multiple_choice' else "Ouverte"
                questions_list.append(f"{idx}. **{q.get('content', 'Question')[:50]}...** ({points} pts - {q_type})")
            
            embed.add_field(
                name=f"{module_title} ({len(module_questions)} questions, {points_module} pts)",
                value="\n".join(questions_list[:10]) + ("\n..." if len(questions_list) > 10 else ""),
                inline=False
            )
        else:
            embed.add_field(
                name=f"{module_title}",
                value="*Aucune question dans ce module*",
                inline=False
            )
    
    embed.add_field(
        name="Total",
        value=f"**{total_questions} questions** | **{total_points} points**",
        inline=False
    )
    
    embed.set_footer(text=f"Concours ID: {contest.get('id', 'N/A')}")
    
    return embed


def format_participants_embed(contest: Dict[str, Any], candidates: List[Dict[str, Any]]) -> discord.Embed:
    """
    Génère un embed Discord avec la liste des participants d'un concours.
    
    Args:
        contest: Données du concours
        candidates: Liste des candidats inscrits
    
    Returns:
        Embed Discord formaté
    """
    embed = discord.Embed(
        title=f"Participants - {contest.get('name', 'Concours')}",
        description=f"Liste des {len(candidates)} participant(s) inscrit(s)",
        color=0x00FFAA,
        timestamp=datetime.now(timezone.utc)
    )
    
    if not candidates:
        embed.add_field(
            name="Aucun participant",
            value="Aucun candidat n'est encore inscrit à ce concours.",
            inline=False
        )
        return embed
    
    # Trier par score (si disponible) puis par nom
    sorted_candidates = sorted(
        candidates,
        key=lambda c: (-c.get('total_score', 0), c.get('name', ''))
    )
    
    # Lister les participants (limité à 25 pour éviter de dépasser la limite Discord)
    participant_lines = []
    for idx, candidate in enumerate(sorted_candidates[:25], 1):
        name = candidate.get('name', 'Anonyme')
        identifier = candidate.get('identifier', '')
        score = candidate.get('total_score', 0)
        status_emoji = {
            'invited': '',
            'started': '',
            'completed': '',
            'evaluated': ''
        }.get(candidate.get('status', ''), '')
        
        participant_lines.append(
            f"{idx}. {status_emoji} **{name}** ({identifier}) - **{score} pts**"
        )
    
    embed.add_field(
        name="Classement",
        value="\n".join(participant_lines),
        inline=False
    )
    
    if len(sorted_candidates) > 25:
        embed.add_field(
            name="Note",
            value=f"*Affichage des 25 premiers sur {len(sorted_candidates)} participants*",
            inline=False
        )
    
    embed.set_footer(text=f"Concours ID: {contest.get('id', 'N/A')} | Mis à jour")
    
    return embed


def get_contest_status_text(contest: Dict[str, Any]) -> str:
    """
    Retourne le texte formaté du statut d'un concours.
    
    Args:
        contest: Données du concours
    
    Returns:
        Texte formaté avec emoji
    """
    status_map = {
        'draft': '**Brouillon** - Le concours est en préparation',
        'active': '**Actif** - Les inscriptions sont ouvertes',
        'closed': '**Clôturé** - Plus d\'inscriptions',
        'archived': '**Archivé** - Consultable uniquement'
    }
    return status_map.get(contest.get('status', ''), '**Inconnu**')


def is_contest_active(contest: Dict[str, Any]) -> bool:
    """
    Vérifie si un concours est actif (ouvert aux inscriptions ou en cours).
    
    Args:
        contest: Données du concours
    
    Returns:
        True si le concours est actif
    """
    status = contest.get('status', '')
    if status not in ['active', 'closed']:
        return False
    
    # Vérifier les dates si présentes
    now = datetime.now(timezone.utc)
    
    start_date = contest.get('start_date')
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            if start_dt > now:
                return False  # Pas encore commencé
        except:
            pass
    
    end_date = contest.get('end_date')
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            if end_dt < now:
                return False  # Déjà terminé
        except:
            pass
    
    return status == 'active'


def should_create_thread(contest: Dict[str, Any], last_update: Optional[datetime] = None) -> bool:
    """
    Détermine si un thread doit être créé/mis à jour pour ce concours.
    Un thread est créé si le concours est actif ou récemment mis à jour.
    
    Args:
        contest: Données du concours
        last_update: Date de dernière mise à jour du thread (si connue)
    
    Returns:
        True si le thread doit être créé/mis à jour
    """
    if not is_contest_active(contest):
        return False
    
    # Si le concours a été mis à jour récemment (< 1h), on met à jour
    if last_update:
        time_since_update = datetime.now(timezone.utc) - last_update
        if time_since_update.total_seconds() < 3600:  # 1 heure
            return False
    
    return True
