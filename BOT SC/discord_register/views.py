# Discord Register — UI (wizard)
# Vues, menus et modals du flow /register.

import discord

from discord_register import database as db
from discord_register.utils import LOGIN_URL, MDT_URL, is_valid_badge

WIZARD_TIMEOUT = 300  # 5 min


# ---------------------------------------------------------------------------
# Embeds
# ---------------------------------------------------------------------------

def _rank_label(rank: dict, unit: dict = None) -> str:
    label = rank.get('name', 'Grade')
    if unit:
        label += f" · {unit.get('name')}"
    return label


def success_embed(rank_label: str = None, email: str = None, email_note: str = None,
                  title: str = "Profil militaire à jour",
                  description: str = "Tes informations sont enregistrées.") -> discord.Embed:
    embed = discord.Embed(title=title, description=description, color=0x00FF00)
    if rank_label:
        embed.add_field(name="Grade", value=rank_label, inline=False)
    if email:
        embed.add_field(name="Email (notifications)", value=email, inline=False)
    elif email_note:
        embed.add_field(name="Email", value=email_note, inline=False)
    embed.set_footer(text="DoD Secure Office • Military Organigram")
    return embed


def build_summary_embed(profile: dict, extra_note: str = None) -> discord.Embed:
    """Fiche militaire — relit la BD (reflète ce qui a réellement persisté)."""
    mp = db.get_military_profile(profile['id'])
    rank = db.get_rank(mp['rank_id']) if mp and mp.get('rank_id') else None
    unit = db.get_unit(mp['unit_id']) if mp and mp.get('unit_id') else None
    cad = db.get_cad_person(mp['cad_person_id']) if mp and mp.get('cad_person_id') else None
    email = (mp or {}).get('contact_email') or (mp or {}).get('secure_office_email')
    points = int((mp or {}).get('advancement_points') or 0)
    status = (mp or {}).get('status') or 'active'

    embed = discord.Embed(
        title=f"Fiche militaire — {profile.get('full_name') or 'Agent'}",
        color=0x4f46e5)

    cad_txt = f"{cad.get('first_name', '')} {cad.get('last_name', '')}".strip() if cad else None
    embed.add_field(name="Identité CAD", value=(cad_txt or "non liée"), inline=True)
    embed.add_field(name="Grade", value=(rank['name'] if rank else "aucun"), inline=True)
    embed.add_field(name="Statut", value=status, inline=True)

    # Avancement : points avant la prochaine promotion
    if rank:
        nxt = db.get_next_rank(rank.get('branch_id'), rank.get('order_index') or 0)
        if nxt:
            need = max(0, int(nxt.get('points_required') or 0) - points)
            embed.add_field(name="Avancement",
                            value=f"{points} pts · encore **{need}** pour **{nxt['name']}**",
                            inline=False)
        else:
            embed.add_field(name="Avancement",
                            value=f"{points} pts · grade le plus élevé", inline=False)
    else:
        embed.add_field(name="Avancement", value=f"{points} pts", inline=False)

    # Unité + chaîne de commandement (CO = chef, XO = officiers exécutifs)
    if unit:
        co = db.get_profile_name(unit.get('chief_id'))
        xos = db.get_unit_xo_names(unit['id'])
        embed.add_field(name="Unité", value=unit.get('name', '—'), inline=False)
        embed.add_field(name="‍CO (chef)", value=(co or "—"), inline=True)
        embed.add_field(name="XO", value=(", ".join(xos) if xos else "—"), inline=True)
    else:
        embed.add_field(name="Unité", value="aucune", inline=False)

    embed.add_field(name="Email (notifications)", value=(email or "aucun"), inline=False)
    if extra_note:
        embed.add_field(name="Info", value=extra_note, inline=False)
    embed.set_footer(text="DoD Secure Office • Military Organigram")
    return embed


def build_mdt_card(profile: dict, config: dict, extra_note: str = None) -> discord.Embed:
    """Fiche agent MDT (mode federal) — lit cad_profiles."""
    dept_id = (config or {}).get('cad_department_id')
    agent = db.get_cad_agent(profile['id'], dept_id) if dept_id else None
    dept = db.get_cad_department(dept_id) if dept_id else None
    grade = db.get_cad_grade(agent.get('grade_id')) if agent else None
    unit = db.get_cad_unit(agent.get('unit_id')) if agent else None
    mail = db.get_mail_account_by_id(agent.get('mail_account_id')) if agent else None

    name = (agent.get('full_name') if agent else None) or profile.get('full_name') or 'Agent'
    embed = discord.Embed(title=f"Fiche agent — {name}", color=0x4f46e5)
    embed.add_field(name="Agence", value=(dept.get('name') if dept else ""), inline=False)
    embed.add_field(name="Grade", value=(grade.get('name') if grade else "aucun"), inline=True)
    embed.add_field(name="Badge", value=(agent.get('badge_number') if agent else ""), inline=True)
    embed.add_field(name="Callsign",
                    value=((agent.get('callsign') if agent else None) or "—"), inline=True)
    if unit:
        embed.add_field(name="Unité", value=unit.get('name', '—'), inline=True)
    embed.add_field(name="Statut",
                    value=((agent.get('status') if agent else None) or "—"), inline=True)
    embed.add_field(name="Email (notifications)",
                    value=((mail.get('email') if mail else None) or "aucun"), inline=False)
    if extra_note:
        embed.add_field(name="Info", value=extra_note, inline=False)
    embed.set_footer(text="DoD Secure Office • MDT")
    return embed


async def send_military_card(interaction: discord.Interaction, profile: dict,
                            config: dict = None, role_ids: set = None,
                            extra_note: str = None, notify: bool = False):
    """Envoie la fiche (militaire OU MDT selon le mode) + les boutons d'action.
    notify=True (fin d'un enregistrement frais) -> mail + DM récapitulatif."""
    if (config or {}).get('mode') == 'federal':
        embed = build_mdt_card(profile, config, extra_note=extra_note)
    else:
        embed = build_summary_embed(profile, extra_note=extra_note)
    await interaction.followup.send(
        embed=embed,
        view=MilitaryCardView(profile, config, role_ids or set()),
        ephemeral=True)
    if notify:
        await send_registration_recap(interaction.user, profile, config)


