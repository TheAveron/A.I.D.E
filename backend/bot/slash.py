"""The slash commands, as Discord sees them. What they do is the site's
business (app/discord_commands.py): the bot asks the site's internal API,
with the Discord id of whoever ran the command.

They are registered on the configured server only (no global command), at
start-up. The bot needs the "applications.commands" scope for that, given
when it is invited (see the README).
"""

import logging
from dataclasses import asdict
from typing import Any, Callable, Optional

import discord
from discord import app_commands

from . import commands, help_pages
from .api import Api, ApiError, ApiUnavailable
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


def _failure(name: str, exc: ApiError) -> commands.Reply:
    """What to answer when the site did not."""
    if isinstance(exc, ApiUnavailable):
        return commands.Reply(commands.SITE_DOWN)
    # A refusal of the site is a bug of the bot (the site checks rights itself
    # and answers them as a reply)
    log.warning("The site refused the command %s: %s", name, exc)
    return commands.Reply(commands.SITE_REFUSED)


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
    if reply.buttons:
        view = discord.ui.View(timeout=None)
        for label, url in reply.buttons[:5]:
            view.add_item(discord.ui.Button(label=label[:80], url=url))
        message["view"] = view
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
        reply = await self.bot.reply(
            "post_announcement",
            interaction.user.id,
            scope=self.scope,
            title=self.headline.value,
            content=self.body.value,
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
        reply = await self.bot.reply(
            "publish_offer", interaction.user.id, draft=asdict(self.draft)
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
        reply = await self.bot.reply(
            "accept_offer",
            interaction.user.id,
            offer_id=self.offer_id,
            for_faction=self.for_faction,
            quantity=self.quantity.value,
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
        api: Api,
        site_url: str,
        guild_id: int,
    ) -> None:
        self.tree = tree
        self.api = api
        self.site_url = site_url
        self.guild = discord.Object(id=guild_id)
        self._register()

    async def ask(
        self, name: str, discord_id: Optional[int] = None, **args: Any
    ) -> Any:
        """What the site answers to the command `name`, run for the Discord
        account `discord_id` (ApiError when it does not answer)."""
        data = await self.api.call(
            "POST",
            f"/internal/bot/commands/{name}",
            json={
                "discord_id": None if discord_id is None else str(discord_id),
                "args": args,
            },
        )
        return data["result"]

    async def reply(
        self, name: str, discord_id: Optional[int] = None, **args: Any
    ) -> commands.Reply:
        try:
            return commands.Reply.from_api(await self.ask(name, discord_id, **args))
        except ApiError as exc:
            return _failure(name, exc)

    async def choices(
        self, name: str, discord_id: Optional[int] = None, **args: Any
    ) -> list[app_commands.Choice[str]]:
        """Suggestions of an autocompleted field (none if the site is down)."""
        try:
            found = await self.ask(name, discord_id, **args)
        except ApiError:
            return []
        return [
            app_commands.Choice(name=str(label)[:100], value=str(value)[:100])
            for label, value in found
        ]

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
            try:
                options = commands.AcceptOptions.from_api(
                    await self.ask(
                        "offer_to_accept", interaction.user.id, offer_id=offer_id
                    )
                )
            except ApiError as exc:
                options = commands.AcceptOptions(_failure("offer_to_accept", exc))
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
        try:
            decision = commands.Decision.from_api(
                await self.ask(
                    "answer_join_request",
                    interaction.user.id,
                    request_id=request_id,
                    accept=accept,
                )
            )
        except ApiError as exc:
            decision = commands.Decision(_failure("answer_join_request", exc))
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
            return await self.choices("line_choices", typed=current)

        @tree.command(
            name="ligne", description="État d'une ligne du réseau ferré", guild=guild
        )
        @app_commands.describe(ligne="Code de la ligne")
        @app_commands.autocomplete(ligne=line_autocomplete)
        async def ligne(
            interaction: discord.Interaction, ligne: app_commands.Range[str, 1, 20]
        ) -> None:
            reply = await self.reply("line_state", code=ligne)
            await self._answer(interaction, reply)

        async def station_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("station_choices", typed=current)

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
            reply = await self.reply("route_plan", origin=depart, destination=arrivee)
            await self._answer(interaction, reply)

        async def faction_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("faction_choices", typed=current)

        @tree.command(name="faction", description="Fiche d'une faction", guild=guild)
        @app_commands.describe(faction="Nom de la faction")
        @app_commands.autocomplete(faction=faction_autocomplete)
        async def faction(
            interaction: discord.Interaction,
            faction: app_commands.Range[str, 1, 100],
        ) -> None:
            reply = await self.reply("faction_card", value=faction)
            await self._answer(interaction, reply)

        async def address_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("address_choices", typed=current)

        @tree.command(
            name="adresse",
            description="À qui est un code d'adresse de colis, ou le code d'un lieu",
            guild=guild,
        )
        @app_commands.describe(
            recherche="Un code (06), une adresse (06-mairie) ou un nom (Arla)"
        )
        @app_commands.autocomplete(recherche=address_autocomplete)
        async def adresse(
            interaction: discord.Interaction,
            recherche: app_commands.Range[str, 1, 100],
        ) -> None:
            reply = await self.reply("address_lookup", value=recherche)
            await self._answer(interaction, reply)

        async def user_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("user_choices", typed=current)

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
            reply = await self.reply(
                "profile_card",
                interaction.user.id,
                name=joueur,
                member_discord_id=membre.id if membre else None,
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
            reply = await self.reply("recent_offers")
            await self._answer(interaction, reply)

        @tree.command(
            name="lier",
            description="Lier son compte Discord au site (ou voir à quel compte)",
            guild=guild,
        )
        async def lier(interaction: discord.Interaction) -> None:
            reply = await self.reply("link_info", interaction.user.id)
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
            try:
                found = await self.ask(
                    "check_announcement", interaction.user.id, scope=portee.value
                )
                refusal = commands.Reply.from_api(found) if found else None
            except ApiError as exc:
                refusal = _failure("check_announcement", exc)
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
            reply = await self.reply(
                "post_disruption",
                interaction.user.id,
                code=ligne,
                status=etat.value,
                message=message,
                hours=heures,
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
            reply = await self.reply("end_disruption", interaction.user.id, code=ligne)
            await interaction.followup.send(**to_message(reply))

        async def kind_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("notification_choices", typed=current)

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
                reply = await self.reply("notification_list", interaction.user.id)
            else:
                reply = await self.reply(
                    "notification_set",
                    interaction.user.id,
                    kind=type,
                    on=etat.value == "on",
                    where=ou.value if ou else "discord",
                )
            await self._answer(interaction, reply)

        alert_group = app_commands.Group(
            name="alerte", description="Vos alertes sur les nouvelles offres du marché"
        )

        async def currency_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices("currency_choices", typed=current)

        async def alert_autocomplete(
            interaction: discord.Interaction, current: str
        ) -> list[app_commands.Choice[str]]:
            return await self.choices(
                "alert_choices", interaction.user.id, typed=current
            )

        @alert_group.command(name="liste", description="Voir vos alertes")
        async def alerte_liste(interaction: discord.Interaction) -> None:
            reply = await self.reply("alert_list", interaction.user.id)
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
            reply = await self.reply(
                "alert_add",
                interaction.user.id,
                keyword=mot_cle,
                offer_type=type.value if type else None,
                currency=monnaie,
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
            reply = await self.reply(
                "alert_delete", interaction.user.id, watch_id=alerte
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
            try:
                check = commands.OfferCheck.from_api(
                    await self.ask(
                        "check_offer", interaction.user.id, draft=asdict(draft)
                    )
                )
            except ApiError as exc:
                check = commands.OfferCheck(_failure("check_offer", exc))
            message = to_message(check.reply)
            if check.ok:
                message["view"] = OfferConfirm(self, draft)
            await interaction.response.send_message(**message)

        @tree.command(
            name=help_pages.HELP_COMMAND,
            description="Les commandes du bot, par thème",
            guild=guild,
        )
        @app_commands.describe(theme="Ouvrir l'aide à ce thème")
        @app_commands.choices(theme=help_pages.theme_choices())
        async def aide(
            interaction: discord.Interaction,
            theme: Optional[app_commands.Choice[str]] = None,
        ) -> None:
            await interaction.response.send_message(**self.help_message(theme))

    def help_message(
        self, theme: Optional[app_commands.Choice[str]] = None
    ) -> dict[str, Any]:
        """The reply to /aide: built from the commands registered here, seen
        by its reader only."""
        pages = help_pages.build_pages(list(self.tree.get_commands(guild=self.guild)))
        view = help_pages.HelpPages(
            pages, help_pages.start_index(pages, theme and theme.value)
        )
        return {
            "embed": help_pages.page_embed(pages, view.index),
            "view": view,
            "ephemeral": True,
        }
