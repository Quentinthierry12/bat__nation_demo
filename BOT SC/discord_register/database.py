# Discord Register — Database access
# Toutes les requêtes Supabase du module /register passent par ici.

from typing import Optional, List, Dict, Any
from discord_register import integration
from discord_register.utils import build_email


def _sb():
    return integration.supabase


# ---------------------------------------------------------------------------
# Serveur & config
# ---------------------------------------------------------------------------

def get_server(server_id: str) -> Optional[dict]:
    """discord_servers par guild id."""
    try:
        resp = _sb().table('discord_servers').select('*').eq('server_id', str(server_id)).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_server: {e}")
        return None


def get_config(server_id: str) -> Optional[dict]:
    """discord_military_config par guild id."""
    try:
        resp = _sb().table('discord_military_config').select('*').eq('server_id', str(server_id)).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_config: {e}")
        return None


def upsert_config(server_id: str, fields: Dict[str, Any]) -> Optional[dict]:
    """Crée/MAJ la config du serveur. Un champ à None est volontairement vidé
    (clear) ; register_config ne met dans `fields` que les clés intentionnelles."""
    payload = {'server_id': str(server_id)}
    payload.update(fields)
    try:
        resp = _sb().table('discord_military_config').upsert(payload, on_conflict='server_id').execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] upsert_config: {e}")
        return None


# ---------------------------------------------------------------------------
# Profils Secure Office
# ---------------------------------------------------------------------------

def get_profile_by_discord(discord_id: str) -> Optional[dict]:
    """profiles par discord_id."""
    try:
        resp = _sb().table('profiles').select('*').eq('discord_id', str(discord_id)).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_profile_by_discord: {e}")
        return None


def create_profile_for_discord(discord_id: str, full_name: str,
                               avatar_url: str = None) -> Optional[dict]:
    """
    Crée un compte auth (API admin, clé service role requise) pour un utilisateur
    Discord. Le trigger handle_new_user() crée alors la ligne profiles (avec
    discord_id/full_name/avatar depuis les métadonnées), et on_profile_created_military
    crée le military_profile. Retourne le profil créé (ou None).
    """
    synth_email = f"discord-{discord_id}@bot.dod.local"
    try:
        _sb().auth.admin.create_user({
            "email": synth_email,
            "email_confirm": True,
            "user_metadata": {
                "sub": str(discord_id),
                "provider_id": str(discord_id),
                "full_name": full_name or "Unknown User",
                "avatar_url": avatar_url or "",
            },
        })
    except Exception as e:
        msg = str(e).lower()
        # Si le compte auth existe déjà (re-run), ce n'est pas bloquant :
        # le profil a déjà été créé par le trigger, on le relit ci-dessous.
        if not any(k in msg for k in ('already', 'registered', 'exists', 'duplicate')):
            print(f"[register.db] create_profile_for_discord (auth.admin): {e}")
    # Relit le profil créé par le trigger
    return get_profile_by_discord(discord_id)


def has_web_login(discord_id: str) -> bool:
    """True si un VRAI compte web (auth.users non synthétique) existe pour ce
    discord_id. Sert au gate /register : un profil seul ne suffit pas, il faut que
    la personne se soit connectée une fois sur le web. RPC has_web_login (service role).
    En cas d'erreur, on renvoie False (= on redemande le login, côté prudent)."""
    try:
        resp = _sb().rpc('has_web_login', {'p_discord_id': str(discord_id)}).execute()
        return bool(resp.data)
    except Exception as e:
        print(f"[register.db] has_web_login: {e}")
        return False


def get_bot_inventory(category: str = None) -> List[dict]:
    """Inventaire des comptes synthétiques @bot.dod.local (RPC bot_account_inventory).
    Si `category` est fourni, ne renvoie que cette catégorie
    (needs_relink | stuck_on_bot | ok_on_web | orphan)."""
    try:
        rows = _sb().rpc('bot_account_inventory').execute().data or []
    except Exception as e:
        print(f"[register.db] get_bot_inventory: {e}")
        return []
    if category:
        rows = [r for r in rows if r.get('category') == category]
    return rows


