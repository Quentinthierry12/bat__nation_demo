"""
Préférences de notification mail : classification + filtrage + UI /notifs.

Chaque mail de Secure Office est rangé dans une catégorie d'après son expéditeur
et son sujet (cf. BankService.js, FinanceMailService.js). L'utilisateur peut
couper certaines catégories via la commande Discord /notifs ; ses choix sont
stockés dans la table discord_mail_prefs (partagée avec le web Secure Bank).

Modèle OPT-OUT : par défaut tout est délivré. La catégorie "other" (candidatures,
concours, mails perso) est toujours délivrée et n'est pas désactivable.
"""

import discord

# Catégories désactivables (id -> label affiché). MÊME liste que côté web.
CATEGORIES = {
    "bank_transfer":   "Virements bancaires",
    "bank_loan":       "Prêts",
    "finance_trade":   "Bourse (achats / ventes)",
    "finance_account": "Compte finance",
    "tax":             "Fisc (déclarations)",
}


def classify_mail(sender: str, subject: str) -> str:
    """Range un mail dans une catégorie d'après son expéditeur + sujet."""
    s = (sender or "").lower()
    subj = (subject or "").lower()

    # Fisc — préfixe [FISC]
    if subj.startswith("[fisc]") or "fisc" in s:
        return "tax"

    # Banque — banking-noreply / [SECURE BANK]
    if "banking-noreply" in s or "[secure bank]" in subj or "[bank]" in subj:
        if any(k in subj for k in ("prêt", "pret", "loan")):
            return "bank_loan"
        return "bank_transfer"  # virement, réception de fonds, etc.

    # Finance — finance-noreply / [FINANCE]
    if "finance-noreply" in s or "[finance]" in subj:
        if "compte" in subj:
            return "finance_account"
        return "finance_trade"  # achat / vente

    return "other"  # toujours délivré


def get_disabled_categories(supabase, user_id: str) -> set:
    """Catégories coupées pour un utilisateur (set vide si aucune / erreur)."""
    if not user_id:
        return set()
    try:
        resp = (supabase.table("discord_mail_prefs")
                .select("disabled_categories")
                .eq("user_id", user_id)
                .maybe_single()
                .execute())
        if resp and resp.data:
            return set(resp.data.get("disabled_categories") or [])
    except Exception as e:
        print(f"[mail_prefs] lecture prefs échouée pour {user_id}: {e}")
    return set()


def _set_disabled_categories(supabase, user_id: str, disabled: set):
    """Upsert de la liste des catégories coupées."""
    supabase.table("discord_mail_prefs").upsert({
        "user_id": user_id,
        "disabled_categories": sorted(disabled),
    }).execute()


def resolve_user_id(supabase, discord_id: int):
    """profiles.id à partir d'un discord_id, ou None si non relié."""
    try:
        resp = (supabase.table("profiles")
                .select("id")
                .eq("discord_id", str(discord_id))
                .maybe_single()
                .execute())
        if resp and resp.data:
            return resp.data["id"]
    except Exception as e:
        print(f"[mail_prefs] resolve_user_id {discord_id}: {e}")
    return None


class NotifPrefsView(discord.ui.View):
    """Boutons à bascule (un par catégorie) — vert = reçu, gris = coupé."""

    def __init__(self, supabase, user_id: str, disabled: set):
        super().__init__(timeout=180)
        self.supabase = supabase
        self.user_id = user_id
        self.disabled = set(disabled)
        self._build_buttons()

    def _build_buttons(self):
        """(Re)construit un bouton par catégorie, coloré selon l'état activé/coupé."""
        self.clear_items()
        for cat_id, label in CATEGORIES.items():
            on = cat_id not in self.disabled
            btn = discord.ui.Button(
                label=label,
                style=discord.ButtonStyle.success if on else discord.ButtonStyle.secondary,
                custom_id=cat_id,
            )
            btn.callback = self._make_callback(cat_id)
            self.add_item(btn)

    def _make_callback(self, cat_id: str):
        """Fabrique le handler de clic d'un bouton : bascule la catégorie,
        persiste en base, puis met à jour le message."""
        async def callback(interaction: discord.Interaction):
            # Bascule la catégorie puis persiste.
            if cat_id in self.disabled:
                self.disabled.discard(cat_id)
            else:
                self.disabled.add(cat_id)
            try:
                _set_disabled_categories(self.supabase, self.user_id, self.disabled)
            except Exception as e:
                await interaction.response.send_message(
                    f"Échec de l'enregistrement : {e}", ephemeral=True)
                return
            self._build_buttons()
            await interaction.response.edit_message(
                content=self._content(), view=self)
        return callback

    def _content(self) -> str:
        """Texte récapitulatif affiché au-dessus des boutons (état de chaque catégorie)."""
        lines = ["**Préférences de notifications mail**",
                 "Clique pour activer/couper une catégorie. "
                 "Vert = reçu en DM · Gris = coupé.\n"]
        for cat_id, label in CATEGORIES.items():
            state = "reçu" if cat_id not in self.disabled else "coupé"
            lines.append(f"{label} — {state}")
        return "\n".join(lines)
