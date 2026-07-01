# Discord Register — Slash commands
# /register (wizard), /register_config, /map_rank, /map_rank_list, /map_rank_remove

import sys
import os
import re
import asyncio
from typing import Optional

import discord
from discord import app_commands

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from discord_register import database as db
from discord_register import views
from discord_register import presets


# ============================================================
# Gate staff — Discord (Gérer le serveur / Admin) OU clearance L5
# ============================================================

def is_staff(interaction: discord.Interaction) -> bool:
    perms = getattr(interaction.user, 'guild_permissions', None)
    if perms and (perms.administrator or perms.manage_guild):
        return True
    return db.get_clearance_by_discord(interaction.user.id) >= 5


async def _deny_if_not_staff(interaction: discord.Interaction) -> bool:
    """Renvoie True (et répond) si l'utilisateur n'est pas staff. À appeler après defer."""
    if is_staff(interaction):
        return False
    await interaction.followup.send(
        "Réservé au staff (permission **Gérer le serveur** ou clearance **L5**).",
        ephemeral=True)
    return True


# ============================================================
# /register — wizard utilisateur (délègue à views.start_register)
# ============================================================

@app_commands.command(name="register", description="S'enregistrer dans l'organigramme militaire")
async def register(interaction: discord.Interaction):
    await views.start_register(interaction)


# ============================================================
# /create_person — créer un personnage secondaire (état civil)
# ============================================================

@app_commands.command(name="create_person",
                      description="Créer un personnage secondaire (fiche d'état civil RP)")