# ---------------------------------------------------------------------------
# Mappings rôle -> grade militaire
# ---------------------------------------------------------------------------

def get_rank_mappings(server_id: str) -> List[dict]:
    try:
        resp = _sb().table('discord_rank_mappings').select('*').eq('server_id', str(server_id)).execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] get_rank_mappings: {e}")
        return []


def upsert_rank_mapping(server_id: str, role_id: str, rank_id: str,
                        unit_id: Optional[str], priority: int) -> Optional[dict]:
    payload = {
        'server_id': str(server_id),
        'discord_role_id': str(role_id),
        'rank_id': rank_id,
        'unit_id': unit_id,
        'priority': priority,
    }
    try:
        resp = _sb().table('discord_rank_mappings').upsert(
            payload, on_conflict='server_id,discord_role_id').execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] upsert_rank_mapping: {e}")
        return None


def remove_rank_mapping(server_id: str, role_id: str) -> bool:
    try:
        _sb().table('discord_rank_mappings').delete()\
            .eq('server_id', str(server_id)).eq('discord_role_id', str(role_id)).execute()
        return True
    except Exception as e:
        print(f"[register.db] remove_rank_mapping: {e}")
        return False


# ---------------------------------------------------------------------------
# Grades / unités militaires
# ---------------------------------------------------------------------------

def get_branch_ranks(branch_id: str) -> List[dict]:
    """Grades d'une branche, ordonnés."""
    try:
        resp = _sb().table('military_ranks').select('*')\
            .eq('branch_id', branch_id).order('order_index').execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] get_branch_ranks: {e}")
        return []


