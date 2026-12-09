"""The slash commands, as Discord sees them (what they do: commands.py).

They are registered on the configured server only (no global command), at
start-up. The bot needs the "applications.commands" scope for that, given
when it is invited (see the README).
"""

import asyncio
import logging
from typing import Any, Callable, Optional

import discord
from discord import app_commands

from . import commands, store
from .embeds import FOOTER, GREEN, _hex_color

log = logging.getLogger("aide.bot")

DIMENSION_CHOICES = [
    app_commands.Choice(name="Overworld", value="overworld"),
    app_commands.Choice(name="Nether", value="nether"),
    app_commands.Choice(name="End", value="end"),
]
STATUS_CHOICES = [
    app_commands.Choice(name="Perturbé", value="DISRUPTED"),
    app_commands.Choice(name="Travaux", value="WORKS"),
    app_commands.Choice(name="Fermé", value="CLOSED"),
]
ON_OFF_CHOICES = [
    app_commands.Choice(name="on", value="on"),
    app_commands.Choice(name="off", value="off"),
]
WHERE_CHOICES = [
    app_commands.Choice(name="En message privé Discord", value="discord"),
    app_commands.Choice(name="Sur le site", value="site"),
]
OFFER_TYPE_CHOICES = [
    app_commands.Choice(name="Vente", value="SELL"),
    app_commands.Choice(name="Achat", value="BUY"),
]
OWNER_CHOICES = [
    app_commands.Choice(name="Moi", value="me"),
    app_commands.Choice(name="Ma faction", value="faction"),
]
SCOPE_CHOICES = [
    app_commands.Choice(name="Faction (la vôtre)", value="faction"),
    app_commands.Choice(name="Serveur (admins)", value="serveur"),
]

# Discord's limit on a text field of a form
FORM_TEXT_MAX = 4000

NOT_HERE = "Ces commandes ne fonctionnent que sur le serveur Discord de Cube Crusader."


def _with_session(
    make_session: store.SessionFactory, run: Callable[..., Any], *args: Any
) -> Any:
    session = make_session()
    try:
        return run(session, *args)
    finally:
        session.close()


def to_message(reply: commands.Reply) -> dict[str, Any]:
    """The arguments of send_message / followup.send for a reply."""
    message: dict[str, Any] = {
        "ephemeral": not reply.public,
        "allowed_mentions": discord.AllowedMentions.none(),
    }
    if reply.title is None:
        message["content"] = reply.text
        return message
    embed = discord.Embed(
        title=reply.title[:256],
        description=reply.text[:4096] or None,
        url=reply.url,
        color=_hex_color(reply.color) or GREEN,
    )
    for name, value in reply.fields:
        embed.add_field(name=name[:256], value=value[:1024], inline=False)
    if reply.thumbnail:
        embed.set_thumbnail(url=reply.thumbnail)
    embed.set_footer(text=FOOTER)
    message["embed"] = embed
    return message


class AnnouncementForm(discord.ui.Modal):
    """Title and text of an announcement (a form: the text may hold lines)."""

    def __init__(self, bot: "SlashCommands", scope: str) -> None:
        super().__init__(
            title=("Annonce du serveur" if scope == "serveur" else "Annonce de faction")
        )
        self.bot = bot
        self.scope = scope
        self.headline = discord.ui.TextInput(
            label="Titre", max_length=120, placeholder="Titre de l'annonce"
        )
        self.body = discord.ui.TextInput(
            label="Texte (Markdown)",
            style=discord.TextStyle.paragraph,
            max_length=FORM_TEXT_MAX,
        )
        self.add_item(self.headline)
        self.add_item(self.body)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        reply = await self.bot.run(
            commands.post_announcement,
            self.bot.site_url,
            interaction.user.id,
            self.scope,
            self.headline.value,
            self.body.value,
        )
        await interaction.followup.send(**to_message(reply))