async def create_person(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    profile = db.get_profile_by_discord(interaction.user.id)
    if not profile:
        await interaction.followup.send(
            "Tu dois d'abord être inscrit. Fais `/register`.", ephemeral=True)
        return
    config = db.get_config(str(interaction.guild_id))
    await views.start_create_person(interaction, profile, config)


# ============================================================
# /my_persons — lister ses personnages secondaires
# ============================================================

@app_commands.command(name="my_persons",
                      description="Voir mes personnages secondaires (état civil)")
async def my_persons(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    config = db.get_config(str(interaction.guild_id))
    quota = int((config or {}).get('alt_persons_quota') or 3)
    await interaction.followup.send(
        embed=views.build_alt_list_embed(interaction.user.id, quota), ephemeral=True)


# ============================================================
# /register_config — config du flow par serveur (admin)
# ============================================================

@app_commands.command(name="notif_email",
                      description="Choisir l'adresse qui reçoit les notifications militaires (promotions, etc.)")
async def notif_email(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)

    profile = db.get_profile_by_discord(interaction.user.id)
    if not profile:
        await interaction.followup.send(
            "Tu n'es pas encore enregistré. Fais `/register` d'abord.", ephemeral=True)
        return

    guild_id = str(interaction.guild_id) if interaction.guild else None
    config = db.get_config(guild_id) if guild_id else None
    role_ids = {str(r.id) for r in getattr(interaction.user, 'roles', [])}
    # Mode-aware (military -> military_profiles, federal -> mailbox de l'agent)
    await views.followup_notif_email(interaction, profile, config, role_ids)


@app_commands.command(name="register_config", description="Configurer /register pour ce serveur (admin)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(
    branch="Branche militaire (nom ou UUID)",
    mode="Type de serveur : forces armées (organigramme) ou agence fédérale (MDT seul)",
    department="Département MDT lié pour l'email (nom ou UUID)",
    email_mode="Comportement email à l'enregistrement",
    support_url="URL du site support (mode support_link)",
    mirror_to_profile="Recopier le grade/unité en texte dans le profil",
    alt_persons_enabled="Autoriser les membres à créer des personnages secondaires",
    alt_persons_quota="Nombre max de personnages secondaires par membre",
    clear="Retirer (vider) un champ de la config",
)
@app_commands.choices(
    mode=[
        app_commands.Choice(name="Forces armées (organigramme)", value="military"),
        app_commands.Choice(name="Agence fédérale (MDT seul)", value="federal"),
        app_commands.Choice(name="État civil (citoyen)", value="civil"),
    ],
    email_mode=[
        app_commands.Choice(name="Désactivé", value="off"),
        app_commands.Choice(name="Lien support", value="support_link"),
        app_commands.Choice(name="Création auto (MDT)", value="auto_create"),
    ],
    clear=[
        app_commands.Choice(name="Branche", value="branch_id"),
        app_commands.Choice(name="Département MDT", value="cad_department_id"),
        app_commands.Choice(name="URL support", value="support_url"),
    ])
async def register_config(interaction: discord.Interaction,
                          mode: Optional[app_commands.Choice[str]] = None,
                          branch: Optional[str] = None,
                          department: Optional[str] = None,
                          email_mode: Optional[app_commands.Choice[str]] = None,
                          support_url: Optional[str] = None,
                          mirror_to_profile: Optional[bool] = None,
                          alt_persons_enabled: Optional[bool] = None,
                          alt_persons_quota: Optional[int] = None,
                          clear: Optional[app_commands.Choice[str]] = None):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    guild_id = str(interaction.guild_id)

    server = db.get_server(guild_id)
    if not server:
        await interaction.followup.send(
            "Serveur non enregistré. Fais `/register_server` d'abord.", ephemeral=True)
        return

    fields = {}
    notes = []

    if mode is not None:
        fields['mode'] = mode.value
        notes.append(f"Mode serveur : **{mode.name}**")

    if branch is not None:
        b = db.find_branch(branch)
        if not b:
            await interaction.followup.send(f"Branche introuvable : `{branch}`.", ephemeral=True)
            return
        fields['branch_id'] = b['id']
        notes.append(f"Branche : **{b['name']}**")

    if department is not None:
        d = db.find_department(department)
        if not d:
            await interaction.followup.send(f"Département MDT introuvable : `{department}`.", ephemeral=True)
            return
        fields['cad_department_id'] = d['id']
        notes.append(f"Département MDT : **{d['name']}** (`{d.get('email_domain') or 'pas de domaine'}`)")

    if email_mode is not None:
        fields['email_mode'] = email_mode.value
        notes.append(f"Mode email : **{email_mode.value}**")

    if support_url is not None:
        fields['support_url'] = support_url
        notes.append("URL support mise à jour")

    if mirror_to_profile is not None:
        fields['mirror_to_profile'] = mirror_to_profile
        notes.append(f"Miroir profil : **{mirror_to_profile}**")

    if alt_persons_enabled is not None:
        fields['alt_persons_enabled'] = alt_persons_enabled
        notes.append(f"Personnages secondaires : **{'activés' if alt_persons_enabled else 'désactivés'}**")

    if alt_persons_quota is not None:
        if alt_persons_quota < 0:
            await interaction.followup.send("Le quota doit être ≥ 0.", ephemeral=True)
            return
        fields['alt_persons_quota'] = alt_persons_quota
        notes.append(f"Quota personnages secondaires : **{alt_persons_quota}**")

    if clear is not None:
        fields[clear.value] = None
        notes.append(f"Retiré : **{clear.name}**")

    if not fields:
        cfg = db.get_config(guild_id)
        if not cfg:
            await interaction.followup.send(
                "Aucune config pour ce serveur. Passe au moins un paramètre.", ephemeral=True)
            return
        embed = discord.Embed(title="Config /register actuelle", color=0x4f46e5)
        embed.add_field(name="mode", value=str(cfg.get('mode') or 'military'), inline=True)
        embed.add_field(name="branch_id", value=str(cfg.get('branch_id')), inline=False)
        embed.add_field(name="cad_department_id", value=str(cfg.get('cad_department_id')), inline=False)
        embed.add_field(name="email_mode", value=str(cfg.get('email_mode')), inline=True)
        embed.add_field(name="support_url", value=str(cfg.get('support_url')), inline=False)
        embed.add_field(name="mirror_to_profile", value=str(cfg.get('mirror_to_profile')), inline=True)
        embed.add_field(name="alt_persons_enabled", value=str(cfg.get('alt_persons_enabled')), inline=True)
        embed.add_field(name="alt_persons_quota", value=str(cfg.get('alt_persons_quota')), inline=True)
        await interaction.followup.send(embed=embed, ephemeral=True)
        return

    # Avertissement : mode federal sans département MDT lié (gère aussi le clear)
    existing = db.get_config(guild_id) or {}
    eff_mode = fields.get('mode') or existing.get('mode') or 'military'
    dept_set = fields['cad_department_id'] if 'cad_department_id' in fields else existing.get('cad_department_id')
    if eff_mode == 'federal' and not dept_set:
        notes.append("Mode **federal** sans département MDT lié — ajoute `department:<agence>`.")

    result = db.upsert_config(guild_id, fields)
    if not result:
        await interaction.followup.send("Échec de la mise à jour de la config.", ephemeral=True)
        return
    embed = discord.Embed(
        title="Config /register mise à jour",
        description="\n".join(f"• {n}" for n in notes),
        color=0x00FF00,
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


# ============================================================
# /map_rank — rôle Discord -> grade militaire (admin)
# ============================================================

@app_commands.command(name="map_rank", description="Lier un rôle Discord à un grade militaire (admin)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(
    role="Rôle Discord",
    grade="Grade militaire (nom ou UUID)",
    unit="Unité militaire (optionnel, nom ou UUID)",
    priority="Priorité si plusieurs rôles mappés (plus haut = prioritaire)",
)
async def map_rank(interaction: discord.Interaction,
                   role: discord.Role,
                   grade: str,
                   unit: Optional[str] = None,
                   priority: Optional[int] = 0):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    guild_id = str(interaction.guild_id)

    server = db.get_server(guild_id)
    if not server:
        await interaction.followup.send(
            "Serveur non enregistré. Fais `/register_server` d'abord.", ephemeral=True)
        return

    config = db.get_config(guild_id)
    branch_id = config.get('branch_id') if config else None

    rank = db.find_rank(grade, branch_id)
    if not rank:
        await interaction.followup.send(f"Grade introuvable : `{grade}`.", ephemeral=True)
        return

    unit_row = db.find_military_unit(unit, branch_id) if unit else None
    if unit and not unit_row:
        await interaction.followup.send(f"Unité introuvable : `{unit}`.", ephemeral=True)
        return

    result = db.upsert_rank_mapping(
        guild_id, str(role.id), rank['id'],
        unit_row['id'] if unit_row else None, priority or 0)
    if not result:
        await interaction.followup.send("Échec de l'enregistrement du mapping.", ephemeral=True)
        return

    desc = f"{role.mention} **{rank['name']}**"
    if unit_row:
        desc += f" · {unit_row['name']}"
    desc += f" (priorité {priority or 0})"
    embed = discord.Embed(title="Mapping enregistré", description=desc, color=0x00FF00)
    await interaction.followup.send(embed=embed, ephemeral=True)


# ============================================================
# /map_rank_list — lister les mappings (admin)
# ============================================================

@app_commands.command(name="map_rank_list", description="Lister les mappings rôlegrade du serveur (admin)")
@app_commands.default_permissions(manage_guild=True)
async def map_rank_list(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    guild_id = str(interaction.guild_id)

    mappings = db.get_rank_mappings(guild_id)
    if not mappings:
        await interaction.followup.send("Aucun mapping configuré sur ce serveur.", ephemeral=True)
        return

    embed = discord.Embed(title="Mappings rôle grade", color=0x4f46e5)
    for m in sorted(mappings, key=lambda x: x.get('priority', 0), reverse=True)[:25]:
        rank = db.get_rank(m['rank_id'])
        role = interaction.guild.get_role(int(m['discord_role_id'])) if m.get('discord_role_id') else None
        role_label = role.mention if role else f"`{m.get('discord_role_id')}`"
        embed.add_field(
            name=rank['name'] if rank else "Grade ?",
            value=f"{role_label} (priorité {m.get('priority', 0)})",
            inline=False)
    await interaction.followup.send(embed=embed, ephemeral=True)


# ============================================================
# /map_rank_remove — supprimer un mapping (admin)
# ============================================================

@app_commands.command(name="map_rank_remove", description="Supprimer le mapping d'un rôle (admin)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(role="Rôle Discord à délier")
async def map_rank_remove(interaction: discord.Interaction, role: discord.Role):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    guild_id = str(interaction.guild_id)

    ok = db.remove_rank_mapping(guild_id, str(role.id))
    if not ok:
        await interaction.followup.send("Échec de la suppression.", ephemeral=True)
        return
    await interaction.followup.send(f"Mapping supprimé pour {role.mention}.", ephemeral=True)


# ============================================================
# /register_panel — bouton d'enregistrement persistant (staff)
# ============================================================

@app_commands.command(name="register_panel", description="Poster le panneau d'enregistrement militaire (staff)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(salon="Salon où poster (défaut : salon courant)")
async def register_panel(interaction: discord.Interaction,
                         salon: Optional[discord.TextChannel] = None):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    channel = salon or interaction.channel
    embed = discord.Embed(
        title="Enregistrement — Organigramme militaire",
        description="Clique pour t'enregistrer : profil, identité (CAD), grade et email.",
        color=0x4f46e5)
    try:
        await channel.send(embed=embed, view=views.RegisterPanelView())
    except discord.Forbidden:
        await interaction.followup.send(f"Je ne peux pas écrire dans {channel.mention}.", ephemeral=True)
        return
    await interaction.followup.send(f"Panneau posté dans {channel.mention}.", ephemeral=True)


# ============================================================
# /civil_panel — panneau État civil (RP) (staff)
# ============================================================

@app_commands.command(name="civil_panel",
                      description="Poster le panneau État civil RP (s'enregistrer / lier / statut) (staff)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(salon="Salon où poster (défaut : salon courant)")
async def civil_panel(interaction: discord.Interaction,
                      salon: Optional[discord.TextChannel] = None):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    channel = salon or interaction.channel
    embed = discord.Embed(
        title="État civil — Secure Office",
        description=views.CIVIL_RP_WARNING +
        "\n\nUtilise les boutons pour **t'enregistrer**, **lier** ta fiche existante, "
        "ou voir ton **statut**.",
        color=0x4f46e5)
    try:
        await channel.send(embed=embed, view=views.CivilPanelView())
    except discord.Forbidden:
        await interaction.followup.send(f"Je ne peux pas écrire dans {channel.mention}.", ephemeral=True)
        return
    await interaction.followup.send(f"Panneau État civil posté dans {channel.mention}.", ephemeral=True)


# ============================================================
# /sync_all — DM les non-inscrits ayant un rôle mappé (staff)
# ============================================================

def _mapped_unregistered(interaction: discord.Interaction):
    """Retourne (targets, stats) — stats pour diagnostiquer un résultat vide.
    Mode-aware : military -> discord_rank_mappings ; federal -> cad_grades.discord_role_id."""
    guild_id = str(interaction.guild_id)
    members = list(interaction.guild.members)
    config = db.get_config(guild_id)
    mode = (config or {}).get('mode', 'military')
    mapped_role_ids = db.get_mapped_role_ids(config, guild_id)
    stats = {'members': len(members), 'mappings': len(mapped_role_ids),
             'with_role': 0, 'registered': 0, 'mode': mode}
    if not mapped_role_ids:
        return [], stats
    candidates = [m for m in members
                  if not m.bot and any(str(r.id) in mapped_role_ids for r in m.roles)]
    registered = db.get_profiles_by_discord_ids([m.id for m in candidates])
    stats['with_role'] = len(candidates)
    stats['registered'] = len(registered)
    return [m for m in candidates if str(m.id) not in registered], stats


@app_commands.command(name="sync_all", description="Contacter en DM les membres à enregistrer (staff)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(dry_run="Afficher la liste sans envoyer (défaut : oui)")
async def sync_all(interaction: discord.Interaction, dry_run: Optional[bool] = True):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    if not interaction.guild.chunked:
        try:
            await interaction.guild.chunk()
        except Exception:
            pass

    targets, stats = _mapped_unregistered(interaction)
    if not targets:
        hint = ""
        map_cmd = "/map_mdt_grade" if stats.get('mode') == 'federal' else "/map_rank"
        if stats['mappings'] == 0:
            hint = f"\n**0 rôle mappé sur CE serveur** (mode **{stats.get('mode')}**) : fais `{map_cmd}` ici."
        elif stats['with_role'] == 0:
            hint = "\nPersonne ne porte un rôle mappé. Vérifie `/map_rank_list` et les rôles des membres."
        elif stats['registered'] >= stats['with_role']:
            hint = "\nTous ceux qui ont un rôle mappé sont **déjà inscrits**."
        if stats['members'] <= 2:
            hint += "\nCache membres quasi vide — le **Server Members Intent** est-il bien activé ?"
        await interaction.followup.send(
            "Aucun membre à contacter.\n"
            f"• Membres (cache) : **{stats['members']}**\n"
            f"• Rôles mappés (ce serveur) : **{stats['mappings']}**\n"
            f"• Membres avec un rôle mappé : **{stats['with_role']}**\n"
            f"• Déjà inscrits : **{stats['registered']}**" + hint,
            ephemeral=True)
        return

    preview = ", ".join(m.display_name for m in targets[:20])
    if len(targets) > 20:
        preview += f" … (+{len(targets) - 20})"

    if dry_run:
        await interaction.followup.send(
            f"**{len(targets)}** membre(s) seraient contactés :\n{preview}\n\n"
            "Relance avec `dry_run:false` pour envoyer.", ephemeral=True)
        return

    view = views.ConfirmActionView(interaction.user.id)
    await interaction.followup.send(
        f"Envoyer un DM à **{len(targets)}** membre(s) ?\n{preview}", view=view, ephemeral=True)
    await view.wait()
    if not view.value:
        return

    dm_embed = discord.Embed(
        title="Enregistrement militaire requis",
        description=(f"Bonjour ! Sur **{interaction.guild.name}**, merci de t'enregistrer dans "
                     "l'organigramme avec la commande **/register** (ou le bouton du panneau)."),
        color=0x4f46e5)
    sent = failed = 0
    for m in targets:
        try:
            await m.send(embed=dm_embed)
            sent += 1
        except (discord.Forbidden, discord.HTTPException):
            failed += 1
        await asyncio.sleep(1)
    await interaction.followup.send(
        f"Terminé : **{sent}** envoyés, **{failed}** échecs (DM fermés).", ephemeral=True)


# ============================================================
# /resync_all — réconcilier grade<->rôles pour tous (staff)
# ============================================================

@app_commands.command(name="resync_all", description="Resynchroniser les grades de tous les inscrits (staff)")
@app_commands.default_permissions(manage_guild=True)
async def resync_all(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    if not interaction.guild.chunked:
        try:
            await interaction.guild.chunk()
        except Exception:
            pass
    guild_id = str(interaction.guild_id)
    config = db.get_config(guild_id)
    mode = (config or {}).get('mode', 'military')
    mapped_role_ids = db.get_mapped_role_ids(config, guild_id)

    candidates = [m for m in interaction.guild.members
                  if not m.bot and any(str(r.id) in mapped_role_ids for r in m.roles)]
    profiles = db.get_profiles_by_discord_ids([m.id for m in candidates])
    if not profiles:
        await interaction.followup.send(
            "Aucun membre inscrit avec un rôle mappé.", ephemeral=True)
        return

    view = views.ConfirmActionView(interaction.user.id)
    await interaction.followup.send(
        f"Resynchroniser **{len(profiles)}** membre(s) en mode **{mode}** ?",
        view=view, ephemeral=True)
    await view.wait()
    if not view.value:
        return

    changed = 0

    if mode == 'federal':
        # MDT : on remet à jour cad_profiles.grade_id depuis cad_grades.discord_role_id
        dept_id = (config or {}).get('cad_department_id')
        for m in candidates:
            prof = profiles.get(str(m.id))
            if not prof or not dept_id:
                continue
            agent = db.get_cad_agent(prof['id'], dept_id)
            if not agent:
                continue
            role_ids = {str(r.id) for r in m.roles}
            new_grade = db.match_cad_grade_by_roles(dept_id, role_ids)
            if agent.get('grade_id') == new_grade:
                continue
            db.set_agent_grade(agent['id'], new_grade)
            changed += 1
    else:
        mirror = (config or {}).get('mirror_to_profile', True)
        for m in candidates:
            prof = profiles.get(str(m.id))
            if not prof:
                continue
            role_ids = {str(r.id) for r in m.roles}
            rank, unit = db.resolve_rank_from_roles(guild_id, role_ids)
            mp = db.get_military_profile(prof['id'])
            if (mp or {}).get('rank_id') == (rank['id'] if rank else None):
                continue
            db.sync_military_rank(
                prof['id'], rank['id'] if rank else None,
                unit['id'] if unit else None, mirror,
                rank.get('name', '') if rank else '',
                unit.get('name', '') if (unit and rank) else '')
            notif = db.get_notification_email(prof['id'])
            if notif:
                db.send_grade_mail(notif, prof.get('full_name'), rank.get('name') if rank else None)
            changed += 1

    await interaction.followup.send(
        f"Resync terminé : **{changed}** grade(s) mis à jour.", ephemeral=True)


# ============================================================
# /register_all — DM la procédure d'enregistrement à TOUS (staff)
# ============================================================

@app_commands.command(name="register_all",
                      description="DM la procédure d'enregistrement à tous les membres (staff)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(dry_run="Afficher le nombre sans envoyer (défaut : oui)")
async def register_all(interaction: discord.Interaction, dry_run: Optional[bool] = True):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    if not interaction.guild.chunked:
        try:
            await interaction.guild.chunk()
        except Exception:
            pass

    members = [m for m in interaction.guild.members if not m.bot]
    if not members:
        await interaction.followup.send(
            "Aucun membre en cache (le **Server Members Intent** est-il activé ?).", ephemeral=True)
        return

    if dry_run:
        await interaction.followup.send(
            f"**{len(members)}** membre(s) recevraient le DM d'enregistrement.\n"
            "Relance avec `dry_run:false` pour envoyer.", ephemeral=True)
        return

    view = views.ConfirmActionView(interaction.user.id)
    await interaction.followup.send(
        f"Envoyer un DM d'enregistrement à **{len(members)}** membre(s) ?",
        view=view, ephemeral=True)
    await view.wait()
    if not view.value:
        return

    dm_embed = discord.Embed(
        title="Enregistrement — Organigramme militaire",
        description=(f"Bonjour ! Pour rejoindre l'organigramme militaire de "
                     f"**{interaction.guild.name}**, voici la marche à suivre :"),
        color=0x4f46e5)
    dm_embed.add_field(
        name="1⃣ Lance /register",
        value="Sur le serveur, tape **/register** (ou clique le bouton du panneau d'enregistrement).",
        inline=False)
    dm_embed.add_field(
        name="2⃣ Ton identité",
        value="Renseigne nom/prénom on retrouve ta fiche dans le CAD (ou on la crée).",
        inline=False)
    dm_embed.add_field(
        name="3⃣ Grade & email",
        value="Ton grade est déduit de ton rôle, et tu choisis ton adresse de notifications.",
        inline=False)
    dm_embed.add_field(
        name="Déjà inscrit ?",
        value="Relance **/register** : ça met à jour ton grade et affiche ta **fiche militaire**.",
        inline=False)
    dm_embed.set_footer(text="DoD Secure Office • Military Organigram")

    sent = failed = 0
    for m in members:
        try:
            await m.send(embed=dm_embed)
            sent += 1
        except (discord.Forbidden, discord.HTTPException):
            failed += 1
        await asyncio.sleep(1)
    await interaction.followup.send(
        f"Terminé : **{sent}** envoyés, **{failed}** échecs (DM fermés).", ephemeral=True)


# ============================================================
# /dm_preset — DM un message préfait à des Discord IDs (staff)
# ============================================================

_PRESET_CHOICES = [
    app_commands.Choice(name=p["label"], value=k)
    for k, p in presets.PRESETS.items()
]
_TARGET_CHOICES = [
    app_commands.Choice(name="(auto) Coincés sur compte bot — pas de web", value="stuck_on_bot"),
    app_commands.Choice(name="(auto) À relink — ont déjà un compte web",   value="needs_relink"),
    app_commands.Choice(name="(auto) Orphelins purs (supprimables)",        value="orphan"),
    app_commands.Choice(name="(auto) Profil déjà sur le web",               value="ok_on_web"),
]


@app_commands.command(name="dm_preset",
                      description="Envoyer un message préfait en DM à des Discord IDs (staff)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(
    preset="Le message préfait à envoyer",
    ids="Discord IDs (séparés par espace, virgule ou retour ligne) — optionnel",
    cible="Sélection auto depuis l'inventaire des comptes bot — optionnel",
    dry_run="Aperçu sans envoyer (défaut : oui)",
)
@app_commands.choices(preset=_PRESET_CHOICES, cible=_TARGET_CHOICES)
async def dm_preset(interaction: discord.Interaction,
                    preset: app_commands.Choice[str],
                    ids: Optional[str] = None,
                    cible: Optional[app_commands.Choice[str]] = None,
                    dry_run: Optional[bool] = True):
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return

    # 1) Collecte des destinataires : IDs saisis ∪ IDs auto-trouvés.
    target_ids: set[str] = set()
    if ids:
        for tok in re.split(r'[\s,;]+', ids.strip()):
            if tok.isdigit():
                target_ids.add(tok)
    if cible:
        for row in db.get_bot_inventory(cible.value):
            if row.get('discord_id'):
                target_ids.add(str(row['discord_id']))

    if not target_ids:
        await interaction.followup.send(
            "Aucun Discord ID (ni saisi via `ids`, ni trouvé pour la `cible`).", ephemeral=True)
        return

    # 2) Aperçu (dry-run par défaut).
    if dry_run:
        sample = list(target_ids)[:25]
        more = f"  … (+{len(target_ids) - len(sample)})" if len(target_ids) > len(sample) else ""
        await interaction.followup.send(
            f"Preset **{preset.name}** **{len(target_ids)}** destinataire(s) :\n"
            f"`{', '.join(sample)}`{more}\n\nRelance avec **dry_run:false** pour envoyer.",
            ephemeral=True)
        return

    # 3) Confirmation avant envoi réel.
    view = views.ConfirmActionView(interaction.user.id)
    await interaction.followup.send(
        f"Envoyer le preset **{preset.name}** en DM à **{len(target_ids)}** personne(s) ?",
        view=view, ephemeral=True)
    await view.wait()
    if not view.value:
        await interaction.followup.send("Annulé.", ephemeral=True)
        return

    guild_name = interaction.guild.name if interaction.guild else "Secure Office"
    sent = failed = notfound = 0
    for did in target_ids:
        try:
            user = await interaction.client.fetch_user(int(did))
        except Exception:
            notfound += 1
            continue
        embed, dm_view = presets.build_preset(preset.value, guild_name)
        try:
            if dm_view:
                await user.send(embed=embed, view=dm_view)
            else:
                await user.send(embed=embed)
            sent += 1
        except (discord.Forbidden, discord.HTTPException):
            failed += 1
        await asyncio.sleep(1)  # throttle anti rate-limit

    await interaction.followup.send(
        f"Terminé : **{sent}** envoyés · **{failed}** échecs (DM fermés) · "
        f"**{notfound}** Discord ID introuvables.", ephemeral=True)


# ============================================================
# /map_mdt_grade — rôle Discord -> grade MDT (admin)
# ============================================================

def _mdt_department_id(interaction):
    config = db.get_config(str(interaction.guild_id))
    return (config or {}).get('cad_department_id')


@app_commands.command(name="map_mdt_grade",
                      description="Lier un rôle Discord à un grade MDT (création auto d'agent) (admin)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(role="Rôle Discord", grade="Grade MDT (nom ou UUID)")
async def map_mdt_grade(interaction: discord.Interaction, role: discord.Role, grade: str):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    dept_id = _mdt_department_id(interaction)
    if not dept_id:
        await interaction.followup.send(
            "Aucun département MDT lié. Fais d'abord `/register_config department:<agence>`.",
            ephemeral=True)
        return
    g = db.find_cad_grade(dept_id, grade)
    if not g:
        await interaction.followup.send(f"Grade MDT introuvable : `{grade}`.", ephemeral=True)
        return
    if not db.set_cad_grade_role(g['id'], str(role.id)):
        await interaction.followup.send("Échec de l'enregistrement.", ephemeral=True)
        return
    await interaction.followup.send(
        embed=discord.Embed(title="Grade MDT mappé",
                            description=f"{role.mention} **{g['name']}**", color=0x00FF00),
        ephemeral=True)


@app_commands.command(name="map_mdt_grade_list",
                      description="Lister les grades MDT et leurs rôles mappés (admin)")
@app_commands.default_permissions(manage_guild=True)
async def map_mdt_grade_list(interaction: discord.Interaction):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    dept_id = _mdt_department_id(interaction)
    if not dept_id:
        await interaction.followup.send(
            "Aucun département MDT lié (`/register_config department:`).", ephemeral=True)
        return
    grades = db.get_cad_grades(dept_id)
    if not grades:
        await interaction.followup.send("Aucun grade MDT dans ce département.", ephemeral=True)
        return
    embed = discord.Embed(title="Grades MDT rôles", color=0x4f46e5)
    for g in grades[:25]:
        rid = g.get('discord_role_id')
        role = interaction.guild.get_role(int(rid)) if rid else None
        embed.add_field(name=g['name'],
                        value=(role.mention if role else (f"`{rid}`" if rid else "—")),
                        inline=False)
    await interaction.followup.send(embed=embed, ephemeral=True)


@app_commands.command(name="map_mdt_grade_remove",
                      description="Délier un rôle d'un grade MDT (admin)")
@app_commands.default_permissions(manage_guild=True)
@app_commands.describe(role="Rôle Discord à délier")
async def map_mdt_grade_remove(interaction: discord.Interaction, role: discord.Role):
    if not interaction.guild:
        await interaction.response.send_message("À utiliser dans un serveur.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    if await _deny_if_not_staff(interaction):
        return
    dept_id = _mdt_department_id(interaction)
    if not dept_id:
        await interaction.followup.send("Aucun département MDT lié.", ephemeral=True)
        return
    for g in db.get_cad_grades(dept_id):
        if g.get('discord_role_id') == str(role.id):
            db.set_cad_grade_role(g['id'], None)
            await interaction.followup.send(
                f"{role.mention} délié du grade **{g['name']}**.", ephemeral=True)
            return
    await interaction.followup.send("Aucun grade MDT n'était lié à ce rôle.", ephemeral=True)