def get_rank(rank_id: str) -> Optional[dict]:
    try:
        resp = _sb().table('military_ranks').select('*').eq('id', rank_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_rank: {e}")
        return None


def get_unit(unit_id: str) -> Optional[dict]:
    if not unit_id:
        return None
    try:
        resp = _sb().table('military_units').select('*').eq('id', unit_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_unit: {e}")
        return None


def get_next_rank(branch_id: str, current_order_index: int) -> Optional[dict]:
    """Grade juste au-dessus (order_index suivant) dans la même branche."""
    if not branch_id:
        return None
    try:
        resp = _sb().table('military_ranks').select('*')\
            .eq('branch_id', branch_id).gt('order_index', current_order_index)\
            .order('order_index').limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_next_rank: {e}")
        return None


def get_profile_name(profile_id: str) -> Optional[str]:
    if not profile_id:
        return None
    try:
        resp = _sb().table('profiles').select('full_name').eq('id', profile_id).limit(1).execute()
        return resp.data[0].get('full_name') if resp.data else None
    except Exception as e:
        print(f"[register.db] get_profile_name: {e}")
        return None


def get_unit_xo_names(unit_id: str) -> List[str]:
    """Noms des XO (executive officers) d'une unité."""
    if not unit_id:
        return []
    try:
        resp = _sb().table('unit_xos').select('profile_id').eq('unit_id', unit_id).execute()
        ids = [r['profile_id'] for r in (resp.data or []) if r.get('profile_id')]
        if not ids:
            return []
        p = _sb().table('profiles').select('full_name').in_('id', ids).execute()
        return [r.get('full_name') for r in (p.data or []) if r.get('full_name')]
    except Exception as e:
        print(f"[register.db] get_unit_xo_names: {e}")
        return []


def sync_military_rank(profile_id: str, rank_id: str, unit_id: Optional[str],
                       mirror: bool, rank_name: str = "", unit_name: str = "") -> bool:
    """
    UPDATE military_profiles (la ligne existe déjà via le trigger d'auto-création).
    Si mirror : recopie aussi grade/unit en texte dans profiles.
    """
    try:
        # upsert : crée la ligne military_profiles si elle n'existe pas encore
        _sb().table('military_profiles').upsert({
            'id': profile_id,
            'rank_id': rank_id,
            'unit_id': unit_id,
        }, on_conflict='id').execute()

        if mirror:
            mirror_fields = {'grade': rank_name}
            if unit_name:
                mirror_fields['unit'] = unit_name
            _sb().table('profiles').update(mirror_fields).eq('id', profile_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] sync_military_rank: {e}")
        return False


# ---------------------------------------------------------------------------
# Email / MDT
# ---------------------------------------------------------------------------

def get_mail_account_for_user(user_id: str) -> Optional[dict]:
    try:
        resp = _sb().table('mail_accounts').select('*')\
            .eq('owner_user_id', user_id).eq('is_active', True).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_mail_account_for_user: {e}")
        return None


def get_owned_emails(user_id: str) -> List[str]:
    """Toutes les adresses actives possédées par l'utilisateur."""
    try:
        resp = _sb().table('mail_accounts').select('email')\
            .eq('owner_user_id', user_id).eq('is_active', True).execute()
        return [r['email'] for r in (resp.data or []) if r.get('email')]
    except Exception as e:
        print(f"[register.db] get_owned_emails: {e}")
        return []


def get_owned_mail_accounts(user_id: str) -> List[dict]:
    """Adresses possédées avec leur id (pour relier à un agent MDT)."""
    try:
        resp = _sb().table('mail_accounts').select('id, email')\
            .eq('owner_user_id', user_id).eq('is_active', True).execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] get_owned_mail_accounts: {e}")
        return []


def set_agent_mail_account(agent_id: str, account_id: str) -> bool:
    """Relie une boîte mail à l'agent MDT (federal)."""
    try:
        _sb().table('cad_profiles').update({'mail_account_id': account_id})\
            .eq('id', agent_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] set_agent_mail_account: {e}")
        return False


def get_military_profile(profile_id: str) -> Optional[dict]:
    try:
        resp = _sb().table('military_profiles').select('*').eq('id', profile_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_military_profile: {e}")
        return None


def set_notification_email(profile_id: str, email: str) -> bool:
    """Définit l'adresse de notification militaire sur les DEUX colonnes
    (contact_email reçoit les notifs ; on garde secure_office_email synchro)."""
    try:
        _sb().table('military_profiles').upsert({
            'id': profile_id,
            'contact_email': email,
            'secure_office_email': email,
        }, on_conflict='id').execute()
        return True
    except Exception as e:
        print(f"[register.db] set_notification_email: {e}")
        return False


def get_cad_department(dept_id: str) -> Optional[dict]:
    try:
        resp = _sb().table('cad_departments').select('*').eq('id', dept_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_cad_department: {e}")
        return None


def get_cad_grades(dept_id: str) -> List[dict]:
    try:
        resp = _sb().table('cad_grades').select('*')\
            .eq('department_id', dept_id).order('rank_order').execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] get_cad_grades: {e}")
        return []


def get_cad_grade(grade_id: str) -> Optional[dict]:
    if not grade_id:
        return None
    try:
        resp = _sb().table('cad_grades').select('*').eq('id', grade_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_cad_grade: {e}")
        return None


def get_cad_unit(unit_id: str) -> Optional[dict]:
    if not unit_id:
        return None
    try:
        resp = _sb().table('cad_units').select('*').eq('id', unit_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_cad_unit: {e}")
        return None


def get_mail_account_by_id(account_id: str) -> Optional[dict]:
    if not account_id:
        return None
    try:
        resp = _sb().table('mail_accounts').select('*').eq('id', account_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_mail_account_by_id: {e}")
        return None


def find_cad_grade(department_id: str, query: str) -> Optional[dict]:
    """Trouve un grade MDT dans un département par UUID ou nom (exact puis partiel)."""
    grades = get_cad_grades(department_id)
    q = (query or "").strip().lower()
    for g in grades:
        if str(g['id']) == query:
            return g
    for g in grades:
        if (g.get('name') or "").lower() == q:
            return g
    for g in grades:
        if q and q in (g.get('name') or "").lower():
            return g
    return None


def set_cad_grade_role(grade_id: str, role_id: Optional[str]) -> bool:
    """Lie (ou délie si role_id=None) un rôle Discord à un grade MDT."""
    try:
        _sb().table('cad_grades').update({'discord_role_id': role_id})\
            .eq('id', grade_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] set_cad_grade_role: {e}")
        return False


def get_cad_agent(user_id: str, dept_id: str) -> Optional[dict]:
    try:
        resp = _sb().table('cad_profiles').select('*')\
            .eq('user_id', user_id).eq('department_id', dept_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_cad_agent: {e}")
        return None


def next_badge(dept_id: str) -> Optional[str]:
    """Prochain badge 6 chiffres libre via la fonction SQL next_cad_badge_number."""
    try:
        resp = _sb().rpc('next_cad_badge_number', {'p_department_id': dept_id}).execute()
        return resp.data if resp.data else None
    except Exception as e:
        print(f"[register.db] next_badge (rpc): {e}")
        return None


def badge_taken(dept_id: str, badge: str) -> bool:
    try:
        resp = _sb().table('cad_profiles').select('id')\
            .eq('department_id', dept_id).eq('badge_number', badge).limit(1).execute()
        return bool(resp.data)
    except Exception as e:
        print(f"[register.db] badge_taken: {e}")
        return True  # prudence : considérer pris en cas d'erreur


def match_cad_grade_by_roles(dept_id: str, role_ids: set) -> Optional[str]:
    """Retourne le grade_id MDT dont discord_role_id est porté par le membre."""
    for g in get_cad_grades(dept_id):
        rid = g.get('discord_role_id')
        if rid and str(rid) in role_ids:
            return g['id']
    return None


def create_cad_agent(user_id: str, dept_id: str, full_name: str,
                     badge_number: str, grade_id: Optional[str]) -> Optional[dict]:
    payload = {
        'user_id': user_id,
        'department_id': dept_id,
        'full_name': full_name,
        'badge_number': badge_number,
        'grade_id': grade_id,
    }
    try:
        resp = _sb().table('cad_profiles').insert(payload).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] create_cad_agent: {e}")
        return None


def email_exists(email: str) -> bool:
    try:
        resp = _sb().table('mail_accounts').select('id').eq('email', email).limit(1).execute()
        return bool(resp.data)
    except Exception as e:
        print(f"[register.db] email_exists: {e}")
        return True


def unique_email(email_format: str, email_domain: str, prenom: str, nom: str,
                 badge: str = "", callsign: str = "") -> str:
    """Construit une adresse unique (suffixe numérique en cas de collision)."""
    base = build_email(email_format, email_domain, prenom, nom, badge, callsign)
    if not email_exists(base):
        return base
    local, _, domain = base.partition('@')
    i = 2
    while i < 1000:
        candidate = f"{local}{i}@{domain}"
        if not email_exists(candidate):
            return candidate
        i += 1
    return base


def _is_uuid(value: str) -> bool:
    import re as _re
    return bool(_re.fullmatch(
        r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}',
        (value or '').strip()))


def find_branch(query: str) -> Optional[dict]:
    """Résout une branche par UUID ou par nom (ilike)."""
    q = (query or '').strip()
    try:
        if _is_uuid(q):
            resp = _sb().table('military_branches').select('*').eq('id', q).limit(1).execute()
        else:
            resp = _sb().table('military_branches').select('*').ilike('name', f'%{q}%').limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] find_branch: {e}")
        return None


def find_department(query: str) -> Optional[dict]:
    """Résout un département MDT par UUID, nom ou short_name."""
    q = (query or '').strip()
    try:
        if _is_uuid(q):
            resp = _sb().table('cad_departments').select('*').eq('id', q).limit(1).execute()
        else:
            resp = _sb().table('cad_departments').select('*')\
                .or_(f'name.ilike.%{q}%,short_name.ilike.%{q}%').limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] find_department: {e}")
        return None


def find_rank(query: str, branch_id: Optional[str] = None) -> Optional[dict]:
    """Résout un grade militaire par UUID ou nom, optionnellement scopé à une branche."""
    q = (query or '').strip()
    try:
        builder = _sb().table('military_ranks').select('*')
        if _is_uuid(q):
            builder = builder.eq('id', q)
        else:
            builder = builder.ilike('name', f'%{q}%')
            if branch_id:
                builder = builder.eq('branch_id', branch_id)
        resp = builder.limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] find_rank: {e}")
        return None


def find_military_unit(query: str, branch_id: Optional[str] = None) -> Optional[dict]:
    q = (query or '').strip()
    if not q:
        return None
    try:
        builder = _sb().table('military_units').select('*')
        if _is_uuid(q):
            builder = builder.eq('id', q)
        else:
            builder = builder.ilike('name', f'%{q}%')
            if branch_id:
                builder = builder.eq('branch_id', branch_id)
        resp = builder.limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] find_military_unit: {e}")
        return None


