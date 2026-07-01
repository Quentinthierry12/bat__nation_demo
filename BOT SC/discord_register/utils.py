# Discord Register — Utils
# Génération d'adresse email à partir du format de département MDT.

import re
import unicodedata


# Constantes de l'étape OAuth (étape 1 du wizard)
LOGIN_URL = "https://secureoffice.quentinthierry.fr/login"
MDT_URL = "https://secureoffice.quentinthierry.fr/mdt"


def slugify(value: str) -> str:
    """Minuscule, sans accents, sans espaces ni caractères spéciaux."""
    if not value:
        return ""
    # Décompose les accents puis retire les diacritiques
    value = unicodedata.normalize('NFKD', value)
    value = value.encode('ascii', 'ignore').decode('ascii')
    value = value.lower().strip()
    # Garde lettres/chiffres/point/tiret, remplace le reste par rien
    value = re.sub(r'[^a-z0-9.\-]+', '', value)
    return value


def render_email_local(email_format: str, prenom: str, nom: str,
                       badge: str = "", callsign: str = "") -> str:
    """
    Remplace les tokens du format email MDT.
    Tokens supportés : {callsign} {badge} {prenom} {nom} {prenom_initial}
    Ex : '{prenom}.{nom}' + ('John', 'Doe') -> 'john.doe'
    """
    fmt = email_format or "{callsign}"
    p = slugify(prenom)
    n = slugify(nom)
    tokens = {
        "{prenom_initial}": p[:1],
        "{prenom}": p,
        "{nom}": n,
        "{callsign}": slugify(callsign),
        "{badge}": slugify(badge),
    }
    # Remplace les tokens les plus longs d'abord (sécurité)
    for token in sorted(tokens, key=len, reverse=True):
        fmt = fmt.replace(token, tokens[token])
    # Nettoyage final : pas d'espace résiduel
    return slugify(fmt)


def build_email(email_format: str, email_domain: str, prenom: str, nom: str,
                badge: str = "", callsign: str = "") -> str:
    """Construit l'adresse complète local@domaine (sans vérif d'unicité)."""
    local = render_email_local(email_format, prenom, nom, badge, callsign)
    domain = (email_domain or "").strip().lstrip('@')
    return f"{local}@{domain}"


def is_valid_badge(badge: str) -> bool:
    """Badge MDT = exactement 6 chiffres."""
    return bool(badge) and bool(re.fullmatch(r'[0-9]{6}', badge.strip()))
