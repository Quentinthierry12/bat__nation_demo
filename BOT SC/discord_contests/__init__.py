# Discord Contests Integration
# Package pour l'intégration des concours sécurisés avec Discord

from .integration import init, supabase, bot
from .utils import (
    format_contest_embed,
    format_questions_embed,
    format_participants_embed,
    is_contest_active,
    should_create_thread
)
from .database import (
    get_guild_contest_config,
    get_active_contests,
    get_contest_candidates_count,
    get_contest_questions_count
)

__all__ = [
    'init',
    'supabase',
    'bot',
    'format_contest_embed',
    'format_questions_embed',
    'format_participants_embed',
    'is_contest_active',
    'should_create_thread',
    'get_guild_contest_config',
    'get_active_contests',
    'get_contest_candidates_count',
    'get_contest_questions_count'
]