# ---------------------------------------------------------------------------
# CAD (cad_external_persons) — recherche floue + création + lien
# ---------------------------------------------------------------------------

def cad_person_search(query: str, limit: int = 5) -> List[dict]:
    """Recherche tolérante aux fautes via la fonction SQL cad_person_search."""
    try:
        resp = _sb().rpc('cad_person_search', {'p_query': query, 'p_limit': limit}).execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] cad_person_search: {e}")
        return []


def create_cad_person(first_name: str, last_name: str) -> Optional[dict]:
    first_name = (first_name or "").strip()
    last_name = (last_name or "").strip()
    if not first_name or not last_name:
        print(f"[register.db] create_cad_person REFUSÉ (vide): "
              f"first='{first_name}' last='{last_name}'")
        return None
    try:
        resp = _sb().table('cad_external_persons').insert({
            'first_name': first_name, 'last_name': last_name,
            'nationality': 'Américaine',
        }).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] create_cad_person: {e}")
        return None


def ensure_cad_person(first_name: str, last_name: str) -> Optional[dict]:
    """Crée la fiche civile si aucune fiche au MÊME nom n'existe (dédup), sinon
    retourne l'existante. Utilisé pour synchroniser les agents fédéraux vers ERIN."""
    first_name = (first_name or "").strip()
    last_name = (last_name or "").strip()
    if not first_name or not last_name:
        return None
    for r in cad_person_search(f"{first_name} {last_name}", 5):
        if ((r.get('first_name') or '').strip().lower() == first_name.lower()
                and (r.get('last_name') or '').strip().lower() == last_name.lower()):
            return r  # déjà au registre civil
    return create_cad_person(first_name, last_name)


