"""
Test rapide du rendu image d'un mail, SANS lancer le bot Discord.

Usage :
    cd bot
    python test_mail_render.py

Génère un fichier test_mail.png dans le dossier bot/ à partir d'un template
exemple (invitation concours). Sert à valider sur Windows/Pi le rendu emoji,
le fond sombre et la mise en page avant de déployer.
"""

from dotenv import load_dotenv
load_dotenv()

import mail_render

# Template d'exemple inspiré de secureMail.ts (HTML inline, fond sombre, emoji).
SAMPLE = (
    '<div style="padding:20px;background:#0f1117;color:#e5e7eb;'
    "font-family:Segoe UI,Arial,sans-serif;border-radius:12px;"
    'border:1px solid #1f2937;max-width:600px;margin:0 auto;">'
    '<h2 style="color:#6366f1;margin-top:0;font-size:22px;'
    'border-bottom:1px solid #1f2937;padding-bottom:14px;">✅ Invitation Concours</h2>'
    '<div style="margin-top:18px;line-height:1.7;color:#e5e7eb;font-size:14px;">'
    '<p>Bonjour <strong style="color:#a5b4fc">Agent Test</strong>,</p>'
    "<p>Vous avez été invité(e) à participer au concours suivant :</p>"
    '<div style="background:#111827;border:1px solid #1f2937;border-radius:10px;'
    'padding:14px 18px;margin:16px 0;">'
    '<table style="width:100%;border-collapse:collapse;font-size:13px;">'
    '<tr><td style="color:#9ca3af;padding:4px 16px 4px 0;">Concours</td>'
    '<td style="color:#e5e7eb;font-weight:600;">Concours interne 2026</td></tr>'
    '<tr><td style="color:#9ca3af;padding:4px 16px 4px 0;">Durée</td>'
    '<td style="color:#e5e7eb;">60 minutes maximum</td></tr></table></div>'
    '<a href="#" style="display:inline-block;background:#6366f1;color:#fff;'
    "text-decoration:none;padding:11px 20px;border-radius:8px;font-weight:600;"
    'font-size:14px;margin:14px 0;">Accéder au concours</a></div>'
    '<div style="margin-top:28px;padding-top:14px;border-top:1px solid #1f2937;">'
    '<p style="color:#9ca3af;font-size:12px;margin:0;">Secure Concours · '
    "concours.quentinthierry.fr</p></div></div>"
)

print("wkhtmltoimage disponible :", mail_render.is_available())

png = mail_render.render_mail_png(SAMPLE)
if png:
    with open("test_mail.png", "wb") as f:
        f.write(png)
    print(f"OK -> test_mail.png généré ({len(png)} octets). Ouvre-le pour vérifier.")
else:
    print("ÉCHEC : rendu indisponible. Vérifie l'install wkhtmltoimage + "
          "WKHTMLTOIMAGE_PATH dans .env (voir messages ci-dessus).")