async def send_registration_recap(user, profile: dict, config: dict):
    """Fin d'enregistrement : mail Secure Office + DM récapitulatif (sync ≤ 24 h)."""
    is_federal = (config or {}).get('mode') == 'federal'

    # Adresse cible (federal -> mailbox de l'agent ; military -> notif email)
    email = None
    if is_federal:
        dept_id = (config or {}).get('cad_department_id')
        agent = db.get_cad_agent(profile['id'], dept_id) if dept_id else None
        if agent and agent.get('mail_account_id'):
            m = db.get_mail_account_by_id(agent['mail_account_id'])
            email = m.get('email') if m else None
    else:
        email = db.get_notification_email(profile['id'])

    if email:
        db.send_registration_mail(email, profile.get('full_name'))
        # Renseigne contact_email sur la fiche CAD -> permet la notif ERIN à la sync.
        if is_federal:
            dept_id = (config or {}).get('cad_department_id')
            agent = db.get_cad_agent(profile['id'], dept_id) if dept_id else None
            if agent and agent.get('full_name'):
                parts = agent['full_name'].split(' ', 1)
                person = db.ensure_cad_person(parts[0], parts[1] if len(parts) > 1 else '')
                if person:
                    db.update_cad_person_email(person['id'], email)
        else:
            mp = db.get_military_profile(profile['id'])
            if mp and mp.get('cad_person_id'):
                db.update_cad_person_email(mp['cad_person_id'], email)

    # DM récapitulatif
    try:
        embed = build_mdt_card(profile, config) if is_federal else build_summary_embed(profile)
        embed.add_field(
            name="En attente de synchronisation",
            value="Tu es **enregistré sur le CAD**, en **attente de synchronisation vers le "
                  "registre ERIN** (état civil) — ça peut prendre **jusqu'à 24 h**.",
            inline=False)
        if email:
            embed.add_field(
                name="Confirmation",
                value=f"Mail envoyé à **{email}**. Tu recevras un **second mail** dès que la "
                      "synchronisation ERIN sera finalisée.",
                inline=False)
        if is_federal:
            embed.add_field(name="Accès MDT", value=MDT_URL, inline=False)
        await user.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        pass


async def followup_notif_email(interaction: discord.Interaction, profile: dict,
                               config: dict, role_ids: set):
    """Sélecteur d'adresse de notification (partagé /notif_email + bouton fiche)."""
    if (config or {}).get('mode') == 'federal':
        await followup_federal_email(interaction, profile, config, role_ids)
        return

    mp = db.get_military_profile(profile['id'])
    current = (mp or {}).get('contact_email') or (mp or {}).get('secure_office_email')
    candidates = []

    def _add(e):
        if e and e not in candidates:
            candidates.append(e)

    _add(current)
    for e in db.get_owned_emails(profile['id']):
        _add(e)
    _add(profile.get('calendar_email'))

    allow_create = bool(config and config.get('email_mode') == 'auto_create'
                        and config.get('cad_department_id'))

    if candidates:
        embed = discord.Embed(
            title="Adresse de notification",
            description=(f"Adresse actuelle : **{current}**\n\n" if current else "")
                        + "Choisis l'adresse qui recevra les notifications militaires :",
            color=0x4f46e5)
        await interaction.followup.send(
            embed=embed,
            view=NotifEmailSelectView(profile, candidates, current, allow_create,
                                      config, role_ids, None),
            ephemeral=True)
        return

    mode = (config or {}).get('email_mode', 'off')
    if mode in ('auto_create', 'support_link'):
        await followup_email_step(interaction, profile, config, role_ids, None)
        return
    await interaction.followup.send(
        "Tu n'as aucune adresse et la création n'est pas activée sur ce serveur "
        "(un admin doit activer `email_mode:Création auto`).", ephemeral=True)


