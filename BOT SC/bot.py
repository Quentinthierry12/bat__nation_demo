"""
Point d'entrée du bot Discord DoD Secure Office.

Le bot relie Discord à la base Supabase de Secure Office. Il regroupe plusieurs
sous-systèmes, découpés en sections ci-dessous :

  PART 1  Système de mail        : DM des mails reçus (embed ou image), réponses.
  PART 2  SECURE-OFFICE          : accréditations (recherche, demande, statut).
  PART 5  Automatisation email   : traite les mails envoyés à des adresses-robots
                                   (CREATE / STATUS / REVOKE d'accréditations).
  PART 6  Concours               : intégration discord_contests (module séparé).
  PART 7  Register militaire     : intégration discord_register (/register, grades).

Tâches de fond lancées au démarrage (on_ready) :
  - listen_for_mails()          : poll des nouveaux mails -> DM au destinataire.
  - manage_secure_office_channels() : maintient la catégorie/salons SECURE-OFFICE.
  - process_automation_emails() : poll des mails-robots -> exécute + répond.

Config : variables d'environnement chargées depuis .env (jetons, Supabase,
MAIL_DISPLAY_MODE pour le rendu embed/image des mails).
"""

import os
import io
import asyncio
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from supabase import create_client, Client

# Charge les variables d'environnement depuis le fichier .env
load_dotenv()

# Debug: Print env vars (masked)
def mask_key(key, value):
    """Masque une valeur sensible pour l'affichage dans les logs
    (garde seulement le début et la fin), afin de ne pas exposer un jeton."""
    if not value:
        return "(empty)"
    if len(value) > 10:
        return value[:5] + "..." + value[-5:]
    return value

DISCORD_TOKEN = os.getenv('DISCORD_TOKEN')
SUPABASE_URL = os.getenv('VITE_SUPABASE_URL') or os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('VITE_SUPABASE_ANON_KEY') or os.getenv('SUPABASE_KEY')
SUPABASE_SERVICE_KEY = os.getenv('SUPABASE_SERVICE_ROLE_KEY') or os.getenv('SUPABASE_SERVICE_KEY')

# Mode d'affichage des mails reçus en DM :
#   "embed" (défaut) -> embed texte classique (clean_html)
#   "image"          -> rendu PNG du HTML/CSS du mail (cf. mail_render.py)
MAIL_DISPLAY_MODE = (os.getenv('MAIL_DISPLAY_MODE') or 'embed').strip().lower()

print(f"DISCORD_TOKEN: {mask_key('DISCORD_TOKEN', DISCORD_TOKEN)}")
print(f"SUPABASE_URL: {SUPABASE_URL}")
print(f"SUPABASE_KEY: {mask_key('SUPABASE_KEY', SUPABASE_KEY)}")
print(f"SUPABASE_SERVICE_KEY: {mask_key('SUPABASE_SERVICE_KEY', SUPABASE_SERVICE_KEY)}")

# Rendu image des mails (mode "image") — optionnel, ne casse pas si indisponible.
import mail_render
import mail_prefs  # classification + préférences de notification (/notifs)
if MAIL_DISPLAY_MODE == 'image' and not mail_render.is_available():
    print("[mail] MAIL_DISPLAY_MODE=image mais wkhtmltoimage/imgkit introuvable "
          "-> repli automatique sur l'embed. (apt install wkhtmltopdf ; pip install imgkit)")
print(f"MAIL_DISPLAY_MODE: {MAIL_DISPLAY_MODE}")

if not DISCORD_TOKEN or not SUPABASE_URL or not SUPABASE_KEY:
    print("Error: Missing environment variables. Please check .env file.")
    print(f"DISCORD_TOKEN={'set' if DISCORD_TOKEN else 'MISSING'}")
    print(f"SUPABASE_URL={'set' if SUPABASE_URL else 'MISSING'}")
    print(f"SUPABASE_KEY={'set' if SUPABASE_KEY else 'MISSING'}")
    exit(1)

# Initialize Supabase
# Use service role key if available for admin privileges, otherwise use anon key
supabase_key = SUPABASE_SERVICE_KEY if SUPABASE_SERVICE_KEY else SUPABASE_KEY
supabase: Client = create_client(SUPABASE_URL, supabase_key)

def clean_html(html):
    """Convertit le corps HTML d'un mail en texte lisible pour un embed Discord.

    Retire les balises <style>, transforme les blocs (h1-6, div, p, li, br) en
    sauts de ligne, convertit <strong>/<b> en **gras** Markdown, puis décode les
    entités HTML courantes. Utilisé en mode d'affichage "embed" (le mode "image"
    passe, lui, par mail_render.py sans nettoyage)."""
    if not html:
        return ""
    # Ne traite comme HTML que si ça y ressemble vraiment
    if '<' not in html or '>' not in html:
        return html.strip()
        
    # Remove style tags and their content
    html = re.sub(r'<style.*?>.*?</style>', '', html, flags=re.DOTALL | re.IGNORECASE)
    
    # Special handling for our premium template
    # Extract title if present (usually in <h2>)
    title_match = re.search(r'<h2.*?>(.*?)</h2>', html, flags=re.IGNORECASE | re.DOTALL)
    title = title_match.group(1) if title_match else ""
    
    # Replace common block elements with newlines, but preserve structure
    html = re.sub(r'<(h[1-6]|li|br).*?>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<(div|p).*?>', '\n\n', html, flags=re.IGNORECASE)
    
    # Handle bold tags
    html = re.sub(r'<(strong|b).*?>(.*?)</(strong|b)>', r'**\2**', html, flags=re.IGNORECASE | re.DOTALL)
    
    # Remove all other tags
    clean = re.sub(r'<.*?>', '', html)
    
    # Decode some basic entities
    clean = clean.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&').replace('&quot;', '"').replace('&#39;', "'").replace('&euro;', '€').replace('&copy;', '©')
    
    # Clean up whitespace
    lines = [line.strip() for line in clean.split('\n')]
    final_text = '\n'.join([line for line in lines if line]).strip()
    
    # Add title back as bold if it was extracted and isn't already there
    if title and title.strip() not in final_text:
        title_clean = re.sub(r'<.*?>', '', title).strip()
        final_text = f"**{title_clean}**\n\n{final_text}"
        
    return final_text

# ============================================================
# PART 1: MAIL SYSTEM UI COMPONENTS
# ============================================================

