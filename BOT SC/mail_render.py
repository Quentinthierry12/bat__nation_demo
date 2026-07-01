"""
Rendu d'un mail HTML en image PNG (mode "image" du système de mail Discord).

Pourquoi : les templates Secure Office (cf. secureMail.ts) sont du HTML inline
"old-school" (divs stylés, tables, border-radius, rgba) sur fond sombre. Un embed
Discord aplatit tout en texte ; rendre une image redonne la vraie mise en page.

Moteur : wkhtmltoimage (paquet `wkhtmltopdf`), piloté via `imgkit`. Léger et dispo
en ARM via apt -> adapté au Raspberry Pi. Installation sur le Pi :
    sudo apt install wkhtmltopdf fonts-noto-color-emoji
    pip install imgkit

Sécurité : le HTML provient d'utilisateurs -> on désactive le JavaScript et l'accès
aux fichiers locaux au rendu. (cf. mémoire mail-body-newline-gotcha)

Robustesse : si imgkit/wkhtmltoimage est absent ou échoue, render_mail_png renvoie
None et l'appelant retombe sur l'embed texte classique -> le bot ne casse jamais.
"""

import io
import os

# Chemin explicite vers wkhtmltoimage(.exe). Utile sur Windows où le binaire
# n'est pas dans le PATH (ex: C:\Program Files\wkhtmltopdf\bin\wkhtmltoimage.exe).
# Laisser vide sous Linux/Pi si le paquet apt l'a déjà mis dans le PATH.
_WKHTMLTOIMAGE_PATH = (os.getenv('WKHTMLTOIMAGE_PATH') or '').strip()


def _config():
    """Config imgkit : pointe sur le binaire explicite SI WKHTMLTOIMAGE_PATH existe
    réellement sur disque (sinon on ignore — ex: chemin Windows recopié sur Linux)
    et on laisse imgkit chercher wkhtmltoimage dans le PATH."""
    import imgkit
    if _WKHTMLTOIMAGE_PATH and os.path.isfile(_WKHTMLTOIMAGE_PATH):
        return imgkit.config(wkhtmltoimage=_WKHTMLTOIMAGE_PATH)
    return imgkit.config()


# Largeur de la carte mail (max-width:600px dans wrapHtml + marge) -> rendu net.
_RENDER_WIDTH = 640

# Enveloppe sombre : sans <body> coloré, wkhtmltoimage rend une marge blanche
# autour de la carte #0f1117. On force donc le fond et on centre la carte.
_HTML_SHELL = """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
  html,body{{margin:0;padding:24px;background:#0f1117;
            font-family:'Segoe UI',Arial,sans-serif;}}
</style></head>
<body>{body}</body></html>"""

_IMGKIT_OPTIONS = {
    "format": "png",
    "width": _RENDER_WIDTH,
    "encoding": "UTF-8",
    "quality": 94,
    "quiet": "",
    "disable-javascript": "",          # pas de JS dans un mail non fiable
    "disable-local-file-access": "",   # pas d'accès fichiers locaux
    "load-error-handling": "ignore",   # une image distante KO ne casse pas le rendu
}


def is_available() -> bool:
    """True si imgkit et le binaire wkhtmltoimage sont installés."""
    try:
        import imgkit  # noqa: F401
        cfg = _config()
        cfg.get_wkhtmltoimage()  # lève si le binaire est introuvable
        return True
    except Exception:
        return False


def render_mail_png(html_body: str) -> bytes | None:
    """
    Rend le corps HTML d'un mail en PNG. Renvoie les octets PNG, ou None si le
    rendu est indisponible / échoue (l'appelant doit alors retomber sur l'embed).
    """
    if not html_body:
        return None
    try:
        import imgkit
        full_html = _HTML_SHELL.format(body=html_body)
        png = imgkit.from_string(
            full_html, False, options=_IMGKIT_OPTIONS, config=_config())
        return png if png else None
    except Exception as e:
        print(f"[mail_render] rendu image échoué -> fallback embed : {e}")
        return None


def render_mail_file(html_body: str, filename: str = "mail.png"):
    """
    Confort : renvoie un discord.File prêt à envoyer, ou None si rendu indisponible.
    """
    png = render_mail_png(html_body)
    if not png:
        return None
    import discord
    return discord.File(io.BytesIO(png), filename=filename)