class MilitaryCardView(discord.ui.View):
    """Boutons d'action sous la fiche militaire."""
    def __init__(self, profile, config=None, role_ids=None):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.profile = profile
        self.config = config
        self.role_ids = role_ids or set()

    @discord.ui.button(label="Changer l'email", style=discord.ButtonStyle.secondary)
    async def change_email(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await followup_notif_email(interaction, self.profile, self.config, self.role_ids)

    @discord.ui.button(label="Re-sync grade", style=discord.ButtonStyle.secondary)
    async def resync(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        if interaction.guild and (self.config or {}).get('mode') != 'federal':
            role_ids = {str(r.id) for r in getattr(interaction.user, 'roles', [])}
            rank, unit = db.resolve_rank_from_roles(str(interaction.guild_id), role_ids)
            if rank:
                mirror = (self.config or {}).get('mirror_to_profile', True)
                db.sync_military_rank(self.profile['id'], rank['id'],
                                      unit['id'] if unit else None, mirror,
                                      rank.get('name', ''), unit.get('name', '') if unit else '')
            self.role_ids = role_ids
        await send_military_card(interaction, self.profile, self.config, self.role_ids)


# --- Federal : changement d'email de l'agent MDT ---

async def followup_federal_email(interaction: discord.Interaction, profile: dict,
                                 config: dict, role_ids: set):
    dept_id = (config or {}).get('cad_department_id')
    agent = db.get_cad_agent(profile['id'], dept_id) if dept_id else None
    if not agent:
        await interaction.followup.send(
            "Aucun agent MDT trouvé — fais `/register` d'abord.", ephemeral=True)
        return
    dept = db.get_cad_department(dept_id)
    accounts = db.get_owned_mail_accounts(profile['id'])
    current_mail = db.get_mail_account_by_id(agent.get('mail_account_id'))
    current_email = current_mail.get('email') if current_mail else None
    can_create = bool(dept and dept.get('email_domain'))

    if not accounts and not can_create:
        await interaction.followup.send(
            "Aucune adresse disponible et le département n'a pas de domaine email configuré.",
            ephemeral=True)
        return

    embed = discord.Embed(
        title="Email de l'agent",
        description=(f"Adresse actuelle : **{current_email}**\n\n" if current_email else "")
                    + "Choisis l'adresse qui reçoit le courrier de l'agent :",
        color=0x4f46e5)
    await interaction.followup.send(
        embed=embed,
        view=FederalEmailSelectView(profile, config, role_ids, agent, dept, accounts, current_email),
        ephemeral=True)


class FederalEmailSelect(discord.ui.Select):
    def __init__(self, profile, config, role_ids, agent, dept, accounts, current_email):
        self.profile = profile
        self.config = config
        self.role_ids = role_ids
        self.agent = agent
        self.dept = dept
        self.email_to_id = {a['email']: a['id'] for a in accounts}
        options = []
        for a in accounts[:24]:
            options.append(discord.SelectOption(
                label=a['email'][:100], value=a['email'],
                default=bool(current_email and a['email'] == current_email)))
        if dept and dept.get('email_domain'):
            options.append(discord.SelectOption(
                label="Créer une nouvelle adresse", value=CREATE_SENTINEL))
        super().__init__(placeholder="Email de l'agent…", options=options,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        val = self.values[0]
        if val == CREATE_SENTINEL:
            parts = (self.agent.get('full_name') or '').split(' ', 1)
            prenom = parts[0] if parts else ''
            nom = parts[1] if len(parts) > 1 else ''
            email = db.unique_email(
                self.dept.get('email_format'), self.dept.get('email_domain'),
                prenom, nom, self.agent.get('badge_number') or '', self.agent.get('callsign') or '')
            db.create_mail_account_and_link(email, self.profile['id'], self.agent['id'], None)
        else:
            acc_id = self.email_to_id.get(val)
            if acc_id:
                db.set_agent_mail_account(self.agent['id'], acc_id)
        await send_military_card(interaction, self.profile, self.config, self.role_ids)


class FederalEmailSelectView(discord.ui.View):
    def __init__(self, profile, config, role_ids, agent, dept, accounts, current_email):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(FederalEmailSelect(profile, config, role_ids, agent, dept, accounts, current_email))


# ---------------------------------------------------------------------------
# Étape 1 — bouton de connexion OAuth
# ---------------------------------------------------------------------------

class LoginView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(discord.ui.Button(
            label="Se connecter à Secure Office",
            style=discord.ButtonStyle.link,
            url=LOGIN_URL,
        ))


# ---------------------------------------------------------------------------
# Étape 4 — bouton lien support
# ---------------------------------------------------------------------------

class SupportLinkView(discord.ui.View):
    def __init__(self, support_url: str):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(discord.ui.Button(
            label="Demander une adresse",
            style=discord.ButtonStyle.link,
            url=support_url,
        ))


# ---------------------------------------------------------------------------
# Étape 4 — email step (réutilisé par la confirmation et le menu)
# ---------------------------------------------------------------------------

async def followup_email_step(interaction: discord.Interaction, profile: dict,
                              config: dict, role_ids: set, rank_label: str,
                              is_register: bool = False):
    """
    Suite après la sync du grade. L'interaction est DÉJÀ déférée (followup dispo).
    - Si la personne possède déjà des adresses -> sélecteur (choix + enregistrement).
    - Sinon -> selon le mode email (off / support_link / auto_create).
    is_register : True si on est en fin d'un enregistrement frais (-> recap mail+DM).
    """
    mode = (config or {}).get('email_mode', 'off')

    # Déjà des adresses ? -> laisser choisir laquelle reçoit les notifs (et l'enregistrer)
    owned = db.get_owned_emails(profile['id'])
    if owned:
        mp = db.get_military_profile(profile['id'])
        current = (mp or {}).get('contact_email') or (mp or {}).get('secure_office_email')
        candidates = []

        def _add(e):
            if e and e not in candidates:
                candidates.append(e)

        _add(current)
        for e in owned:
            _add(e)
        _add((profile or {}).get('calendar_email'))

        allow_create = bool(mode == 'auto_create' and (config or {}).get('cad_department_id'))
        intro = f"Grade : **{rank_label}**\n\n" if rank_label else ""
        embed = discord.Embed(
            title="Adresse de notification",
            description=intro + "Choisis l'adresse qui recevra tes notifications militaires "
                                "(promotions, etc.) :",
            color=0x4f46e5)
        await interaction.followup.send(
            embed=embed,
            view=NotifEmailSelectView(profile, candidates, current, allow_create,
                                      config, role_ids, rank_label, is_register),
            ephemeral=True)
        return

    if mode == 'off':
        await send_military_card(interaction, profile, config, role_ids, notify=is_register)
        return

    if mode == 'support_link':
        url = (config or {}).get('support_url')
        if not url:
            await interaction.followup.send(
                embed=build_summary_embed(profile, extra_note="Demande d'adresse non configurée (voir admin)."),
                ephemeral=True)
        else:
            await interaction.followup.send(
                embed=build_summary_embed(profile, extra_note="Tu n'as pas encore d'adresse — fais une demande :"),
                view=SupportLinkView(url), ephemeral=True)
        if is_register:
            await send_registration_recap(interaction.user, profile, config)
        return

    if mode == 'auto_create':
        dept_id = (config or {}).get('cad_department_id')
        if not dept_id:
            await interaction.followup.send(
                embed=success_embed(rank_label, email_note="Département MDT non lié à ce serveur (voir admin)."),
                ephemeral=True)
            return
        dept = db.get_cad_department(dept_id)
        if not dept:
            await interaction.followup.send(
                embed=success_embed(rank_label, email_note="Département MDT introuvable (voir admin)."),
                ephemeral=True)
            return
        proposed_badge = db.next_badge(dept_id) or ""
        embed = discord.Embed(
            title="Création de ton agent + email",
            description=(f"Département **{dept.get('name')}** — pour générer ton adresse "
                         f"`{dept.get('email_domain') or '...'}`, renseigne ton identité."),
            color=0x4f46e5,
        )
        await interaction.followup.send(
            embed=embed,
            view=AgentInfoButtonView(profile, config, dept, proposed_badge, role_ids,
                                     rank_label, is_register),
            ephemeral=True)
        return

    # mode inconnu : on termine proprement
    await interaction.followup.send(embed=success_embed(rank_label), ephemeral=True)


# ---------------------------------------------------------------------------
# Étapes 2-3 — confirmation du grade auto-détecté
# ---------------------------------------------------------------------------

class ConfirmRankView(discord.ui.View):
    def __init__(self, profile: dict, config: dict, rank: dict, unit: dict, role_ids: set):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.profile = profile
        self.config = config
        self.rank = rank
        self.unit = unit
        self.role_ids = role_ids

    @discord.ui.button(label="Confirmer", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        await _sync_and_continue(interaction, self.profile, self.config,
                                 self.rank, self.unit, self.role_ids)
        self.stop()

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Enregistrement annulé.", ephemeral=True)
        self.stop()


# ---------------------------------------------------------------------------
# Étapes 2-3 — fallback : menu déroulant des grades
# ---------------------------------------------------------------------------

class RankSelect(discord.ui.Select):
    def __init__(self, profile: dict, config: dict, ranks: list, role_ids: set):
        self.profile = profile
        self.config = config
        self.ranks_by_id = {r['id']: r for r in ranks}
        self.role_ids = role_ids
        options = [
            discord.SelectOption(label=r['name'][:100], value=r['id'])
            for r in ranks[:25]
        ]
        super().__init__(placeholder="Choisis ton grade…", options=options, min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        rank = self.ranks_by_id.get(self.values[0])
        await _sync_and_continue(interaction, self.profile, self.config, rank, None, self.role_ids)


class RankSelectView(discord.ui.View):
    def __init__(self, profile: dict, config: dict, ranks: list, role_ids: set):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(RankSelect(profile, config, ranks, role_ids))


async def _sync_and_continue(interaction: discord.Interaction, profile: dict, config: dict,
                             rank: dict, unit: dict, role_ids: set):
    """Sync du grade dans military_profiles puis étape email. (interaction déférée)"""
    mirror = (config or {}).get('mirror_to_profile', True)
    ok = db.sync_military_rank(
        profile['id'], rank['id'], unit['id'] if unit else None,
        mirror, rank.get('name', ''), unit.get('name', '') if unit else '')
    if not ok:
        await interaction.followup.send("Erreur lors de la synchronisation du grade.", ephemeral=True)
        return
    # Enregistrement frais -> is_register=True : le récap final enverra le mail + DM.
    await followup_email_step(interaction, profile, config, role_ids,
                              _rank_label(rank, unit), is_register=True)


# ---------------------------------------------------------------------------
# Étape 4 (auto_create) — bouton ouvrant le modal d'identité
# ---------------------------------------------------------------------------

class AgentInfoButtonView(discord.ui.View):
    def __init__(self, profile, config, dept, proposed_badge, role_ids, rank_label,
                 is_register=False):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.profile = profile
        self.config = config
        self.dept = dept
        self.proposed_badge = proposed_badge
        self.role_ids = role_ids
        self.rank_label = rank_label
        self.is_register = is_register

    @discord.ui.button(label="Renseigner mes infos", style=discord.ButtonStyle.primary)
    async def fill(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AgentModal(
            self.profile, self.config, self.dept, self.proposed_badge,
            self.role_ids, self.rank_label, self.is_register))
        self.stop()


class AgentModal(discord.ui.Modal, title="Création de l'agent"):
    def __init__(self, profile, config, dept, proposed_badge, role_ids, rank_label,
                 is_register=False):
        super().__init__()
        self.profile = profile
        self.config = config
        self.dept = dept
        self.role_ids = role_ids
        self.rank_label = rank_label
        self.is_register = is_register

        self.prenom = discord.ui.TextInput(label="Prénom", required=True, max_length=50)
        self.nom = discord.ui.TextInput(label="Nom", required=True, max_length=50)
        self.badge = discord.ui.TextInput(
            label="Numéro de badge (6 chiffres)",
            default=proposed_badge, required=True, min_length=6, max_length=6)
        self.add_item(self.prenom)
        self.add_item(self.nom)
        self.add_item(self.badge)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        badge = self.badge.value.strip()
        dept_id = self.dept['id']

        if not is_valid_badge(badge):
            await interaction.followup.send("Le badge doit faire exactement 6 chiffres.", ephemeral=True)
            return
        if db.badge_taken(dept_id, badge):
            await interaction.followup.send(
                f"Le badge {badge} est déjà pris dans ce département. Relance et choisis-en un autre.",
                ephemeral=True)
            return

        full_name = f"{self.prenom.value.strip()} {self.nom.value.strip()}".strip()
        grade_id = db.match_cad_grade_by_roles(dept_id, self.role_ids)

        agent = db.create_cad_agent(self.profile['id'], dept_id, full_name, badge, grade_id)
        if not agent:
            await interaction.followup.send("Impossible de créer l'agent MDT.", ephemeral=True)
            return

        # En federal : créer/relier aussi la fiche civile (cad_external_persons) pour
        # que l'agent soit synchronisé vers l'état civil/ERIN (dédup par recherche).
        if (self.config or {}).get('mode') == 'federal':
            db.ensure_cad_person(self.prenom.value, self.nom.value)

        proposed_email = db.unique_email(
            self.dept.get('email_format'), self.dept.get('email_domain'),
            self.prenom.value, self.nom.value, badge, agent.get('callsign') or "")

        embed = discord.Embed(
            title="Adresse proposée",
            description=f"Agent **{full_name}** créé (badge {badge}).\nAdresse proposée :",
            color=0x4f46e5,
        )
        embed.add_field(name="Email", value=f"`{proposed_email}`", inline=False)
        await interaction.followup.send(
            embed=embed,
            view=ConfirmEmailView(self.profile, agent, proposed_email, self.rank_label,
                                  self.config, self.role_ids, self.is_register),
            ephemeral=True)


class ConfirmEmailView(discord.ui.View):
    def __init__(self, profile, agent, email, rank_label, config=None, role_ids=None,
                 is_register=False):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.profile = profile
        self.agent = agent
        self.email = email
        self.rank_label = rank_label
        self.config = config
        self.role_ids = role_ids or set()
        self.is_register = is_register

    @discord.ui.button(label="Confirmer l'adresse", style=discord.ButtonStyle.success)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        # En federal : on ne touche pas military_profiles, on lie seulement l'agent MDT.
        mil_pid = None if (self.config or {}).get('mode') == 'federal' else self.profile['id']
        account = db.create_mail_account_and_link(
            self.email, self.profile['id'], self.agent['id'], mil_pid)
        if not account:
            await interaction.followup.send("Erreur lors de la création de l'adresse.", ephemeral=True)
            return
        await send_military_card(interaction, self.profile, self.config, self.role_ids,
                                 notify=self.is_register)
        self.stop()

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            "Adresse non créée. L'agent a été enregistré, tu peux relancer plus tard.", ephemeral=True)
        if self.is_register:
            await send_registration_recap(interaction.user, self.profile, self.config)
        self.stop()


# ---------------------------------------------------------------------------
# /notif_email — choisir l'adresse qui reçoit les notifs militaires
# ---------------------------------------------------------------------------

CREATE_SENTINEL = "__create__"


class NotifEmailSelect(discord.ui.Select):
    def __init__(self, profile, emails, current, allow_create, config, role_ids, rank_label,
                 is_register=False):
        self.profile = profile
        self.config = config
        self.role_ids = role_ids
        self.rank_label = rank_label
        self.is_register = is_register
        options = []
        for e in emails[:24]:
            options.append(discord.SelectOption(
                label=e[:100], value=e,
                description="actuelle" if (current and e == current) else None,
                default=bool(current and e == current)))
        if allow_create:
            options.append(discord.SelectOption(
                label="Créer une nouvelle adresse", value=CREATE_SENTINEL))
        super().__init__(placeholder="Adresse de notification…", options=options,
                         min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        await interaction.response.defer(ephemeral=True)

        if val == CREATE_SENTINEL:
            dept_id = (self.config or {}).get('cad_department_id')
            dept = db.get_cad_department(dept_id) if dept_id else None
            if not dept:
                await interaction.followup.send(
                    "Création indisponible : département MDT non lié (voir admin).", ephemeral=True)
                return
            proposed = db.next_badge(dept_id) or ""
            embed = discord.Embed(
                title="Création d'une adresse",
                description=f"Département **{dept.get('name')}** — renseigne ton identité.",
                color=0x4f46e5)
            await interaction.followup.send(
                embed=embed,
                view=AgentInfoButtonView(self.profile, self.config, dept, proposed,
                                         self.role_ids, self.rank_label, self.is_register),
                ephemeral=True)
            return

        ok = db.set_notification_email(self.profile['id'], val)
        if not ok:
            await interaction.followup.send("Erreur lors de l'enregistrement.", ephemeral=True)
            return
        await send_military_card(interaction, self.profile, self.config, self.role_ids,
                                 notify=self.is_register)


class NotifEmailSelectView(discord.ui.View):
    def __init__(self, profile, emails, current, allow_create, config, role_ids, rank_label,
                 is_register=False):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(NotifEmailSelect(profile, emails, current, allow_create,
                                       config, role_ids, rank_label, is_register))


# ===========================================================================
# v2 — Entrée du wizard (partagée slash + bouton panel), étape CAD, panel
# ===========================================================================

async def start_register(interaction: discord.Interaction):
    """Point d'entrée du wizard /register, réutilisé par le slash ET le bouton panel."""
    if not interaction.guild:
        if not interaction.response.is_done():
            await interaction.response.send_message(
                "Cette commande doit être utilisée dans un serveur.", ephemeral=True)
        return

    if not interaction.response.is_done():
        await interaction.response.defer(ephemeral=True)

    guild_id = str(interaction.guild_id)

    # Étape 0 — garde-fou serveur
    server = db.get_server(guild_id)
    if not server or server.get('status') != 'active':
        await interaction.followup.send(
            "Ce serveur n'est pas enregistré/actif. Un admin doit faire `/register_server`.",
            ephemeral=True)
        return

    # Étape 1 (OBLIGATOIRE) — compte Secure Office. On NE crée plus de compte
    # synthétique ici : la personne doit s'être connectée au moins une fois sur le
    # web (ça crée son auth.users + profiles via handle_new_user). On vérifie le
    # profil ET qu'un VRAI compte web existe (has_web_login) — un profil hérité du
    # vieux flux bot (@bot.dod.local) ne suffit pas. Sinon -> on renvoie au login.
    profile = db.get_profile_by_discord(interaction.user.id)
    if not profile or not db.has_web_login(interaction.user.id):
        embed = discord.Embed(
            title="Étape 1 — Connexion requise",
            description=(
                "Avant de t'enregistrer, **connecte-toi une première fois** à Secure Office "
                "avec ton compte **Discord**. Ça crée ton compte sécurisé (étape obligatoire).\n\n"
                "1⃣ Clique sur **Se connecter à Secure Office** ci-dessous\n"
                "2⃣ Connecte-toi avec **Discord** (autorise l'accès)\n"
                "3⃣ Reviens ici et relance **/register**"
            ),
            color=0xf59e0b)
        await interaction.followup.send(embed=embed, view=LoginView(), ephemeral=True)
        return

    config = db.get_config(guild_id)
    role_ids = {str(r.id) for r in getattr(interaction.user, 'roles', [])}

    # Mode agence fédérale -> flux MDT seul (pas d'organigramme militaire)
    if (config or {}).get('mode') == 'federal':
        await start_federal(interaction, profile, config, role_ids)
        return

    # Mode état civil -> fiche civile + email secureoffice.gov
    if (config or {}).get('mode') == 'civil':
        await start_civil(interaction, profile)
        return

    # ----- Mode forces armées (organigramme militaire) -----
    # Étape 2 — identité + CAD (si pas encore liée)
    mp = db.get_military_profile(profile['id'])
    if not (mp or {}).get('cad_person_id'):
        embed = discord.Embed(
            title="Ton identité",
            description="Pour t'ajouter à l'organigramme, renseigne ton **nom et prénom** "
                        "(on cherche d'abord une fiche existante dans le CAD).",
            color=0x4f46e5)
        await interaction.followup.send(
            embed=embed, view=IdentityButtonView(profile, config, role_ids), ephemeral=True)
        return

    # Déjà enregistré (identité liée) -> re-sync silencieux du grade + fiche militaire.
    # On ne synchronise QUE si un rôle mappé est trouvé (pas de rétrogradation sur re-run manuel).
    rank, unit = db.resolve_rank_from_roles(guild_id, role_ids)
    if rank:
        mirror = (config or {}).get('mirror_to_profile', True)
        db.sync_military_rank(profile['id'], rank['id'], unit['id'] if unit else None,
                              mirror, rank.get('name', ''), unit.get('name', '') if unit else '')
    await send_military_card(interaction, profile, config, role_ids)


async def continue_to_grade(interaction: discord.Interaction, profile: dict,
                            config: dict, role_ids: set):
    """Étapes 2-3 (grade) — interaction DÉJÀ déférée."""
    guild_id = str(interaction.guild_id)
    rank, unit = db.resolve_rank_from_roles(guild_id, role_ids)

    if rank:
        embed = discord.Embed(
            title="Grade détecté",
            description=f"D'après ton rôle Discord : **{_rank_label(rank, unit)}**.\nConfirmes-tu ?",
            color=0x4f46e5)
        await interaction.followup.send(
            embed=embed, view=ConfirmRankView(profile, config, rank, unit, role_ids), ephemeral=True)
        return

    branch_id = config.get('branch_id') if config else None
    ranks = db.get_branch_ranks(branch_id) if branch_id else []
    if not ranks:
        await interaction.followup.send(
            "Aucun grade détecté depuis tes rôles, et aucune branche n'est configurée "
            "pour ce serveur (`/register_config`).", ephemeral=True)
        return
    embed = discord.Embed(
        title="Choix du grade",
        description="Aucun rôle mappé détecté. Choisis ton grade manuellement :",
        color=0x4f46e5)
    await interaction.followup.send(
        embed=embed, view=RankSelectView(profile, config, ranks, role_ids), ephemeral=True)


async def start_federal(interaction: discord.Interaction, profile: dict,
                        config: dict, role_ids: set):
    """Mode agence fédérale : MDT seul (agent cad_profiles + email), pas d'organigramme."""
    dept_id = (config or {}).get('cad_department_id')
    dept = db.get_cad_department(dept_id) if dept_id else None
    if not dept:
        await interaction.followup.send(
            "Serveur en mode **agence fédérale** mais aucun département MDT lié. "
            "Un admin doit faire `/register_config department:<agence>`.", ephemeral=True)
        return

    agent = db.get_cad_agent(profile['id'], dept_id)
    if agent:
        # Déjà enregistré -> fiche MDT directe
        await send_military_card(interaction, profile, config, role_ids)
        return

    proposed_badge = db.next_badge(dept_id) or ""
    embed = discord.Embed(
        title="Création de ton agent",
        description=f"Agence **{dept.get('name')}** — renseigne ton identité pour créer ton dossier.",
        color=0x4f46e5)
    await interaction.followup.send(
        embed=embed,
        view=AgentInfoButtonView(profile, config, dept, proposed_badge, role_ids, None,
                                 is_register=True),
        ephemeral=True)


# --- Étape identité : bouton -> modal -> recherche CAD -> lier/créer ---

class IdentityButtonView(discord.ui.View):
    def __init__(self, profile, config, role_ids):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.profile = profile
        self.config = config
        self.role_ids = role_ids

    @discord.ui.button(label="Renseigner mon identité", style=discord.ButtonStyle.primary)
    async def fill(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(IdentityModal(self.profile, self.config, self.role_ids))
        self.stop()


class IdentityModal(discord.ui.Modal, title="Identité"):
    def __init__(self, profile, config, role_ids):
        super().__init__()
        self.profile = profile
        self.config = config
        self.role_ids = role_ids
        self.prenom = discord.ui.TextInput(label="Prénom", required=True, max_length=50)
        self.nom = discord.ui.TextInput(label="Nom", required=True, max_length=50)
        self.add_item(self.prenom)
        self.add_item(self.nom)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prenom = (self.prenom.value or "").strip()
        nom = (self.nom.value or "").strip()
        if not prenom or not nom:
            await interaction.followup.send(
                "Prénom **et** nom sont obligatoires (pas d'espaces seuls). Réessaie :",
                view=IdentityButtonView(self.profile, self.config, self.role_ids),
                ephemeral=True)
            return
        results = db.cad_person_search(f"{prenom} {nom}", 5)

        if results:
            embed = discord.Embed(
                title="Fiches CAD trouvées",
                description="Est-ce toi ? Sélectionne ta fiche, ou crée-en une nouvelle.",
                color=0x4f46e5)
            await interaction.followup.send(
                embed=embed,
                view=CadMatchSelectView(self.profile, self.config, self.role_ids, results, prenom, nom),
                ephemeral=True)
            return

        # Aucun résultat -> créer la fiche et continuer
        person = db.create_cad_person(prenom, nom)
        if person:
            db.set_cad_person_id(self.profile['id'], person['id'])
        await continue_to_grade(interaction, self.profile, self.config, self.role_ids)


CAD_NEW_SENTINEL = "__cad_new__"


class CadMatchSelect(discord.ui.Select):
    def __init__(self, profile, config, role_ids, results, prenom, nom):
        self.profile = profile
        self.config = config
        self.role_ids = role_ids
        self.prenom = prenom
        self.nom = nom
        options = []
        for r in results[:24]:
            dob = r.get('date_of_birth')
            name = f"{r.get('first_name','')} {r.get('last_name','')}".strip()
            options.append(discord.SelectOption(
                label=(name[:100] if name else "(fiche sans nom)"),
                value=str(r['id']),
                description=(f"né(e) {dob}" if dob else None)))
        options.append(discord.SelectOption(
            label=f"Créer une nouvelle fiche ({prenom} {nom})"[:100], value=CAD_NEW_SENTINEL))
        super().__init__(placeholder="Sélectionne ta fiche…", options=options, min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        val = self.values[0]
        if val == CAD_NEW_SENTINEL:
            person = db.create_cad_person(self.prenom, self.nom)
            cad_id = person['id'] if person else None
        else:
            cad_id = val
        if cad_id:
            db.set_cad_person_id(self.profile['id'], cad_id)
        await continue_to_grade(interaction, self.profile, self.config, self.role_ids)


class CadMatchSelectView(discord.ui.View):
    def __init__(self, profile, config, role_ids, results, prenom, nom):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(CadMatchSelect(profile, config, role_ids, results, prenom, nom))


# --- Panel d'enregistrement (bouton persistant) ---

class RegisterPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(
            label="S'enregistrer", style=discord.ButtonStyle.primary,
            custom_id="mil_register_start"))


# --- Confirmation générique (commandes de masse) ---

class ConfirmActionView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=60)
        self.author_id = author_id
        self.value = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.author_id

    @discord.ui.button(label="Confirmer", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = True
        await interaction.response.edit_message(content="En cours…", embed=None, view=None)
        self.stop()

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.value = False
        await interaction.response.edit_message(content="Annulé.", embed=None, view=None)
        self.stop()


# ===========================================================================
# Panneau ÉTAT CIVIL (RP) — citoyen
# ===========================================================================

CIVIL_RP_WARNING = (
    "**SERVICE EXCLUSIVEMENT RP (jeu de rôle).** N'utilise **JAMAIS** tes vraies "
    "informations (vrai nom, vraie adresse…). Uniquement ton identité de **personnage**.")


def build_civil_card(profile: dict, extra_note: str = None) -> discord.Embed:
    person = db.get_my_civil_person(profile['id'])
    embed = discord.Embed(title="État civil", color=0x4f46e5)
    if person:
        name = f"{person.get('first_name', '')} {person.get('last_name', '')}".strip()
        embed.add_field(name="Identité", value=(name or "—"), inline=True)
        embed.add_field(name="Nationalité", value=(person.get('nationality') or "—"), inline=True)
        embed.add_field(name="Email", value=(person.get('contact_email') or ""), inline=False)
        erin = db.get_erin_status(person['id'])
        embed.add_field(name="Registre ERIN",
                        value=("synchronisé" if erin else "en attente (≤ 24 h)"), inline=False)
    else:
        embed.description = "Tu n'as pas encore de fiche d'état civil. Clique **S'enregistrer**."
    if extra_note:
        embed.add_field(name="", value=extra_note, inline=False)
    embed.add_field(name="​", value=CIVIL_RP_WARNING, inline=False)
    embed.set_footer(text="DoD Secure Office • État civil (RP)")
    return embed


async def send_civil_recap(user, profile: dict, email: str):
    if email:
        db.send_registration_mail(email, profile.get('full_name'))
    try:
        embed = build_civil_card(profile)
        embed.add_field(
            name="En attente de synchronisation",
            value="Tu es **enregistré sur le CAD**, en attente de passage au registre **ERIN** "
                  "(≤ 24 h). Tu recevras un **mail de confirmation** dès que ce sera finalisé.",
            inline=False)
        await user.send(embed=embed)
    except (discord.Forbidden, discord.HTTPException):
        pass


class CivilPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(
            label="S'enregistrer", style=discord.ButtonStyle.primary, 
            custom_id="civil_register"))
        self.add_item(discord.ui.Button(
            label="Lier ma fiche", style=discord.ButtonStyle.secondary, 
            custom_id="civil_link"))
        self.add_item(discord.ui.Button(
            label="Mon statut", style=discord.ButtonStyle.secondary, 
            custom_id="civil_status"))


class CivilStartView(discord.ui.View):
    @discord.ui.button(label="Renseigner mon identité", style=discord.ButtonStyle.primary)
    async def fill(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(CivilModal('register'))
        self.stop()


async def start_civil(interaction: discord.Interaction, profile: dict):
    """Flux état civil (mode serveur 'civil'). Interaction déjà déférée."""
    existing = db.get_my_civil_person(profile['id'])
    if existing:
        await interaction.followup.send(embed=build_civil_card(profile), ephemeral=True)
        return
    embed = discord.Embed(
        title="Enregistrement — État civil",
        description=CIVIL_RP_WARNING + "\n\nClique pour renseigner ton identité **de personnage**.",
        color=0x4f46e5)
    await interaction.followup.send(embed=embed, view=CivilStartView(), ephemeral=True)


async def handle_civil_button(interaction: discord.Interaction, custom_id: str):
    """Dispatch des boutons du /civil_panel (depuis on_interaction)."""
    if custom_id == "civil_register":
        await interaction.response.send_modal(CivilModal('register'))
    elif custom_id == "civil_link":
        await interaction.response.send_modal(CivilModal('link'))
    elif custom_id == "civil_status":
        await interaction.response.defer(ephemeral=True)
        profile = db.get_profile_by_discord(interaction.user.id)
        if not profile:
            await interaction.followup.send(
                "Tu n'as pas encore de fiche. Clique **S'enregistrer**.", ephemeral=True)
            return
        await interaction.followup.send(embed=build_civil_card(profile), ephemeral=True)


class CivilModal(discord.ui.Modal, title="État civil — identité RP"):
    def __init__(self, action='register'):
        super().__init__()
        self.action = action
        self.prenom = discord.ui.TextInput(label="Prénom (personnage RP)", required=True, max_length=50)
        self.nom = discord.ui.TextInput(label="Nom (personnage RP)", required=True, max_length=50)
        self.email_custom = discord.ui.TextInput(
            label="Email custom (optionnel)",
            placeholder="ex: secdef@dod.mil — laisse vide pour une adresse auto",
            required=False, max_length=120)
        self.add_item(self.prenom)
        self.add_item(self.nom)
        self.add_item(self.email_custom)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prenom = (self.prenom.value or '').strip()
        nom = (self.nom.value or '').strip()
        custom = (self.email_custom.value or '').strip().lower()
        if not prenom or not nom:
            await interaction.followup.send("Prénom et nom requis.", ephemeral=True)
            return

        profile = db.get_profile_by_discord(interaction.user.id)
        if not profile:
            full_name = interaction.user.global_name or interaction.user.name
            avatar = interaction.user.display_avatar.url if interaction.user.display_avatar else None
            profile = db.create_profile_for_discord(interaction.user.id, full_name, avatar)
            if not profile:
                await interaction.followup.send(
                    "Impossible de créer ton profil (clé service role requise).", ephemeral=True)
                return

        # Adresse custom : doit déjà être possédée/accessible par l'utilisateur
        custom_account = None
        if custom:
            custom_account = db.find_owned_or_accessible_account(profile['id'], custom)
            if not custom_account:
                await interaction.followup.send(
                    f"Tu n'as pas accès à l'adresse `{custom}` (tu dois déjà la posséder). "
                    "Laisse le champ vide pour une adresse automatique.", ephemeral=True)
                return

        if self.action == 'link':
            results = db.cad_person_search(f"{prenom} {nom}", 5)
            if not results:
                await interaction.followup.send(
                    "Aucune fiche trouvée à ce nom. Utilise **S'enregistrer** pour en créer une.",
                    ephemeral=True)
                return
            embed = discord.Embed(title="Fiches trouvées",
                                  description="Sélectionne ta fiche d'état civil :", color=0x4f46e5)
            await interaction.followup.send(
                embed=embed, view=CivilLinkSelectView(profile, results, custom_account),
                ephemeral=True)
            return

        # register
        if db.get_my_civil_person(profile['id']):
            await interaction.followup.send(
                embed=build_civil_card(profile, extra_note="Tu as déjà une fiche d'état civil."),
                ephemeral=True)
            return
        person = db.create_cad_person(prenom, nom)
        if not person:
            await interaction.followup.send("Impossible de créer la fiche.", ephemeral=True)
            return
        if custom_account:
            email = custom_account['email']
            db.link_account_to_civil_person(custom_account['id'], email, person['id'])
        else:
            email = db.civil_unique_email(prenom, nom)
            db.create_civil_account_and_link(email, profile['id'], person['id'])
        await interaction.followup.send(embed=build_civil_card(profile), ephemeral=True)
        await send_civil_recap(interaction.user, profile, email)


class CivilLinkSelect(discord.ui.Select):
    def __init__(self, profile, results, custom_account=None):
        self.profile = profile
        self.custom_account = custom_account
        options = []
        for r in results[:24]:
            name = f"{r.get('first_name', '')} {r.get('last_name', '')}".strip()
            dob = r.get('date_of_birth')
            options.append(discord.SelectOption(
                label=(name[:100] if name else "(sans nom)"), value=str(r['id']),
                description=(f"né(e) {dob}" if dob else None)))
        super().__init__(placeholder="Ta fiche…", options=options, min_values=1, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        person = db.get_cad_person(self.values[0])
        if not person:
            await interaction.followup.send("Fiche introuvable.", ephemeral=True)
            return
        if self.custom_account:
            # adresse custom déjà vérifiée comme possédée par l'utilisateur
            email = self.custom_account['email']
            db.link_account_to_civil_person(self.custom_account['id'], email, person['id'])
        else:
            email = person.get('contact_email') or db.civil_unique_email(
                person.get('first_name'), person.get('last_name'))
            if not person.get('linked_account_id'):
                db.create_civil_account_and_link(email, self.profile['id'], person['id'])
        await interaction.followup.send(embed=build_civil_card(self.profile), ephemeral=True)
        await send_civil_recap(interaction.user, self.profile, email)


class CivilLinkSelectView(discord.ui.View):
    def __init__(self, profile, results, custom_account=None):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.add_item(CivilLinkSelect(profile, results, custom_account))


# ===========================================================================
# Personnages secondaires (alts) — /create_person, /my_persons
# ===========================================================================

import re as _re

_DATE_RE = _re.compile(r'^\d{4}-\d{2}-\d{2}$')


def _valid_dob(value: str) -> str:
    """Renvoie une date ISO (YYYY-MM-DD) valide, ou '' si le format ne colle pas."""
    v = (value or '').strip()
    return v if _DATE_RE.match(v) else ''


def build_alt_list_embed(discord_id: str, quota: int) -> discord.Embed:
    """Liste des personnages secondaires du joueur (/my_persons)."""
    persons = db.get_alt_persons(discord_id)
    embed = discord.Embed(
        title="Mes personnages secondaires",
        description=f"**{len(persons)}/{quota}** créé(s).",
        color=0x4f46e5)
    if not persons:
        embed.description += "\n\nAucun pour l'instant. Utilise **/create_person**."
    for p in persons[:24]:
        name = f"{p.get('first_name', '')} {p.get('last_name', '')}".strip() or "(sans nom)"
        erin = db.get_erin_status(p['id'])
        val = p.get('contact_email') or "—"
        val += "  ·  " + ("ERIN" if erin else "ERIN (≤ 24 h)")
        embed.add_field(name=f"{name}", value=val, inline=False)
    embed.add_field(name="​", value=CIVIL_RP_WARNING, inline=False)
    embed.set_footer(text="DoD Secure Office • État civil (RP)")
    return embed


class AltPersonStartView(discord.ui.View):
    def __init__(self, quota: int):
        super().__init__(timeout=WIZARD_TIMEOUT)
        self.quota = quota

    @discord.ui.button(label="Renseigner l'identité", style=discord.ButtonStyle.primary)
    async def fill(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AltPersonModal(self.quota))
        self.stop()


async def start_create_person(interaction: discord.Interaction, profile: dict, config: dict):
    """Flux /create_person. Interaction déjà déférée (ephemeral).
    Gate : feature activée + quota non atteint. Le membre est déjà inscrit."""
    if not (config or {}).get('alt_persons_enabled'):
        await interaction.followup.send(
            "La création de personnages secondaires n'est pas activée sur ce serveur.",
            ephemeral=True)
        return
    quota = int((config or {}).get('alt_persons_quota') or 3)
    used = db.count_alt_persons(interaction.user.id)
    if used >= quota:
        await interaction.followup.send(
            f"Quota atteint : **{used}/{quota}** personnages secondaires. "
            "Vois-les avec `/my_persons`.", ephemeral=True)
        return
    embed = discord.Embed(
        title="Nouveau personnage secondaire",
        description=CIVIL_RP_WARNING + f"\n\nPersonnages : **{used}/{quota}**."
        "\n\nClique pour renseigner l'identité **du personnage**.",
        color=0x4f46e5)
    await interaction.followup.send(embed=embed, view=AltPersonStartView(quota), ephemeral=True)


class AltPersonModal(discord.ui.Modal, title="Personnage secondaire — identité RP"):
    def __init__(self, quota: int):
        super().__init__()
        self.quota = quota
        self.prenom = discord.ui.TextInput(label="Prénom (personnage RP)", required=True, max_length=50)
        self.nom = discord.ui.TextInput(label="Nom (personnage RP)", required=True, max_length=50)
        self.dob = discord.ui.TextInput(
            label="Date de naissance (optionnel)",
            placeholder="AAAA-MM-JJ", required=False, max_length=10)
        self.birthplace = discord.ui.TextInput(
            label="Lieu de naissance (optionnel)", required=False, max_length=100)
        self.nationality = discord.ui.TextInput(
            label="Nationalité (optionnel)",
            placeholder="défaut : Américaine", required=False, max_length=50)
        for item in (self.prenom, self.nom, self.dob, self.birthplace, self.nationality):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prenom = (self.prenom.value or '').strip()
        nom = (self.nom.value or '').strip()
        if not prenom or not nom:
            await interaction.followup.send("Prénom et nom requis.", ephemeral=True)
            return

        profile = db.get_profile_by_discord(interaction.user.id)
        if not profile:
            await interaction.followup.send(
                "Tu dois d'abord être inscrit. Fais `/register`.", ephemeral=True)
            return

        # Re-check quota (anti-race : le joueur a pu ouvrir plusieurs modals)
        used = db.count_alt_persons(interaction.user.id)
        if used >= self.quota:
            await interaction.followup.send(
                f"Quota atteint : **{used}/{self.quota}**.", ephemeral=True)
            return

        person = db.create_alt_person(
            prenom, nom, str(interaction.user.id),
            dob=_valid_dob(self.dob.value),
            birthplace=(self.birthplace.value or '').strip() or None,
            nationality=(self.nationality.value or '').strip() or None)
        if not person:
            await interaction.followup.send("Impossible de créer la fiche.", ephemeral=True)
            return

        # Mail civil secureoffice.gov + lien (owner = le joueur) -> sync ERIN par le cron
        email = db.civil_unique_email(prenom, nom)
        db.create_civil_account_and_link(email, profile['id'], person['id'])

        # Warning non-bloquant si un homonyme existe déjà au registre
        note = None
        homonyms = [r for r in db.cad_person_search(f"{prenom} {nom}", 5)
                    if str(r.get('id')) != str(person['id'])
                    and (r.get('first_name') or '').strip().lower() == prenom.lower()
                    and (r.get('last_name') or '').strip().lower() == nom.lower()]
        if homonyms:
            note = "Une autre fiche porte déjà ce nom au registre (autorisé)."

        embed = discord.Embed(
            title="Personnage secondaire créé",
            description=f"**{prenom} {nom}** — fiche d'état civil créée.",
            color=0x00FF00)
        embed.add_field(name="Email", value=email, inline=False)
        embed.add_field(name="Registre ERIN", value="en attente (≤ 24 h)", inline=False)
        if note:
            embed.add_field(name="", value=note, inline=False)
        embed.add_field(name="​", value=CIVIL_RP_WARNING, inline=False)
        await interaction.followup.send(embed=embed, ephemeral=True)

        # Mail de confirmation dans la boîte du perso (comme le flow civil)
        db.send_registration_mail(email, f"{prenom} {nom}")