class ReplyModal(discord.ui.Modal, title='Reply to Mail'):
    """Fenêtre modale de réponse à un mail reçu en DM.

    Saisie du message, puis insertion d'un nouveau mail (RE: ...) dans la base :
    une copie en 'inbox' pour le destinataire d'origine et une en 'sent' pour
    l'expéditeur."""

    def __init__(self, original_sender, subject):
        super().__init__()
        self.original_sender = original_sender
        self.subject = subject
        
        self.response = discord.ui.TextInput(
            label='Message',
            style=discord.TextStyle.paragraph,
            placeholder='Type your reply here...',
            required=True,
            max_length=2000
        )
        self.add_item(self.response)

    async def on_submit(self, interaction: discord.Interaction):
        """Crée le mail de réponse et ses copies inbox/sent, puis confirme."""
        try:
            discord_id = str(interaction.user.id)
            profile_resp = supabase.table('profiles').select('id, full_name').eq('discord_id', discord_id).single().execute()
            user_profile = profile_resp.data

            if not user_profile:
                await interaction.response.send_message("Error: Your Discord account is not linked to any DoD Profile.", ephemeral=True)
                return

            user_id = user_profile['id']

            account_resp = supabase.table('mail_accounts').select('email').eq('owner_user_id', user_id).limit(1).execute()
            sender_email = account_resp.data[0]['email'] if account_resp.data else f"{interaction.user.name}@dod.gov"

            mail_resp = supabase.table('mails').insert({
                'sender_address': sender_email,
                'subject': f"RE: {self.subject}",
                'body': self.response.value,
                'classification_level': 1,
            }).execute()
            
            new_mail = mail_resp.data[0]
            
            orig_account_resp = supabase.table('mail_accounts').select('id, owner_user_id').eq('email', self.original_sender).single().execute()
            orig_account = orig_account_resp.data if orig_account_resp.data else None

            if orig_account:
                access_resp = supabase.table('mail_account_access').select('user_id').eq('account_id', orig_account['id']).execute()
                users_with_access = set()
                if orig_account['owner_user_id']:
                    users_with_access.add(orig_account['owner_user_id'])
                for access in access_resp.data:
                    users_with_access.add(access['user_id'])

                for recipient_user_id in users_with_access:
                    supabase.table('mail_recipients').insert({
                        'mail_id': new_mail['id'],
                        'owner_user_id': recipient_user_id,
                        'box': 'inbox',
                        'is_read': False
                    }).execute()
            else:
                supabase.table('mail_recipients').insert({
                    'mail_id': new_mail['id'],
                    'recipient_address': self.original_sender,
                    'owner_user_id': None,
                    'box': 'inbox',
                    'is_read': False
                }).execute()

            supabase.table('mail_recipients').insert({
                'mail_id': new_mail['id'],
                'recipient_address': sender_email,
                'owner_user_id': user_id,
                'box': 'sent',
                'is_read': True
            }).execute()

            await interaction.response.send_message(f"Reply sent to {self.original_sender}!", ephemeral=True)

        except Exception as e:
            print(f"Reply Error: {e}")
            await interaction.response.send_message(f"Failed to send reply: {e}", ephemeral=True)