# ---------------------------------------------------------------------------
# Personnages secondaires (alts) — /create_person
# ---------------------------------------------------------------------------

def count_alt_persons(discord_id: str) -> int:
    """Nombre de fiches civiles créées par ce Discord ID (pour le quota)."""
    try:
        resp = _sb().table('cad_external_persons').select('id', count='exact')\
            .eq('created_by_discord_id', str(discord_id)).execute()
        return resp.count or 0
    except Exception as e:
        print(f"[register.db] count_alt_persons: {e}")
        return 0


def get_alt_persons(discord_id: str) -> List[dict]:
    """Fiches secondaires d'un joueur (pour /my_persons)."""
    try:
        resp = _sb().table('cad_external_persons')\
            .select('id, first_name, last_name, date_of_birth, contact_email')\
            .eq('created_by_discord_id', str(discord_id))\
            .order('created_at').execute()
        return resp.data or []
    except Exception as e:
        print(f"[register.db] get_alt_persons: {e}")
        return []


def create_alt_person(first_name: str, last_name: str, discord_id: str,
                      dob: Optional[str] = None, birthplace: Optional[str] = None,
                      nationality: Optional[str] = None) -> Optional[dict]:
    """Crée une fiche civile secondaire tracée (created_by_discord_id).
    Comme create_cad_person mais tolère les doublons de nom (persos multiples)."""
    first_name = (first_name or "").strip()
    last_name = (last_name or "").strip()
    if not first_name or not last_name:
        print(f"[register.db] create_alt_person REFUSÉ (vide): "
              f"first='{first_name}' last='{last_name}'")
        return None
    payload = {
        'first_name': first_name,
        'last_name': last_name,
        'nationality': (nationality or "").strip() or 'Américaine',
        'created_by_discord_id': str(discord_id),
    }
    if dob:
        payload['date_of_birth'] = dob
    if birthplace:
        payload['place_of_birth'] = birthplace.strip()
    try:
        resp = _sb().table('cad_external_persons').insert(payload).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] create_alt_person: {e}")
        return None


