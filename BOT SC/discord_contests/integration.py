# Discord Contests Integration - Context Module
# Fournit l'accès aux instances supabase et bot pour les modules d'intégration
# Ce module doit être initialisé par bot.py lors du démarrage

supabase = None
bot = None

def init(supabase_client, bot_instance):
    """
    Initialise le contexte avec les instances Supabase et Bot.
    Doit être appelé depuis bot.py après l'initialisation.
    
    Args:
        supabase_client: Client Supabase initialisé
        bot_instance: Instance du bot Discord
    """
    global supabase, bot
    supabase = supabase_client
    bot = bot_instance
    print("Discord Contests integration context initialized.")