class OfferConfirm(discord.ui.View):
    """Publier / Annuler under the summary of an offer, for the person who
    ran /offre only (the summary is visible of them alone). Kept in memory:
    after 5 minutes, or a restart of the bot, run /offre again."""

    def __init__(self, bot: "SlashCommands", draft: commands.OfferDraft) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.draft = draft

    @discord.ui.button(label="Publier", style=discord.ButtonStyle.success)
    async def publish(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await interaction.response.edit_message(view=None)
        reply = await self.bot.run(
            commands.publish_offer,
            self.bot.site_url,
            interaction.user.id,
            self.draft,
        )
        await interaction.followup.send(**to_message(reply))

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await interaction.response.edit_message(
            content="Offre abandonnée.", embed=None, view=None
        )


class AcceptQuantity(discord.ui.Modal):
    """The last step of accepting an offer: how many (the confirmation)."""

    def __init__(
        self, bot: "SlashCommands", offer_id: int, for_faction: bool, remaining: int
    ) -> None:
        super().__init__(
            title=(
                f"Offre n° {offer_id} pour "
                + ("votre faction" if for_faction else "vous")
            )[:45]
        )
        self.bot = bot
        self.offer_id = offer_id
        self.for_faction = for_faction
        self.quantity = discord.ui.TextInput(
            label=f"Quantité (au plus {remaining})"[:45],
            default=str(remaining),
            max_length=10,
        )
        self.add_item(self.quantity)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=True)
        reply = await self.bot.run(
            commands.accept_offer,
            self.bot.site_url,
            interaction.user.id,
            self.offer_id,
            self.for_faction,
            self.quantity.value,
        )
        await interaction.followup.send(**to_message(reply))


class AcceptChoice(discord.ui.View):
    """For whom an offer is accepted (only the choices the caller has)."""

    def __init__(
        self, bot: "SlashCommands", offer_id: int, options: commands.AcceptOptions
    ) -> None:
        super().__init__(timeout=300)
        for for_faction, label, allowed in (
            (False, "Pour moi", options.for_me),
            (True, "Pour ma faction", options.for_faction),
        ):
            if not allowed:
                continue
            button = discord.ui.Button(label=label, style=discord.ButtonStyle.primary)
            button.callback = self._opener(
                bot, offer_id, for_faction, options.remaining
            )
            self.add_item(button)

    def _opener(
        self, bot: "SlashCommands", offer_id: int, for_faction: bool, remaining: int
    ) -> Callable[[discord.Interaction], Any]:
        async def open_form(interaction: discord.Interaction) -> None:
            await interaction.response.send_modal(
                AcceptQuantity(bot, offer_id, for_faction, remaining)
            )

        return open_form