class MailView(discord.ui.View):
    """Boutons attachés à un mail reçu en DM : Répondre (ouvre ReplyModal) et
    Archiver. timeout=None -> la vue reste active indéfiniment."""

    def __init__(self, mail_id, sender, subject):
        super().__init__(timeout=None)
        self.mail_id = mail_id
        self.sender = sender
        self.subject = subject

    @discord.ui.button(label="Reply", style=discord.ButtonStyle.primary)
    async def reply(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Ouvre la modale de réponse pré-remplie avec l'expéditeur et le sujet."""
        await interaction.response.send_modal(ReplyModal(self.sender, self.subject))

    @discord.ui.button(label="Archive", style=discord.ButtonStyle.secondary)
    async def archive(self, interaction: discord.Interaction, button: discord.ui.Button):
        """Confirme l'archivage et désactive la vue (accusé visuel côté DM)."""
        await interaction.response.send_message("Mail archived.", ephemeral=True)
        self.stop()


# ============================================================
# PART 2: SECURE-OFFICE SYSTEM UI COMPONENTS
# ============================================================

def get_secure_office_embed(server_status='active', server_name=None, revoked_reason=None):
    """Generate the appropriate SECURE-OFFICE embed based on server status."""
    
    if server_status == 'revoked':
        embed = discord.Embed(
            title="ACCÈS RÉVOQUÉ",
            description="Ce serveur n'est plus autorisé à accéder au système SECURE-OFFICE",
            color=0xFF0000
        )
        embed.add_field(
            name="INFORMATIONS",
            value=f"**Serveur:** {server_name or 'Inconnu'}\n**Statut:** RÉVOQUÉ\n**Raison:** {revoked_reason or 'Non spécifiée'}",
            inline=False
        )
        embed.add_field(
            name="Accès Bloqué",
            value="Les demandes ne sont plus acceptées sur ce serveur.",
            inline=False
        )
        embed.set_footer(text="DoD Secure Office • SECURE-OFFICE System")
        return embed
    
    # Active status
    embed = discord.Embed(
        title="SECURE-OFFICE ACCREDITATION",
        description="Système d'accréditation DoD Secure Office",
        color=0x00FF00
    )
    embed.add_field(
        name="FONCTIONS DISPONIBLES",
        value="• Rechercher une accréditation\n• Déposer une demande de création\n• Vérifier le statut de votre demande",
        inline=False
    )
    embed.add_field(
        name="ACTION REQUISE",
        value="Cliquez sur le bouton ci-dessous pour soumettre une demande d'accréditation",
        inline=False
    )
    embed.set_footer(text="DoD Secure Office • SECURE-OFFICE System")
    return embed


def get_request_status_embed(request):
    """Generate embed for request status."""
    status_colors = {'pending': 0xFFFF00, 'approved': 0x00FF00, 'rejected': 0xFF0000}
    status_text = {'pending': 'En attente', 'approved': 'Approuvée', 'rejected': 'Refusée'}
    
    embed = discord.Embed(
        title=f"Statut de la demande #{request['id'][:8]}",
        description=f"**Statut:** {status_text.get(request['status'], request['status'])}",
        color=status_colors.get(request['status'], 0xFFFFFF)
    )
    embed.add_field(
        name="Informations",
        value=f"**Discord:** {request['discord_username']}\n**Roblox ID:** {request['roblox_id']}",
        inline=False
    )
    embed.add_field(
        name="Dates",
        value=f"**Demandée le:** {request['requested_at'][:19].replace('T', ' ')}",
        inline=False
    )
    if request.get('admin_notes'):
        embed.add_field(name="Notes admin", value=request['admin_notes'], inline=False)
    return embed


class RequestModal(discord.ui.Modal, title='Demande d\'Accréditation'):
    """Formulaire de demande d'accréditation SECURE-OFFICE (Roblox ID + pseudo).

    À la soumission : vérifie que le serveur est autorisé et non révoqué, refuse
    les doublons (demande déjà en attente/approuvée), puis crée la demande."""

    def __init__(self, server_id):
        super().__init__()
        self.server_id = str(server_id)
        
        self.roblox_id = discord.ui.TextInput(
            label='Roblox ID',
            placeholder='Entrez votre Roblox ID (ex: 12345678)',
            required=True,
            max_length=20
        )
        self.add_item(self.roblox_id)
        
        self.roblox_username = discord.ui.TextInput(
            label='Pseudo Roblox',
            placeholder='Entrez votre pseudo Roblox',
            required=False,
            max_length=100
        )
        self.add_item(self.roblox_username)

    async def on_submit(self, interaction: discord.Interaction):
        """Valide le serveur, refuse les doublons, puis enregistre la demande."""
        server = supabase.table('discord_servers').select('*').eq('server_id', self.server_id).single().execute()
        
        if not server.data:
            await interaction.response.send_message("Serveur non autorisé.", ephemeral=True)
            return
            
        if server.data['status'] == 'revoked':
            await interaction.response.send_message("Ce serveur a été révoqué.", ephemeral=True)
            return
        
        existing = supabase.table('accreditation_requests').select('*').eq('discord_user_id', str(interaction.user.id)).eq('roblox_id', self.roblox_id.value).eq('discord_server_id', server.data['id']).in_('status', ['pending', 'approved']).execute()
        
        if existing.data:
            status_msg = 'approuvée' if existing.data[0]['status'] == 'approved' else 'en attente'
            await interaction.response.send_message(f"Vous avez déjà une demande {status_msg}.", ephemeral=True)
            return
        
        try:
            request_data = {
                'discord_server_id': server.data['id'],
                'discord_user_id': str(interaction.user.id),
                'discord_username': str(interaction.user),
                'roblox_id': self.roblox_id.value,
                'roblox_username': self.roblox_username.value or None,
                'status': 'pending'
            }
            
            supabase.table('accreditation_requests').insert(request_data).execute()
            
            embed = discord.Embed(
                title="Demande Soumise",
                description="Votre demande d'accréditation a été soumise!",
                color=0x00FF00
            )
            embed.add_field(name="Roblox ID", value=self.roblox_id.value, inline=True)
            embed.add_field(name="Statut", value="En attente de review", inline=True)
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            await interaction.response.send_message(f"Erreur: {str(e)}", ephemeral=True)


class SecureOfficeView(discord.ui.View):
    """Panneau persistant du salon #recherche-accreditation : trois boutons
    (soumettre une demande, vérifier ses demandes, rechercher). Les boutons ne
    sont affichés que si le serveur est actif (non révoqué). Les clics sont
    routés par leur custom_id dans on_interaction()."""

    def __init__(self, server_id, server_status='active'):
        super().__init__(timeout=None)
        self.server_id = server_id
        self.server_status = server_status

        if server_status == 'active':
            self.add_item(discord.ui.Button(label="Soumettre une demande", style=discord.ButtonStyle.primary, custom_id="submit_request"))
            self.add_item(discord.ui.Button(label="Vérifier mes demandes", style=discord.ButtonStyle.secondary, custom_id="check_status"))
            self.add_item(discord.ui.Button(label="Rechercher", style=discord.ButtonStyle.secondary, custom_id="search_accreditation"))


class SearchAccreditationModal(discord.ui.Modal, title='Rechercher une Accréditation'):
    """Recherche d'accréditation par Roblox ID (numérique), code ou email.
    Affiche jusqu'à 5 résultats dans un embed éphémère."""

    def __init__(self, server_id):
        super().__init__()
        self.server_id = str(server_id)
        
        self.search_term = discord.ui.TextInput(
            label='Recherche (Roblox ID ou Code ou Email)',
            placeholder='Entrez: 12345678, DS-001-AA, ou email@exemple.com',
            required=True,
            max_length=100
        )
        self.add_item(self.search_term)

    async def on_submit(self, interaction: discord.Interaction):
        """Recherche l'accréditation (Roblox ID / code / email) et liste les résultats."""
        search_term = self.search_term.value.strip()
        
        # Check if it's a Roblox ID (numeric)
        if search_term.isdigit():
            # Search by roblox_id
            cards = supabase.table('access_cards').select('*').eq('roblox_id', search_term).execute()
        else:
            # Search by code or notification_email
            cards = supabase.table('access_cards').select('*').or_(f'code.ilike.%{search_term}%,notification_email.ilike.%{search_term}%').execute()
        
        if not cards.data or len(cards.data) == 0:
            embed = discord.Embed(
                title="Résultat de Recherche",
                description="Aucune accréditation trouvée.",
                color=0xFFFF00
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        
        # Show results
        embed = discord.Embed(
            title="Résultats de Recherche",
            description=f"{len(cards.data)} résultat(s) trouvé(s)",
            color=0x00FF00
        )
        
        for card in cards.data[:5]:  # Show max 5 results
            # Statut affiché en tag texte (rendu sobre, sans emoji)
            status_txt = "Actif" if card.get('is_active', False) else "Inactif"
            owner_text = "Aucun" if not card.get('owner_id') else "Lie"
            embed.add_field(
                name=f"[{status_txt}] {card['code']}",
                value=f"Site: {card['site']}\nZones: {', '.join(card.get('zones', []))}\nRoblox ID: {card.get('roblox_id', 'N/A')}\nStatut: {'Actif' if card.get('is_active') else 'Inactif'}",
                inline=True
            )
        
        await interaction.response.send_message(embed=embed, ephemeral=True)


# ============================================================
# BOT SETUP
# ============================================================

intents = discord.Intents.default()
intents.message_content = True
intents.dm_messages = True
intents.guilds = True
intents.members = True  # requis pour lire les rôles d'un membre (/register)

bot = commands.Bot(command_prefix='!', intents=intents)
# Use existing command tree instead of creating a new one
tree = bot.tree

# ============================================================
# PART 6: DISCORD CONTESTS INTEGRATION
# ============================================================
# Initialisation de l'intégration Discord Contests
try:
    from discord_contests import integration
    integration.init(supabase, bot)
    CONTESTS_INTEGRATION_AVAILABLE = True
    # Import des commandes et tâches après initialisation
    from discord_contests.commands import (
        create_forum_contests,
        update_contests,
        list_contests,
        contest_info,
        contest_stats
    )
    from discord_contests.tasks import start_contests_task
    print("Discord Contests integration loaded successfully.")
except ImportError as e:
    print(f"Avertissement: Module discord_contests non disponible - {e}")
    CONTESTS_INTEGRATION_AVAILABLE = False


# ============================================================
# PART 7: DISCORD REGISTER (MILITARY ORGANIGRAM) INTEGRATION
# ============================================================
try:
    from discord_register import integration as register_integration
    register_integration.init(supabase, bot)
    from discord_register.commands import (
        register as register_cmd,
        register_config as register_config_cmd,
        map_rank as map_rank_cmd,
        map_rank_list as map_rank_list_cmd,
        map_rank_remove as map_rank_remove_cmd,
        notif_email as notif_email_cmd,
        register_panel as register_panel_cmd,
        sync_all as sync_all_cmd,
        resync_all as resync_all_cmd,
        register_all as register_all_cmd,
        dm_preset as dm_preset_cmd,
        map_mdt_grade as map_mdt_grade_cmd,
        map_mdt_grade_list as map_mdt_grade_list_cmd,
        map_mdt_grade_remove as map_mdt_grade_remove_cmd,
        civil_panel as civil_panel_cmd,
        create_person as create_person_cmd,
        my_persons as my_persons_cmd,
    )
    from discord_register import views as register_views
    from discord_register import database as register_db
    REGISTER_INTEGRATION_AVAILABLE = True
    print("Discord Register integration loaded successfully.")
except ImportError as e:
    print(f"Avertissement: Module discord_register non disponible - {e}")
    REGISTER_INTEGRATION_AVAILABLE = False


# ============================================================
# EVENTS
# ============================================================

@bot.event
async def on_ready():
    """Appelé quand le bot est connecté. Synchronise l'arbre de commandes slash
    (global puis par serveur pour une prise en compte immédiate) et démarre les
    tâches de fond : polling des mails, gestion des salons SECURE-OFFICE,
    automatisation email, et synchro des concours si le module est présent."""
    print(f'Logged in as {bot.user} (ID: {bot.user.id})')
    print('------')
    await tree.sync()
    print('Commands synced (global)!')
    # Sync par serveur -> les nouvelles commandes apparaissent instantanément
    # (les commandes de serveur priment sur les globales du même nom : pas de doublon)
    synced_guilds = 0
    for g in bot.guilds:
        try:
            tree.copy_global_to(guild=g)
            await tree.sync(guild=g)
            synced_guilds += 1
        except Exception as e:
            print(f'Per-guild sync failed for {g.name} ({g.id}): {e}')
    print(f'Per-guild sync done for {synced_guilds}/{len(bot.guilds)} guild(s).')
    bot.loop.create_task(listen_for_mails())
    bot.loop.create_task(manage_secure_office_channels())
    bot.loop.create_task(process_automation_emails())
    
    # Démarrer la tâche de synchronisation des concours si disponible
    if CONTESTS_INTEGRATION_AVAILABLE:
        bot.loop.create_task(start_contests_task())
        print('Contests synchronization task started!')
    else:
        print('Contests integration not available - install discord_contests module')


async def listen_for_mails():
    """Polling for new mails - existing mail system."""
    from datetime import datetime, timezone
    last_checked = datetime.now(timezone.utc)
    processed_recipient_ids = set()

    while True:
        try:
            await asyncio.sleep(10)
            now = datetime.now(timezone.utc)
            
            response = supabase.table('mail_recipients')\
                .select('*, profiles:owner_user_id(discord_id), mail:mail_id(subject, sender_address, classification_level, body)')\
                .gt('created_at', last_checked.isoformat())\
                .eq('box', 'inbox')\
                .execute()
            
            mails = response.data
            
            if mails:
                unique_mail_ids = set(record.get('mail_id') for record in mails)
                print(f"Found {len(unique_mail_ids)} new emails ({len(mails)} recipients).")
                for record in mails:
                    recipient_id = record.get('id')
                    if recipient_id in processed_recipient_ids:
                        continue
                    
                    processed_recipient_ids.add(recipient_id)
                    
                    recipient_profile = record.get('profiles')
                    mail_data = record.get('mail')

                    if not recipient_profile:
                        continue
                        
                    discord_id_str = recipient_profile.get('discord_id') if isinstance(recipient_profile, dict) else None
                    if not discord_id_str:
                        continue
                        
                    discord_id = int(discord_id_str)
                    sender = mail_data.get('sender_address', 'Unknown')
                    subject = mail_data.get('subject', 'No Subject')
                    body_text = mail_data.get('body', '')
                    classification = mail_data.get('classification_level', 0)
                    
                    # Filtre par préférence : si le destinataire a coupé cette
                    # catégorie de notification, on n'envoie pas le DM (le mail
                    # reste dans sa boîte web).
                    owner_user_id = record.get('owner_user_id')
                    category = mail_prefs.classify_mail(sender, subject)
                    if owner_user_id and category in mail_prefs.CATEGORIES:
                        loop = asyncio.get_event_loop()
                        disabled = await loop.run_in_executor(
                            None, mail_prefs.get_disabled_categories,
                            supabase, owner_user_id)
                        if category in disabled:
                            print(f"[mail] notif '{category}' coupée pour {owner_user_id} -> DM ignoré")
                            continue

                    user = bot.get_user(discord_id)
                    if not user:
                        try:
                            user = await bot.fetch_user(discord_id)
                        except:
                            continue

                    accent = 0x00ff00 if classification == 1 else 0xff0000
                    view = MailView(mail_id=record.get('mail_id'), sender=sender, subject=subject)

                    # Pied de page : pour les catégories désactivables (banque,
                    # bourse, fisc…), rappeler que /notifs permet de les couper.
                    footer_text = "DoD Secure Office Suite"
                    if category in mail_prefs.CATEGORIES:
                        footer_text += " · /notifs pour gérer ces notifications"

                    # Mode "image" : rendu PNG du HTML/CSS du mail (run_in_executor
                    # car wkhtmltoimage est bloquant). On retombe sur l'embed si le
                    # rendu échoue ou est indisponible.
                    mail_file = None
                    if MAIL_DISPLAY_MODE == 'image':
                        loop = asyncio.get_event_loop()
                        png = await loop.run_in_executor(
                            None, mail_render.render_mail_png, body_text)
                        if png:
                            mail_file = discord.File(io.BytesIO(png), filename="mail.png")

                    try:
                        if mail_file is not None:
                            embed = discord.Embed(
                                title="New DoD Secure Mail",
                                description=f"**From:** {sender}\n**Subject:** {subject}",
                                color=accent,
                            )
                            embed.set_image(url="attachment://mail.png")
                            embed.set_footer(text=footer_text)
                            await user.send(embed=embed, file=mail_file, view=view)
                        else:
                            embed = discord.Embed(
                                title="New DoD Secure Mail",
                                description=f"From: {sender}\nSubject: {subject}\n\n{clean_html(body_text)}",
                                color=accent,
                            )
                            embed.set_footer(text=footer_text)
                            await user.send(embed=embed, view=view)
                    except Exception as e:
                        print(f"Failed to DM {user.name}: {e}")
            
            last_checked = now
            
            if len(processed_recipient_ids) > 1000:
                processed_recipient_ids = set(list(processed_recipient_ids)[-500:])

        except Exception as e:
            print(f"Error in mail polling: {e}")
            await asyncio.sleep(5)


async def manage_secure_office_channels():
    """Manage SECURE-OFFICE category and channels."""
    
    while True:
        try:
            # Increase sleep time to 5 minutes to avoid rate limits
            # Channel structure and status doesn't need to be checked every 30 seconds
            await asyncio.sleep(300)
            
            for guild in bot.guilds:
                try:
                    server_id = str(guild.id)
                    server = supabase.table('discord_servers').select('*').eq('server_id', server_id).execute()
                    
                    if not server.data:
                        continue
                    
                    server_data = server.data[0]
                    category_name = "SECURE-OFFICE"
                    
                    category = discord.utils.get(guild.categories, name=category_name)
                    
                    if category is None:
                        category = await guild.create_category(category_name)
                        await guild.create_text_channel('accueil', category=category)
                        await guild.create_text_channel('recherche-accréditation', category=category)
                        await guild.create_text_channel('mes-demandes', category=category)
                        await guild.create_text_channel('admin-approbation', category=category)
                    
                    search_channel = discord.utils.get(guild.text_channels, name='recherche-accréditation')
                    if search_channel:
                        # Check if embed already exists, if so just update it
                        existing_message = None
                        async for message in search_channel.history(limit=5):
                            if message.author == bot.user and message.embeds:
                                existing_message = message
                                break
                        
                        new_embed = get_secure_office_embed(
                            server_status=server_data['status'],
                            server_name=guild.name,
                            revoked_reason=server_data.get('revoked_reason')
                        )
                        
                        view = SecureOfficeView(server_id, server_data['status'])
                        
                        if existing_message:
                            # Only update if the embed content has changed to avoid rate limits
                            current_embed = existing_message.embeds[0]
                            
                            # Check if title or important fields changed
                            changed = (current_embed.title != new_embed.title or 
                                      current_embed.description != new_embed.description or
                                      len(current_embed.fields) != len(new_embed.fields))
                            
                            if not changed:
                                # Compare fields content
                                for i in range(len(new_embed.fields)):
                                    if (current_embed.fields[i].name != new_embed.fields[i].name or 
                                        current_embed.fields[i].value != new_embed.fields[i].value):
                                        changed = True
                                        break
                            
                            if changed:
                                await existing_message.edit(embed=new_embed, view=view)
                        else:
                            # Create new message only if none exists
                            await search_channel.send(embed=new_embed, view=view)
                    
                    # Small delay between guilds to spread API requests
                    await asyncio.sleep(2)
                    
                except Exception as guild_err:
                    print(f"Error managing guild {guild.id}: {guild_err}")
                    continue
                    
        except Exception as e:
            print(f"Error in SECURE-OFFICE channel management: {e}")
            await asyncio.sleep(60)


# ============================================================
# PART 3: COMMANDS - MAIL
# ============================================================

@bot.command()
async def ping(ctx):
    """Commande de test : répond 'Pong!' pour vérifier que le bot est en ligne."""
    await ctx.send('Pong! DoD Mail Bot is active.')


# ============================================================
# PART 5: EMAIL AUTOMATION SYSTEM
# ============================================================

import re
import json
import uuid
from datetime import datetime


def parse_email_body(body: str) -> dict:
    """Parse email body in key:value format"""
    params = {}
    if not body:
        return params
    
    lines = body.strip().split('\n')
    for line in lines:
        line = line.strip()
        if ':' in line:
            key, value = line.split(':', 1)
            params[key.strip().lower()] = value.strip()
    
    return params


def extract_action_from_subject(subject: str) -> str:
    """Extract action type from email subject"""
    if not subject:
        return 'HELP'
    
    subject_upper = subject.strip().upper()
    
    if 'CREATE' in subject_upper or 'NEW' in subject_upper or 'ADD' in subject_upper:
        return 'CREATE'
    elif 'STATUS' in subject_upper or 'CHECK' in subject_upper or 'INFO' in subject_upper:
        return 'STATUS'
    elif 'REVOKE' in subject_upper or 'DELETE' in subject_upper or 'REMOVE' in subject_upper:
        return 'REVOKE'
    elif 'HELP' in subject_upper or 'AIDE' in subject_upper:
        return 'HELP'
    else:
        return 'HELP'


def get_user_from_email(email: str) -> dict:
    """Get user profile from email address"""
    # First check if email is a mail_account
    account_resp = supabase.table('mail_accounts').select('id, owner_user_id').eq('email', email).single().execute()
    
    if account_resp.data and account_resp.data.get('owner_user_id'):
        profile_resp = supabase.table('profiles').select('*').eq('id', account_resp.data['owner_user_id']).single().execute()
        if profile_resp.data:
            return profile_resp.data
    
    # Check profiles directly
    profile_resp = supabase.table('profiles').select('*').eq('calendar_email', email).single().execute()
    if profile_resp.data:
        return profile_resp.data
    
    return None


def get_automation_config(email_address: str) -> dict:
    """Get automation config for email address"""
    resp = supabase.table('automation_configs').select('*').eq('email_address', email_address).single().execute()
    return resp.data if resp.data else None


def get_command_template(config_id: str, command_type: str) -> dict:
    """Get command template"""
    resp = supabase.table('automation_command_templates').select('*').eq('config_id', config_id).eq('command_type', command_type).single().execute()
    return resp.data if resp.data else None


def validate_required_fields(params: dict, required_fields: list) -> tuple:
    """Validate required fields - returns (is_valid, error_message)"""
    missing = []
    for field in required_fields:
        if field not in params or not params[field]:
            missing.append(field)
    
    if missing:
        return False, f"Champs obligatoires manquants: {', '.join(missing)}"
    
    return True, None


def generate_access_code() -> str:
    """Generate a unique access code"""
    import random
    import string
    prefix = "DS"
    year = datetime.now().year
    random_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    return f"{prefix}-{year}-{random_part}"


# ============================================================
# ACTION HANDLERS
# ============================================================

def handle_accreditation_create(params: dict, user_profile: dict, config: dict) -> tuple:
    """Handle CREATE accreditation request"""
    
    # Validate required fields
    is_valid, error = validate_required_fields(params, ['roblox_id', 'site', 'zones'])
    if not is_valid:
        return False, error, None
    
    # Parse zones (can be comma-separated or JSON array)
    zones_value = params.get('zones', '')
    if zones_value.startswith('['):
        try:
            zones = json.loads(zones_value)
        except:
            zones = [z.strip() for z in zones_value.split(',')]
    else:
        zones = [z.strip() for z in zones_value.split(',')]
    
    # Get Roblox username if provided
    roblox_username = params.get('roblox_username', '')
    reason = params.get('reason', '')
    duration_days = params.get('duration_days', None)
    
    # Get notification email
    notification_email = params.get('email', user_profile.get('calendar_email', '') if user_profile else '')
    
    # Create access card
    card_data = {
        'roblox_id': params['roblox_id'],
        'roblox_username': roblox_username,
        'code': generate_access_code(),
        'site': params['site'],
        'zones': zones,
        'is_active': True,
        'notification_email': notification_email,
        'reason': reason,
        'issued_by': user_profile.get('id') if user_profile else None,
        'issued_at': datetime.now().isoformat()
    }
    
    if duration_days:
        try:
            from datetime import timedelta
            expiry = datetime.now() + timedelta(days=int(duration_days))
            card_data['expires_at'] = expiry.isoformat()
        except:
            pass
    
    try:
        result = supabase.table('access_cards').insert(card_data).execute()
        
        if result.data:
            card = result.data[0]
            success_msg = f"Accr\u00e9ditation cr\u00e9\u00e9e avec succ\u00e8s!\n\n"
            success_msg += f"**Code:** {card['code']}\n"
            success_msg += f"**Site:** {card['site']}\n"
            success_msg += f"**Zones:** {', '.join(zones)}\n"
            success_msg += f"**Roblox ID:** {params['roblox_id']}\n"
            if card.get('expires_at'):
                success_msg += f"**Expire le:** {card['expires_at'][:10]}\n"
            
            return True, success_msg, card['code']
        else:
            return False, "Erreur lors de la cr\u00e9ation de l'accr\u00e9ditation", None
            
    except Exception as e:
        return False, f"Erreur: {str(e)}", None


def handle_accreditation_status(params: dict, user_profile: dict, config: dict) -> tuple:
    """Handle STATUS check request"""
    
    search_term = params.get('code') or params.get('roblox_id')
    
    if not search_term:
        return False, "Veuillez fournir un 'code' ou 'roblox_id' pour la recherche", None
    
    # Search by code or roblox_id
    if search_term.isdigit():
        cards = supabase.table('access_cards').select('*').eq('roblox_id', search_term).execute()
    else:
        cards = supabase.table('access_cards').select('*').eq('code', search_term.upper()).execute()
    
    if not cards.data:
        return False, f"Aucune accr\u00e9ditation trouv\u00e9e pour '{search_term}'", None
    
    # Build response
    card = cards.data[0]
    status = "ACTIVE" if card.get('is_active') else "INACTIVE/REVOKED"
    
    msg = f"**Statut:** {status}\n"
    msg += f"**Code:** {card['code']}\n"
    msg += f"**Site:** {card.get('site', 'N/A')}\n"
    msg += f"**Zones:** {', '.join(card.get('zones', []))}\n"
    msg += f"**Roblox ID:** {card.get('roblox_id', 'N/A')}\n"
    msg += f"**Cr\u00e9\u00e9e le:** {card.get('issued_at', 'N/A')[:10] if card.get('issued_at') else 'N/A'}\n"
    
    if card.get('expires_at'):
        msg += f"**Expire le:** {card['expires_at'][:10]}\n"
    
    if card.get('revoked_at'):
        msg += f"**R\u00e9voqu\u00e9e le:** {card['revoked_at'][:10]}\n"
        if card.get('revoke_reason'):
            msg += f"**Raison:** {card['revoke_reason']}\n"
    
    return True, msg, card['code']


def handle_accreditation_revoke(params: dict, user_profile: dict, config: dict) -> tuple:
    """Handle REVOKE accreditation request"""
    
    code = params.get('code', '').upper()
    
    if not code:
        return False, "Le champ 'code' est obligatoire pour la r\u00e9vocation", None
    
    # Find the card
    card_resp = supabase.table('access_cards').select('*').eq('code', code).single().execute()
    
    if not card_resp.data:
        return False, f"Aucune accr\u00e9ditation trouv\u00e9e avec le code '{code}'", None
    
    card = card_resp.data
    
    # Check if already revoked
    if not card.get('is_active', True):
        return False, "Cette accr\u00e9ditation est d\u00e9j\u00e0 r\u00e9voqu\u00e9e", None
    
    # Check permissions (admin or owner)
    user_id = user_profile.get('id') if user_profile else None
    user_clearance = user_profile.get('clearance_level', 0) if user_profile else 0
    
    # Only admins (clearance 3+) can revoke others' cards
    if user_clearance < 3:
        return False, "Vous n'avez pas l'autorisation de r\u00e9voquer cette accr\u00e9ditation", None
    
    # Update card
    update_data = {
        'is_active': False,
        'revoked_at': datetime.now().isoformat(),
        'revoked_by': user_id,
        'revoke_reason': params.get('reason', 'R\u00e9vocation demand\u00e9e par email')
    }
    
    try:
        supabase.table('access_cards').update(update_data).eq('id', card['id']).execute()
        
        success_msg = f"Accr\u00e9ditation r\u00e9voqu\u00e9e avec succ\u00e8s!\n\n"
        success_msg += f"**Code:** {code}\n"
        success_msg += f"**Raison:** {params.get('reason', 'Non sp\u00e9cifi\u00e9e')}\n"
        success_msg += f"**R\u00e9voqu\u00e9e par:** {user_profile.get('full_name', 'Agent') if user_profile else 'Admin'}\n"
        
        return True, success_msg, code
        
    except Exception as e:
        return False, f"Erreur lors de la r\u00e9vocation: {str(e)}", None


def handle_help(params: dict, user_profile: dict, config: dict) -> tuple:
    """Handle HELP request - return available commands"""
    
    email_address = config.get('email_address', '')
    
    help_msg = f"Aide - Bot Email Secure Office\n\n"
    help_msg += f"Adresse: {email_address}\n\n"
    help_msg += "**Commandes disponibles:**\n\n"
    
    help_msg += "1. CREATE - Cr\u00e9er une accr\u00e9ditation\n"
    help_msg += "Objet: CREATE\n"
    help_msg += "roblox_id: 12345678\n"
    help_msg += "site: DOD Main\n"
    help_msg += "zones: ZONE_A,ZONE_B\n"
    help_msg += "Champs obligatoires: roblox_id, site, zones\n"
    help_msg += "Champs optionnels: roblox_username, reason, duration_days\n\n"
    
    help_msg += "2. STATUS - V\u00e9rifier le statut\n"
    help_msg += "Objet: STATUS\n"
    help_msg += "code: DS-2026-001-A1\n\n"
    
    help_msg += "3. REVOKE - R\u00e9voquer une accr\u00e9ditation\n"
    help_msg += "Objet: REVOKE\n"
    help_msg += "code: DS-2026-001-A1\n"
    help_msg += "Champs obligatoires: code\n"
    help_msg += "Champs optionnels: reason\n"
    
    return True, help_msg, None


def process_automation_email(mail_record: dict) -> tuple:
    """Process an incoming automation email"""
    
    sender_address = mail_record.get('sender_address', '')
    subject = mail_record.get('subject', '')
    body = mail_record.get('body', '')
    mail_id = mail_record.get('id')
    recipient_address = mail_record.get('recipient_address', '')
    
    # Get automation config
    config = get_automation_config(recipient_address)
    if not config:
        return False, "Adresse d'automatisation non configur\u00e9e"
    
    if not config.get('enabled', True):
        return False, "Ce bot est d\u00e9sactiv\u00e9"
    
    # Get user profile
    user_profile = get_user_from_email(sender_address)
    
    if config.get('require_auth', True) and not user_profile:
        return False, f"Exp\u00e9diteur non identifi\u00e9. Veuillez utiliser une adresse email enregistr\u00e9e dans Secure Office."
    
    # Check clearance level
    if user_profile:
        user_clearance = user_profile.get('clearance_level', 0)
        min_clearance = config.get('min_clearance_level', 1)
        
        if user_clearance < min_clearance:
            return False, f"Votre niveau de clearance ({user_clearance}) est insuffisant. Minimum requis: {min_clearance}"
    
    # Extract action from subject
    action_type = extract_action_from_subject(subject)
    
    # Get command template
    template = get_command_template(config['id'], action_type)
    
    if not template:
        if action_type == 'HELP':
            return handle_help({}, user_profile, config)
        return False, f"Commande '{action_type}' non reconnue pour ce bot. Envoyez un email avec pour objet: HELP"
    
    # Check clearance for specific command
    if user_profile:
        user_clearance = user_profile.get('clearance_level', 0)
        if user_clearance < template.get('min_clearance_level', 1):
            return False, "Votre niveau de clearance est insuffisant pour cette commande"
    
    # Parse body
    clean_body = clean_html(body)
    params = parse_email_body(clean_body)
    
    # Validate required fields
    required_fields = template.get('required_fields', [])
    is_valid, error = validate_required_fields(params, required_fields)
    if not is_valid:
        return False, error
    
    # Get handler
    handler_name = template.get('action_handler', '')
    
    # Route to handler
    if handler_name == 'handle_accreditation_create':
        return handle_accreditation_create(params, user_profile, config)
    elif handler_name == 'handle_accreditation_status':
        return handle_accreditation_status(params, user_profile, config)
    elif handler_name == 'handle_accreditation_revoke':
        return handle_accreditation_revoke(params, user_profile, config)
    elif handler_name == 'handle_help':
        return handle_help(params, user_profile, config)
    else:
        return False, f"Handler '{handler_name}' non trouv\u00e9"


def send_automation_response(original_mail: dict, response_message: str, action_type: str) -> bool:
    """Send automated response email"""
    
    sender_address = original_mail.get('sender_address', '')
    original_subject = original_mail.get('subject', '')
    recipient_address = original_mail.get('recipient_address', '')
    
    try:
        # Get sender's user profile for name
        user_profile = get_user_from_email(sender_address)
        user_name = user_profile.get('full_name', 'Agent') if user_profile else 'Agent'
        
        # Create response email
        title = "Secure Office Bot Notification"
        content = f"<p>Bonjour {user_name},</p>"
        content += "<p>Votre requête a été traitée.</p>"
        content += '<div style="background: rgba(79, 70, 229, 0.1); padding: 15px; border-radius: 8px; margin: 15px 0;">'
        content += f"<strong>Action:</strong> {action_type}<br/>"
        content += f"<strong>Statut:</strong> <span style='color: {('#10b981' if not response_message.lower().startswith('erreur') else '#ef4444')}'>{'SUCCÈS' if not response_message.lower().startswith('erreur') else 'ÉCHEC'}</span><br/><br/>"
        content += f"{response_message.replace('\n', '<br/>')}"
        content += "</div>"
        
        # HTML Template matches the one used in Web/C#
        response_body = f"""
            <div style="padding: 20px; background: #0f1117; color: #fff; font-family: sans-serif; border-radius: 12px; border: 1px solid #1f2937; max-width: 600px; margin: 0 auto;">
                <h2 style="color: #4f46e5; margin-top: 0; font-size: 24px; border-bottom: 1px solid #1f2937; padding-bottom: 15px;">{title}</h2>
                <div style="margin-top: 20px; line-height: 1.6; color: #e5e7eb;">
                    {content}
                </div>
                <div style="margin-top: 30px; padding-top: 15px; border-top: 1px solid #1f2937;">
                    <p style="color: #9ca3af; font-size: 12px; margin: 0;">Secure Office Bot System • Automated Response</p>
                </div>
            </div>
        """
        
        # Create mail
        mail_data = {
            'sender_address': recipient_address,
            'subject': f"RE: {original_subject}",
            'body': response_body,
            'classification_level': 1
        }
        
        print(f"[send_automation_response] Creating mail: {mail_data}")
        mail_result = supabase.table('mails').insert(mail_data).execute()
        print(f"[send_automation_response] Mail insert result: {mail_result}")
        
        if mail_result.data:
            new_mail_id = mail_result.data[0]['id']
            print(f"[send_automation_response] Mail ID: {new_mail_id}")
            
            # Try to find the owner_user_id for the sender
            owner_user_id = None
            sender_account = supabase.table('mail_accounts').select('owner_user_id').eq('email', sender_address).single().execute()
            if sender_account.data and sender_account.data.get('owner_user_id'):
                owner_user_id = sender_account.data['owner_user_id']
            print(f"[send_automation_response] Owner user ID: {owner_user_id}")
            
            # Add recipient - use the sender's email address
            recipient_data = {
                'mail_id': new_mail_id,
                'recipient_address': sender_address,  # Send TO the original sender
                'owner_user_id': owner_user_id,  # Link to the user if found
                'box': 'inbox',
                'is_read': False
            }
            print(f"[send_automation_response] Adding recipient: {recipient_data}")
            recipient_result = supabase.table('mail_recipients').insert(recipient_data).execute()
            print(f"[send_automation_response] Recipient result: {recipient_result}")
            
            # Also add to sent
            sent_result = supabase.table('mail_recipients').insert({
                'mail_id': new_mail_id,
                'recipient_address': recipient_address,  # Bot address in sent
                'owner_user_id': None,
                'box': 'sent',
                'is_read': True
            }).execute()
            print(f"[send_automation_response] Sent result: {sent_result}")
            
            return True
        
    except Exception as e:
        print(f"Error sending automation response: {e}")
        
    return False


async def process_automation_emails():
    """Polling task to check for new automation emails"""
    from datetime import datetime, timezone
    last_checked = datetime.now(timezone.utc)
    processed_mail_ids = set()
    
    # List of automation email addresses to check
    AUTOMATION_ADDRESSES = [
        'access-request@secureoffice.gov',
        'accreditation-status@secureoffice.gov', 
        'help@secureoffice.gov'
    ]
    
    # Track previous addresses to avoid spamming logs
    previous_addresses = None
    
    while True:
        try:
            await asyncio.sleep(10)
            now = datetime.now(timezone.utc)
            
            # Try to get addresses from database, fallback to hardcoded list
            addresses = AUTOMATION_ADDRESSES
            try:
                auto_addresses = supabase.table('automation_configs').select('email_address').eq('enabled', True).execute()
                if auto_addresses.data:
                    addresses = [a['email_address'] for a in auto_addresses.data]
                    # Only print when addresses change
                    if addresses != previous_addresses:
                        print(f"Using database automation addresses: {addresses}")
                        previous_addresses = addresses
                else:
                    if addresses != previous_addresses:
                        print(f"Using hardcoded automation addresses: {addresses}")
                        previous_addresses = addresses
            except Exception as e:
                print(f"Could not get automation configs from DB: {e}")
            
            # Get recent emails to these addresses
            try:
                # First get the mail_recipients records
                recipients_response = supabase.table('mail_recipients').select(
                    'id, mail_id, recipient_address, created_at'
                ).gt('created_at', last_checked.isoformat()).eq('box', 'inbox').in_('recipient_address', addresses).execute()
                
                records = []
                for rec in recipients_response.data:
                    # Get the mail data separately
                    mail_response = supabase.table('mails').select(
                        'id, subject, body, sender_address, classification_level, created_at'
                    ).eq('id', rec['mail_id']).single().execute()
                    
                    if mail_response.data:
                        combined = rec.copy()
                        combined['mail'] = mail_response.data
                        records.append(combined)
                        print(f"Found mail: {mail_response.data.get('subject')} from {mail_response.data.get('sender_address')}")
                
            except Exception as e:
                print(f"Error querying mail_recipients: {e}")
                records = []
            
            if records:
                print(f"Found {len(records)} new automation emails")
                
                for record in records:
                    mail_id = record.get('mail_id')
                    if mail_id in processed_mail_ids:
                        continue
                    
                    processed_mail_ids.add(mail_id)
                    
                    mail_data = record.get('mail')
                    if not mail_data:
                        print(f"No mail data for record {mail_id}")
                        continue
                    
                    recipient = record.get('recipient_address', '')
                    print(f"Processing email from {mail_data.get('sender_address')} to {recipient} with subject: {mail_data.get('subject')}")
                    
                    # Add recipient address to mail data
                    mail_data['recipient_address'] = recipient
                    
                    # Process the automation email
                    try:
                        result = process_automation_email(mail_data)
                        if len(result) == 3:
                            success, response_msg, _ = result
                        else:
                            success, response_msg = result
                        print(f"Processing result: success={success}, msg={response_msg}")
                    except Exception as proc_error:
                        print(f"Error processing automation email: {proc_error}")
                        import traceback
                        traceback.print_exc()
                        success = False
                        response_msg = f"Erreur interne: {str(proc_error)}"
                    
                    # Send response
                    action_type = extract_action_from_subject(mail_data.get('subject', ''))
                    try:
                        send_automation_response(mail_data, response_msg, action_type)
                        print(f"Response sent to {mail_data.get('sender_address')}")
                    except Exception as resp_error:
                        print(f"Error sending response: {resp_error}")
                    
                    # Log the action (ignore errors)
                    try:
                        config = get_automation_config(recipient)
                        user_profile = get_user_from_email(mail_data.get('sender_address', ''))
                        
                        supabase.table('automation_logs').insert({
                            'config_id': config.get('id') if config else None,
                            'request_email': recipient,
                            'sender_email': mail_data.get('sender_address'),
                            'sender_user_id': user_profile.get('id') if user_profile else None,
                            'action_type': action_type,
                            'parameters': {},
                            'status': 'success' if success else 'failed',
                            'response_message': response_msg[:500] if response_msg else None
                        }).execute()
                    except Exception as e:
                        print(f"Could not log automation: {e}")  # Non-critical error
            else:
                # Debug: Check if there are ANY new emails
                try:
                    all_recent = supabase.table('mail_recipients').select(
                        '*, mail:mail_id(id, subject, sender_address, recipient_address)'
                    ).gt('mail.created_at', last_checked.isoformat()).eq('box', 'inbox').limit(5).execute()
                    if all_recent.data:
                        print(f"Recent inbox emails: {[(r.get('recipient_address'), r.get('mail', {}).get('subject')) for r in all_recent.data]}")
                except:
                    pass
            
            last_checked = now
            
            # Keep processed set manageable
            if len(processed_mail_ids) > 1000:
                processed_mail_ids = set(list(processed_mail_ids)[-500:])
                
        except Exception as e:
            print(f"Error in automation email polling: {e}")
            import traceback
            traceback.print_exc()
            await asyncio.sleep(5)


@bot.command()
async def register(ctx):
    """Deprecated prefix command — l'enregistrement passe désormais par le slash /register."""
    await ctx.send("Utilise la commande slash **/register** pour t'enregistrer dans l'organigramme militaire.")


# ============================================================
# PART 4: COMMANDS - SECURE-OFFICE
# ============================================================

@bot.event
async def on_interaction(interaction: discord.Interaction):
    """Routeur des clics sur boutons persistants (identifiés par custom_id) :
    demandes d'accréditation SECURE-OFFICE et boutons d'enregistrement
    militaire/civil du module register."""
    if interaction.type == discord.InteractionType.component:
        custom_id = interaction.data.get('custom_id')
        
        if custom_id == "submit_request":
            modal = RequestModal(interaction.guild_id)
            await interaction.response.send_modal(modal)
            
        elif custom_id == "check_status":
            server = supabase.table('discord_servers').select('id').eq('server_id', str(interaction.guild_id)).single().execute()
            
            if not server.data:
                await interaction.response.send_message("Serveur non trouvé.", ephemeral=True)
                return
            
            requests = supabase.table('accreditation_requests').select('*').eq('discord_user_id', str(interaction.user.id)).eq('discord_server_id', server.data['id']).execute()
            
            if not requests.data:
                await interaction.response.send_message("Vous n'avez aucune demande.", ephemeral=True)
                return
            
            for req in requests.data[:1]:
                embed = get_request_status_embed(req)
                await interaction.response.send_message(embed=embed, ephemeral=True)
        
        elif custom_id == "search_accreditation":
            modal = SearchAccreditationModal(interaction.guild_id)
            await interaction.response.send_modal(modal)

        elif custom_id == "mil_register_start":
            if REGISTER_INTEGRATION_AVAILABLE:
                await register_views.start_register(interaction)

        elif custom_id in ("civil_register", "civil_link", "civil_status"):
            if REGISTER_INTEGRATION_AVAILABLE:
                await register_views.handle_civil_button(interaction, custom_id)


@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    """Auto-sync grade rôles Discord (organigramme militaire)."""
    if not REGISTER_INTEGRATION_AVAILABLE or after.bot:
        return
    if before.roles == after.roles:
        return
    try:
        guild_id = str(after.guild.id)
        config = register_db.get_config(guild_id)
        if not config:
            return  # serveur non militaire
        prof = register_db.get_profile_by_discord(after.id)
        if not prof:
            return
        role_ids = {str(r.id) for r in after.roles}

        # Mode agence fédérale -> MAJ du grade MDT de l'agent (cad_profiles)
        if config.get('mode') == 'federal':
            dept_id = config.get('cad_department_id')
            if not dept_id:
                return
            agent = register_db.get_cad_agent(prof['id'], dept_id)
            if not agent:
                return
            new_grade = register_db.match_cad_grade_by_roles(dept_id, role_ids)
            if agent.get('grade_id') == new_grade:
                return
            register_db.set_agent_grade(agent['id'], new_grade)
            print(f"[auto-sync federal] {after} -> grade MDT {new_grade or 'aucun'}")
            return

        # Mode forces armées -> military_profiles
        mp = register_db.get_military_profile(prof['id'])
        if not mp:
            return
        rank, unit = register_db.resolve_rank_from_roles(guild_id, role_ids)
        new_id = rank['id'] if rank else None
        if new_id == mp.get('rank_id'):
            return  # pas de changement de grade
        mirror = config.get('mirror_to_profile', True)
        register_db.sync_military_rank(
            prof['id'], new_id, unit['id'] if unit else None, mirror,
            rank.get('name', '') if rank else '',
            unit.get('name', '') if (unit and rank) else '')
        notif = register_db.get_notification_email(prof['id'])
        if notif:
            register_db.send_grade_mail(notif, prof.get('full_name'),
                                        rank.get('name') if rank else None)
        print(f"[auto-sync] {after} -> {rank.get('name') if rank else 'aucun grade (rétrogradé)'}")
    except Exception as e:
        print(f"on_member_update auto-sync error: {e}")


@tree.command(name="accreditation", description="Système d'accréditation SECURE-OFFICE")
async def accreditation_command(interaction: discord.Interaction):
    """Aiguille l'utilisateur vers les boutons du salon dédié ou /search-accreditation."""
    await interaction.response.send_message("Utilisez les boutons dans #recherche-accréditation ou /search-accreditation pour rechercher.", ephemeral=True)


@tree.command(name="search-accreditation", description="Rechercher une accréditation par Roblox ID ou code")
async def search_accreditation_command(interaction: discord.Interaction, search_term: str):
    """Search for an accreditation by Roblox ID, code, or email."""
    
    # Check if it's a Roblox ID (numeric)
    if search_term.isdigit():
        cards = supabase.table('access_cards').select('*').eq('roblox_id', search_term).execute()
    else:
        # Search by code or notification_email
        cards = supabase.table('access_cards').select('*').or_(f'code.ilike.%{search_term}%,notification_email.ilike.%{search_term}%').execute()
    
    if not cards.data or len(cards.data) == 0:
        embed = discord.Embed(
            title="Résultat de Recherche",
            description="Aucune accréditation trouvée.",
            color=0xFFFF00
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return
    
    # Show results
    embed = discord.Embed(
        title="Résultats de Recherche",
        description=f"{len(cards.data)} résultat(s) trouvé(s) pour '{search_term}'",
        color=0x00FF00
    )
    
    for card in cards.data[:5]:
        # Statut affiché en tag texte (rendu sobre, sans emoji)
        status_txt = "Actif" if card.get('is_active', False) else "Inactif"
        embed.add_field(
            name=f"[{status_txt}] {card['code']}",
            value=f"Site: {card['site']}\nZones: {', '.join(card.get('zones', []))}\nRoblox ID: {card.get('roblox_id', 'N/A')}",
            inline=True
        )
    
    await interaction.response.send_message(embed=embed, ephemeral=True)


@tree.command(name="secure_office_status", description="Voir le statut SECURE-OFFICE")
async def secure_office_status(interaction: discord.Interaction):
    """Affiche le statut SECURE-OFFICE du serveur courant (actif/révoqué, date,
    raison éventuelle) à partir de la table discord_servers."""
    server = supabase.table('discord_servers').select('*').eq('server_id', str(interaction.guild_id)).execute()
    
    if not server.data or len(server.data) == 0:
        embed = discord.Embed(title="Serveur Non Enregistré", description="Ce serveur n'est pas enregistré. Utilisez /register_server", color=0xFF0000)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return
    
    server_data = server.data[0]
    status_color = 0x00FF00 if server_data['status'] == 'active' else 0xFF0000
    status_text = "Actif" if server_data['status'] == 'active' else "Révoqué"
    
    embed = discord.Embed(title="Statut SECURE-OFFICE", description=f"**Serveur:** {interaction.guild.name}", color=status_color)
    embed.add_field(name="Statut", value=status_text, inline=True)
    embed.add_field(name="Créé le", value=server_data['created_at'][:10], inline=True)
    
    if server_data['status'] == 'revoked':
        embed.add_field(name="Raison", value=server_data.get('revoked_reason', 'Non spécifiée'), inline=False)
    
    await interaction.response.send_message(embed=embed, ephemeral=True)


@tree.command(name="notifs", description="Choisir quelles notifications mail recevoir en DM")
async def notifs_command(interaction: discord.Interaction):
    """Panneau de préférences : couper/activer les catégories de notifs mail."""
    user_id = mail_prefs.resolve_user_id(supabase, interaction.user.id)
    if not user_id:
        await interaction.response.send_message(
            "Ton compte Discord n'est relié à aucun profil Secure Office. "
            "Utilise /register d'abord.", ephemeral=True)
        return
    disabled = mail_prefs.get_disabled_categories(supabase, user_id)
    view = mail_prefs.NotifPrefsView(supabase, user_id, disabled)
    await interaction.response.send_message(
        content=view._content(), view=view, ephemeral=True)


@tree.command(name="register_server", description="Enregistrer ce serveur Discord")
async def register_server(interaction: discord.Interaction):
    """Enregistre le serveur courant dans discord_servers (statut actif).
    SECURE-OFFICE (catégorie + salons) sera ensuite configuré automatiquement
    par la tâche de fond. Sans effet si le serveur est déjà enregistré."""
    existing = supabase.table('discord_servers').select('*').eq('server_id', str(interaction.guild_id)).execute()
    
    if existing.data:
        embed = discord.Embed(title="Serveur Déjà Enregistré", color=0xFFFF00)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        return
    
    server_data = {
        'server_id': str(interaction.guild_id),
        'server_name': interaction.guild.name,
        'status': 'active'
    }
    
    supabase.table('discord_servers').insert(server_data).execute()
    
    embed = discord.Embed(title="Serveur Enregistré", description="SECURE-OFFICE sera configuré automatiquement.", color=0x00FF00)
    await interaction.response.send_message(embed=embed, ephemeral=True)


# ============================================================
# PART 6: REGISTER CONTEST COMMANDS
# ============================================================

if CONTESTS_INTEGRATION_AVAILABLE:
    # Ajout des commandes de concours à l'arbre de commandes
    tree.add_command(create_forum_contests)
    tree.add_command(update_contests)
    tree.add_command(list_contests)
    tree.add_command(contest_info)
    tree.add_command(contest_stats)
    print('Contest commands registered successfully!')

if REGISTER_INTEGRATION_AVAILABLE:
    # Ajout des commandes /register (organigramme militaire).
    # guild_only=True : elles nécessitent un serveur -> ne s'affichent pas en DM.
    _register_cmds = [
        register_cmd, register_config_cmd, map_rank_cmd, map_rank_list_cmd,
        map_rank_remove_cmd, notif_email_cmd, register_panel_cmd, sync_all_cmd,
        resync_all_cmd, register_all_cmd, dm_preset_cmd, map_mdt_grade_cmd,
        map_mdt_grade_list_cmd, map_mdt_grade_remove_cmd, civil_panel_cmd,
        create_person_cmd, my_persons_cmd,
    ]
    for _c in _register_cmds:
        try:
            _c.guild_only = True
        except Exception:
            pass
        tree.add_command(_c)
    print('Register (military) commands registered successfully!')


# ============================================================
# RUN BOT
# ============================================================

if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