# ---------------------------------------------------------------------------
# État civil (panneau citoyen) — fiche civile liée via l'email
# ---------------------------------------------------------------------------

def civil_unique_email(prenom: str, nom: str) -> str:
    """Adresse civile unique : prenom.nom@secureoffice.gov."""
    return unique_email('{prenom}.{nom}', 'secureoffice.gov', prenom, nom)


def get_my_civil_person(profile_id: str) -> Optional[dict]:
    """Fiche civile de l'utilisateur = celle liée (linked_account_id) à un de ses mails."""
    try:
        accts = _sb().table('mail_accounts').select('id')\
            .eq('owner_user_id', profile_id).execute()
        ids = [a['id'] for a in (accts.data or []) if a.get('id')]
        if not ids:
            return None
        resp = _sb().table('cad_external_persons').select('*')\
            .in_('linked_account_id', ids).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_my_civil_person: {e}")
        return None


def create_civil_account_and_link(email: str, owner_user_id: str, person_id: str) -> Optional[dict]:
    """Crée le mail civil + le relie à la fiche (linked_account_id + contact_email)."""
    try:
        acc = _sb().table('mail_accounts').insert({
            'email': email, 'type': 'personal', 'owner_user_id': owner_user_id,
            'clearance_level': 1, 'is_active': True,
        }).execute()
        account = acc.data[0] if acc.data else None
        if not account:
            return None
        _sb().table('cad_external_persons').update({
            'linked_account_id': account['id'], 'contact_email': email,
        }).eq('id', person_id).execute()
        return account
    except Exception as e:
        print(f"[register.db] create_civil_account_and_link: {e}")
        return None


def find_owned_or_accessible_account(profile_id: str, email: str) -> Optional[dict]:
    """Retourne le mail_account si l'utilisateur le possède OU y a accès, sinon None.
    Sert à autoriser une adresse custom (ex. secdef@dod.mil) que l'utilisateur détient."""
    email = (email or "").strip().lower()
    if not email:
        return None
    try:
        acc = _sb().table('mail_accounts').select('id, email, owner_user_id')\
            .eq('email', email).limit(1).execute()
        if not acc.data:
            return None
        account = acc.data[0]
        if account.get('owner_user_id') == profile_id:
            return account
        access = _sb().table('mail_account_access').select('user_id')\
            .eq('account_id', account['id']).eq('user_id', profile_id).limit(1).execute()
        return account if access.data else None
    except Exception as e:
        print(f"[register.db] find_owned_or_accessible_account: {e}")
        return None


def link_account_to_civil_person(account_id: str, email: str, person_id: str) -> bool:
    """Relie un mail_account EXISTANT à la fiche civile (sans en créer un nouveau)."""
    try:
        _sb().table('cad_external_persons').update({
            'linked_account_id': account_id, 'contact_email': email,
        }).eq('id', person_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] link_account_to_civil_person: {e}")
        return False


def get_erin_status(person_id: str) -> Optional[dict]:
    """Ligne ERIN (état civil) liée à la fiche CAD, ou None si pas encore synchronisée."""
    try:
        resp = _sb().table('erin_civilians').select('id, cad_synced_at')\
            .eq('cad_sync_id', str(person_id)).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_erin_status: {e}")
        return None


def set_cad_person_id(profile_id: str, cad_person_id: str) -> bool:
    try:
        _sb().table('military_profiles').upsert(
            {'id': profile_id, 'cad_person_id': cad_person_id}, on_conflict='id').execute()
        return True
    except Exception as e:
        print(f"[register.db] set_cad_person_id: {e}")
        return False


def update_cad_person_email(cad_person_id: str, email: str) -> bool:
    """Renseigne contact_email sur la fiche CAD (pour la notif ERIN à la sync)."""
    if not cad_person_id or not email:
        return False
    try:
        _sb().table('cad_external_persons').update({'contact_email': email})\
            .eq('id', cad_person_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] update_cad_person_email: {e}")
        return False


