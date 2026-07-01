# Discord Register — Context Module
# Fournit l'accès aux instances supabase et bot pour le module /register.
# Doit être initialisé par bot.py au démarrage.

supabase = None
bot = None


def init(supabase_client, bot_instance):
    """Initialise le contexte avec les instances Supabase et Bot."""
    global supabase, bot
    supabase = supabase_client
    bot = bot_instance
    print("Discord Register integration context initialized.")