class SlashCommands:
    """Builds the commands on `tree`, for the server `guild_id`."""

    def __init__(
        self,
        tree: app_commands.CommandTree,
        make_session: store.SessionFactory,
        site_url: str,
        guild_id: int,
    ) -> None:
        self.tree = tree
        self.make_session = make_session
        self.site_url = site_url
        self.guild = discord.Object(id=guild_id)
        self._register()

    async def run(self, function: Callable[..., Any], *args: Any) -> Any:
        return await asyncio.to_thread(
            _with_session, self.make_session, function, *args
        )

    def _here(self, interaction: discord.Interaction) -> bool:
        return interaction.guild_id == self.guild.id

    async def _answer(
        self, interaction: discord.Interaction, reply: commands.Reply
    ) -> None:
        await interaction.response.send_message(**to_message(reply))

    async def on_button(self, interaction: discord.Interaction, custom_id: str) -> None:
        """A click on a button of the bot's messages: Accepter under a public
        offer, Accepter / Refuser under a join request."""
        offer_id = commands.parse_offer_button(custom_id)
        if offer_id is not None and self._here(interaction):
            options = await self.run(
                commands.offer_to_accept,
                self.site_url,
                interaction.user.id,
                offer_id,
            )
            message = to_message(options.reply)
            if options.for_me or options.for_faction:
                message["view"] = AcceptChoice(self, offer_id, options)
            await interaction.response.send_message(**message)
            return
        parsed = commands.parse_join_button(custom_id)
        if parsed is None or not self._here(interaction):
            await interaction.response.send_message("Bouton inconnu.", ephemeral=True)
            return
        request_id, accept = parsed
        await interaction.response.defer(ephemeral=True, thinking=True)
        decision = await self.run(
            commands.answer_join_request,
            self.site_url,
            interaction.user.id,
            request_id,
            accept,
        )
        if decision.outcome and interaction.message is not None:
            embeds = interaction.message.embeds[:1]
            if embeds:
                embeds[0].add_field(name="Décision", value=decision.outcome)
            try:
                await interaction.message.edit(
                    embeds=embeds,
                    view=None,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                log.warning("Could not settle the message of a join request")
        await interaction.followup.send(**to_message(decision.reply))

    async def sync(self) -> None:
        """Send the list of commands to Discord (for this server only)."""
        synced = await self.tree.sync(guild=self.guild)
        log.info("%s slash command(s) registered", len(synced))

    def _register(self) -> None:
        tree, guild = self.tree, self.guild

        @tree.command(
            name="carte", description="Lien vers une position de la carte", guild=guild
        )
        @app_commands.describe(
            x="Coordonnée X",
            z="Coordonnée Z",
            dimension="Overworld par défaut",
            nom="Nom affiché sur la carte (facultatif)",
        )
        @app_commands.choices(dimension=DIMENSION_CHOICES)
        async def carte(
            interaction: discord.Interaction,
            x: app_commands.Range[int, -30_000_000, 30_000_000],
            z: app_commands.Range[int, -30_000_000, 30_000_000],
            dimension: Optional[app_commands.Choice[str]] = None,
            nom: Optional[app_commands.Range[str, 1, 60]] = None,
        ) -> None:
            reply = commands.map_link(
                self.site_url,
                x,
                z,
                dimension.value if dimension else "overworld",
                nom,
            )
            await self._answer(interaction, reply)

        async def line_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            choices = await self.run(commands.line_choices, current)
            return [app_commands.Choice(name=n, value=c) for n, c in choices]

        @tree.command(
            name="ligne", description="État d'une ligne du réseau ferré", guild=guild
        )
        @app_commands.describe(ligne="Code de la ligne")
        @app_commands.autocomplete(ligne=line_autocomplete)
        async def ligne(
            interaction: discord.Interaction, ligne: app_commands.Range[str, 1, 20]
        ) -> None:
            reply = await self.run(commands.line_state, self.site_url, ligne)
            await self._answer(interaction, reply)

        async def station_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            choices = await self.run(commands.station_choices, current)
            return [app_commands.Choice(name=n, value=v) for n, v in choices]

        @tree.command(
            name="itineraire",
            description="Trajet en train entre deux gares",
            guild=guild,
        )
        @app_commands.describe(depart="Gare de départ", arrivee="Gare d'arrivée")
        @app_commands.autocomplete(
            depart=station_autocomplete, arrivee=station_autocomplete
        )
        async def itineraire(
            interaction: discord.Interaction,
            depart: app_commands.Range[str, 1, 60],
            arrivee: app_commands.Range[str, 1, 60],
        ) -> None:
            reply = await self.run(commands.route_plan, self.site_url, depart, arrivee)
            await self._answer(interaction, reply)

        async def faction_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            choices = await self.run(commands.faction_choices, current)
            return [app_commands.Choice(name=n, value=v) for n, v in choices]

        @tree.command(name="faction", description="Fiche d'une faction", guild=guild)
        @app_commands.describe(faction="Nom de la faction")
        @app_commands.autocomplete(faction=faction_autocomplete)
        async def faction(
            interaction: discord.Interaction,
            faction: app_commands.Range[str, 1, 100],
        ) -> None:
            reply = await self.run(commands.faction_card, self.site_url, faction)
            await self._answer(interaction, reply)

        async def user_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            choices = await self.run(commands.user_choices, current)
            return [app_commands.Choice(name=n, value=v) for n, v in choices]

        @tree.command(
            name="profil",
            description="Profil d'un joueur sur le site (le vôtre par défaut)",
            guild=guild,
        )
        @app_commands.describe(
            joueur="Nom sur le site", membre="Ou un membre Discord qui a lié son compte"
        )
        @app_commands.autocomplete(joueur=user_autocomplete)
        async def profil(
            interaction: discord.Interaction,
            joueur: Optional[app_commands.Range[str, 1, 50]] = None,
            membre: Optional[discord.User] = None,
        ) -> None:
            reply = await self.run(
                commands.profile_card,
                self.site_url,
                interaction.user.id,
                joueur,
                membre.id if membre else None,
            )
            await self._answer(interaction, reply)

        @tree.context_menu(name="Ouvrir sur la carte", guild=guild)
        async def open_on_map(
            interaction: discord.Interaction, message: discord.Message
        ) -> None:
            # Only the message clicked on is read (content of interactions is
            # sent without the privileged intent)
            reply = commands.map_link_in_message(self.site_url, message.content)
            await self._answer(interaction, reply)

        @tree.command(
            name="offres",
            description="Les dernières offres publiques du marché",
            guild=guild,
        )
        async def offres(interaction: discord.Interaction) -> None:
            reply = await self.run(commands.recent_offers, self.site_url)
            await self._answer(interaction, reply)

        @tree.command(
            name="lier",
            description="Lier son compte Discord au site (ou voir à quel compte)",
            guild=guild,
        )
        async def lier(interaction: discord.Interaction) -> None:
            reply = await self.run(
                commands.link_info, self.site_url, interaction.user.id
            )
            await self._answer(interaction, reply)

        @tree.command(
            name="annonce",
            description="Publier une annonce sur le site (compte lié requis)",
            guild=guild,
        )
        @app_commands.describe(portee="Pour votre faction, ou pour tout le serveur")
        @app_commands.choices(portee=SCOPE_CHOICES)
        async def annonce(
            interaction: discord.Interaction, portee: app_commands.Choice[str]
        ) -> None:
            if not self._here(interaction):
                await interaction.response.send_message(NOT_HERE, ephemeral=True)
                return
            # Refused before the form, not after the text is typed
            refusal = await self.run(
                commands.check_announcement,
                self.site_url,
                interaction.user.id,
                portee.value,
            )
            if refusal:
                await self._answer(interaction, refusal)
                return
            await interaction.response.send_modal(AnnouncementForm(self, portee.value))

        @tree.command(
            name="perturbation",
            description="Publier un avis sur une ligne (compte lié requis)",
            guild=guild,
        )
        @app_commands.describe(
            ligne="Code de la ligne",
            etat="État de la ligne",
            message="Ce que les voyageurs doivent savoir",
            heures="Durée en heures (sans limite si vide)",
        )
        @app_commands.choices(etat=STATUS_CHOICES)
        @app_commands.autocomplete(ligne=line_autocomplete)
        async def perturbation(
            interaction: discord.Interaction,
            ligne: app_commands.Range[str, 1, 20],
            etat: app_commands.Choice[str],
            message: app_commands.Range[str, 1, 1000],
            heures: Optional[app_commands.Range[int, 1, 720]] = None,
        ) -> None:
            if not self._here(interaction):
                await interaction.response.send_message(NOT_HERE, ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True, thinking=True)
            reply = await self.run(
                commands.post_disruption,
                self.site_url,
                interaction.user.id,
                ligne,
                etat.value,
                message,
                heures,
            )
            await interaction.followup.send(**to_message(reply))

        @tree.command(
            name="retour-normal",
            description="Clore les avis en cours d'une ligne (compte lié requis)",
            guild=guild,
        )
        @app_commands.describe(ligne="Code de la ligne")
        @app_commands.autocomplete(ligne=line_autocomplete)
        async def retour_normal(
            interaction: discord.Interaction, ligne: app_commands.Range[str, 1, 20]
        ) -> None:
            if not self._here(interaction):
                await interaction.response.send_message(NOT_HERE, ephemeral=True)
                return
            await interaction.response.defer(ephemeral=True, thinking=True)
            reply = await self.run(
                commands.end_disruption, self.site_url, interaction.user.id, ligne
            )
            await interaction.followup.send(**to_message(reply))

        async def kind_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return [
                app_commands.Choice(name=n, value=v)
                for n, v in commands.notification_choices(current)
            ]

        @tree.command(
            name="notification",
            description="Vos notifications : les voir, ou en activer / couper une",
            guild=guild,
        )
        @app_commands.describe(
            type="Le type de notification (vide : voir vos réglages)",
            etat="on ou off",
            ou="En message privé (par défaut) ou sur le site",
        )
        @app_commands.autocomplete(type=kind_autocomplete)
        @app_commands.choices(etat=ON_OFF_CHOICES, ou=WHERE_CHOICES)
        async def notification(
            interaction: discord.Interaction,
            type: Optional[app_commands.Range[str, 1, 30]] = None,
            etat: Optional[app_commands.Choice[str]] = None,
            ou: Optional[app_commands.Choice[str]] = None,
        ) -> None:
            if type is None or etat is None:
                reply = await self.run(
                    commands.notification_list, self.site_url, interaction.user.id
                )
            else:
                reply = await self.run(
                    commands.notification_set,
                    self.site_url,
                    interaction.user.id,
                    type,
                    etat.value == "on",
                    ou.value if ou else "discord",
                )
            await self._answer(interaction, reply)

        alert_group = app_commands.Group(
            name="alerte", description="Vos alertes sur les nouvelles offres du marché"
        )

        async def currency_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            found = await self.run(commands.currency_choices, current)
            return [app_commands.Choice(name=n, value=v) for n, v in found]

        async def alert_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            found = await self.run(commands.alert_choices, interaction.user.id, current)
            return [app_commands.Choice(name=n, value=v) for n, v in found]

        @alert_group.command(name="liste", description="Voir vos alertes")
        async def alerte_liste(interaction: discord.Interaction) -> None:
            reply = await self.run(
                commands.alert_list, self.site_url, interaction.user.id
            )
            await self._answer(interaction, reply)

        @alert_group.command(
            name="ajouter",
            description="Être prévenu quand une offre correspond à un mot-clé",
        )
        @app_commands.describe(
            mot_cle="Mot cherché dans l'objet des offres (ex. : fer)",
            type="Vente, achat, ou les deux (vide)",
            monnaie="Seulement les offres dans cette monnaie (facultatif)",
        )
        @app_commands.choices(type=OFFER_TYPE_CHOICES)
        @app_commands.autocomplete(monnaie=currency_autocomplete)
        async def alerte_ajouter(
            interaction: discord.Interaction,
            mot_cle: app_commands.Range[str, 1, 100],
            type: Optional[app_commands.Choice[str]] = None,
            monnaie: Optional[app_commands.Range[str, 1, 100]] = None,
        ) -> None:
            reply = await self.run(
                commands.alert_add,
                self.site_url,
                interaction.user.id,
                mot_cle,
                type.value if type else None,
                monnaie,
            )
            await self._answer(interaction, reply)

        @alert_group.command(
            name="supprimer", description="Supprimer une de vos alertes"
        )
        @app_commands.describe(alerte="L'alerte à supprimer")
        @app_commands.autocomplete(alerte=alert_autocomplete)
        async def alerte_supprimer(
            interaction: discord.Interaction,
            alerte: app_commands.Range[str, 1, 20],
        ) -> None:
            reply = await self.run(
                commands.alert_delete, self.site_url, interaction.user.id, alerte
            )
            await self._answer(interaction, reply)

        tree.add_command(alert_group, guild=guild)

        @tree.command(
            name="offre",
            description="Publier une offre sur le marché (avec confirmation)",
            guild=guild,
        )
        @app_commands.describe(
            type="Vente ou achat",
            objet="Ce qui est vendu ou acheté",
            quantite="Combien",
            prix="Prix à l'unité",
            monnaie="La monnaie du prix",
            au_nom_de="Vous (par défaut) ou votre faction",
            jours="Expire dans ce nombre de jours (facultatif)",
        )
        @app_commands.choices(type=OFFER_TYPE_CHOICES, au_nom_de=OWNER_CHOICES)
        @app_commands.autocomplete(monnaie=currency_autocomplete)
        async def offre(
            interaction: discord.Interaction,
            type: app_commands.Choice[str],
            objet: app_commands.Range[str, 1, 255],
            quantite: app_commands.Range[int, 1, 2_147_483_647],
            prix: app_commands.Range[float, 0.0001, 1_000_000_000_000.0],
            monnaie: app_commands.Range[str, 1, 100],
            au_nom_de: Optional[app_commands.Choice[str]] = None,
            jours: Optional[app_commands.Range[int, 1, 365]] = None,
        ) -> None:
            if not self._here(interaction):
                await interaction.response.send_message(NOT_HERE, ephemeral=True)
                return
            draft = commands.OfferDraft(
                offer_type=type.value,
                item=objet,
                quantity=quantite,
                price=prix,
                currency=monnaie,
                for_faction=bool(au_nom_de and au_nom_de.value == "faction"),
                days=jours,
            )
            check = await self.run(
                commands.check_offer, self.site_url, interaction.user.id, draft
            )
            message = to_message(check.reply)
            if check.offer is not None:
                message["view"] = OfferConfirm(self, draft)
            await interaction.response.send_message(**message)