def get_cad_person(cad_person_id: str) -> Optional[dict]:
    if not cad_person_id:
        return None
    try:
        resp = _sb().table('cad_external_persons').select('*')\
            .eq('id', cad_person_id).limit(1).execute()
        return resp.data[0] if resp.data else None
    except Exception as e:
        print(f"[register.db] get_cad_person: {e}")
        return None


# ---------------------------------------------------------------------------
# Gate / staff
# ---------------------------------------------------------------------------

def get_clearance_by_discord(discord_id: str) -> int:
    p = get_profile_by_discord(discord_id)
    return int((p or {}).get('clearance_level') or 0)


def get_profiles_by_discord_ids(ids: list) -> Dict[str, dict]:
    """Map discord_id -> profil, pour les opérations de masse."""
    if not ids:
        return {}
    try:
        resp = _sb().table('profiles').select('*')\
            .in_('discord_id', [str(i) for i in ids]).execute()
        return {p['discord_id']: p for p in (resp.data or []) if p.get('discord_id')}
    except Exception as e:
        print(f"[register.db] get_profiles_by_discord_ids: {e}")
        return {}


# ---------------------------------------------------------------------------
# Résolution de grade partagée (register / auto-sync / resync)
# ---------------------------------------------------------------------------

def get_mapped_role_ids(config: dict, server_id: str) -> set:
    """Rôles Discord mappés à un grade, selon le mode du serveur.
    military -> discord_rank_mappings ; federal -> cad_grades.discord_role_id."""
    if (config or {}).get('mode') == 'federal':
        dept_id = (config or {}).get('cad_department_id')
        if not dept_id:
            return set()
        return {g['discord_role_id'] for g in get_cad_grades(dept_id) if g.get('discord_role_id')}
    return {m['discord_role_id'] for m in get_rank_mappings(server_id)}


def set_agent_grade(agent_id: str, grade_id: Optional[str]) -> bool:
    """MAJ du grade MDT d'un agent (cad_profiles.grade_id)."""
    try:
        _sb().table('cad_profiles').update({'grade_id': grade_id}).eq('id', agent_id).execute()
        return True
    except Exception as e:
        print(f"[register.db] set_agent_grade: {e}")
        return False


def resolve_rank_from_roles(server_id: str, role_ids: set):
    """Retourne (rank, unit) le plus prioritaire pour ces rôles, ou (None, None)."""
    mappings = get_rank_mappings(server_id)
    matched = [m for m in mappings if m.get('discord_role_id') in role_ids]
    if not matched:
        return None, None
    best = max(matched, key=lambda m: m.get('priority', 0))
    rank = get_rank(best['rank_id'])
    unit = get_unit(best.get('unit_id')) if best.get('unit_id') else None
    return rank, unit


def get_notification_email(profile_id: str) -> Optional[str]:
    mp = get_military_profile(profile_id)
    email = (mp or {}).get('contact_email') or (mp or {}).get('secure_office_email')
    if email:
        return email
    owned = get_owned_emails(profile_id)
    return owned[0] if owned else None


# ---------------------------------------------------------------------------
# Mail de notification de grade (réutilise le système mail Secure Office)
# ---------------------------------------------------------------------------

def send_grade_mail(to_email: str, full_name: str, rank_name: Optional[str]) -> bool:
    """Mail 'mise à jour de grade' vers contact_email. Corps HTML SANS retour ligne
    (le viewer transforme \\n en <br/>)."""
    if not to_email:
        return False
    rank_txt = rank_name if rank_name else "Aucun grade"
    body = (
        "<div style=\"padding:20px;background:#0f1117;color:#fff;font-family:sans-serif;"
        "border-radius:12px;border:1px solid #1f2937;max-width:600px;margin:0 auto;\">"
        "<h2 style=\"color:#4f46e5;margin-top:0;border-bottom:1px solid #1f2937;padding-bottom:12px;\">"
        "Organigramme militaire — Mise à jour de grade</h2>"
        f"<p>Bonjour {full_name or 'Soldat'},</p>"
        f"<p>Votre grade a été mis à jour : <strong style=\"color:#10b981;\">{rank_txt}</strong>.</p>"
        "<p style=\"color:#9ca3af;font-size:12px;margin-top:24px;\">"
        "Secure Office • Military Command — message automatique.</p></div>"
    )
    try:
        mail = _sb().table('mails').insert({
            'sender_address': 'military-command@secureoffice.gov',
            'subject': 'Mise à jour de votre grade',
            'body': body,
            'classification_level': 1,
        }).execute()
        if not mail.data:
            return False
        mail_id = mail.data[0]['id']
        owner = None
        acc = _sb().table('mail_accounts').select('owner_user_id')\
            .eq('email', to_email).limit(1).execute()
        if acc.data:
            owner = acc.data[0].get('owner_user_id')
        _sb().table('mail_recipients').insert({
            'mail_id': mail_id,
            'recipient_address': to_email,
            'owner_user_id': owner,
            'box': 'inbox',
            'is_read': False,
        }).execute()
        return True
    except Exception as e:
        print(f"[register.db] send_grade_mail: {e}")
        return False


def send_registration_mail(to_email: str, full_name: str) -> bool:
    """Mail Secure Office de confirmation d'enregistrement. HTML sans \\n."""
    if not to_email:
        return False
    body = (
        "<div style=\"padding:20px;background:#0f1117;color:#fff;font-family:sans-serif;"
        "border-radius:12px;border:1px solid #1f2937;max-width:600px;margin:0 auto;\">"
        "<h2 style=\"color:#4f46e5;margin-top:0;border-bottom:1px solid #1f2937;padding-bottom:12px;\">"
        "Enregistrement confirmé</h2>"
        f"<p>Bonjour {full_name or 'Agent'},</p>"
        "<p>Ton enregistrement est bien pris en compte. "
        "La <strong>synchronisation complète</strong> (état civil / registre) peut prendre "
        "<strong style=\"color:#10b981;\">jusqu'à 24 h</strong>.</p>"
        "<p style=\"color:#9ca3af;font-size:12px;margin-top:24px;\">"
        "Secure Office • message automatique.</p></div>"
    )
    try:
        mail = _sb().table('mails').insert({
            'sender_address': 'no-reply@secureoffice.gov',
            'subject': 'Enregistrement confirmé',
            'body': body,
            'classification_level': 1,
        }).execute()
        if not mail.data:
            return False
        mail_id = mail.data[0]['id']
        owner = None
        acc = _sb().table('mail_accounts').select('owner_user_id')\
            .eq('email', to_email).limit(1).execute()
        if acc.data:
            owner = acc.data[0].get('owner_user_id')
        _sb().table('mail_recipients').insert({
            'mail_id': mail_id, 'recipient_address': to_email,
            'owner_user_id': owner, 'box': 'inbox', 'is_read': False,
        }).execute()
        return True
    except Exception as e:
        print(f"[register.db] send_registration_mail: {e}")
        return False


def create_mail_account_and_link(email: str, owner_user_id: str,
                                 cad_profile_id: Optional[str],
                                 military_profile_id: Optional[str]) -> Optional[dict]:
    """Crée le mail_account 'personal' et le lie à l'agent + au profil militaire."""
    try:
        resp = _sb().table('mail_accounts').insert({
            'email': email,
            'type': 'personal',
            'owner_user_id': owner_user_id,
            'clearance_level': 1,
            'is_active': True,
        }).execute()
        account = resp.data[0] if resp.data else None
        if not account:
            return None

        if cad_profile_id:
            _sb().table('cad_profiles').update({'mail_account_id': account['id']})\
                .eq('id', cad_profile_id).execute()
        if military_profile_id:
            _sb().table('military_profiles').upsert({
                'id': military_profile_id,
                'secure_office_email': email,
                'contact_email': email,  # contact_email = adresse qui reçoit les notifs
            }, on_conflict='id').execute()
        return account
    except Exception as e:
        print(f"[register.db] create_mail_account_and_link: {e}")
        return None
