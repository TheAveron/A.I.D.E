"""/aide: the bot's commands, one page per theme, with buttons to turn the
pages.

The pages are built from the commands registered on the tree, so a new
command shows up without editing a list of descriptions: only its theme is
given here (a command of no theme lands on the page "Autres"). What a
command does is its own description; who may run it is noted below, since
Discord does not know the site's rights.

Nothing is asked of the site: /aide answers even when the site is down.
"""

from dataclasses import dataclass, field
from typing import Optional, Union

import discord
from discord import app_commands

from .embeds import BLUE, FOOTER

HELP_COMMAND = "aide"

# Mark of the commands that need a site account linked to Discord
LINKED = "🔒"


@dataclass(frozen=True)
class Theme:
    title: str
    summary: str
    # Names of slash commands (or groups) and of message context menus
    commands: tuple[str, ...]
    # What is not a command (the buttons under the bot's messages)
    notes: tuple[str, ...] = ()


THEMES: tuple[Theme, ...] = (
    Theme(
        "Carte et réseau",
        "Positions sur la carte, lignes, trajets et adresses",
        ("carte", "Ouvrir sur la carte", "ligne", "itineraire", "adresse"),
    ),
    Theme(
        "Marché",
        "Offres publiques et alertes",
        ("offres", "offre", "alerte"),
        (
            f"Bouton **Accepter** sous une offre du salon des offres {LINKED} : "
            "pour vous ou pour votre faction (chef ou rôle « accepter des "
            "offres »), réponse visible de vous seul.",
        ),
    ),
    Theme(
        "Factions et profil",
        "Fiches des factions et des joueurs, liaison du compte",
        ("faction", "profil", "lier"),
        (
            f"Boutons **Accepter** / **Refuser** sous une demande d'adhésion "
            f"{LINKED} : chef ou rôle qui gère les adhésions de la faction.",
        ),
    ),
    Theme(
        "Annonces et notifications",
        "Annonces, avis sur les lignes et notifications en message privé",
        ("annonce", "perturbation", "retour-normal", "notification"),
    ),
)

OTHERS = Theme("Autres", "Les autres commandes", ())

# Who may run a command, when it is not everyone. The site checks it again.
RESERVED: dict[str, str] = {
    "offre": "compte lié ; au nom de la faction : chef ou rôle « créer des offres »",
    "alerte": "compte lié",
    "annonce": "compte lié ; faction : chef ou rôle « annonces », serveur : admins",
    "perturbation": "compte lié ; admins trains ou faction responsable de la ligne",
    "retour-normal": "compte lié ; mêmes droits que /perturbation",
    "notification": "compte lié",
}

# Context menus have no description of their own
MENU_HELP: dict[str, str] = {
    "Ouvrir sur la carte": "Lien de la carte vers les coordonnées écrites dans le message",
}

AnyCommand = Union[app_commands.Command, app_commands.Group, app_commands.ContextMenu]


@dataclass
class Page:
    title: str
    summary: str
    lines: list[str] = field(default_factory=list)


def _usage(command: app_commands.Command, prefix: str = "") -> str:
    """`/name <required> [optional]`."""
    words = [f"/{prefix}{command.name}"]
    for parameter in command.parameters:
        words.append(
            f"<{parameter.name}>" if parameter.required else f"[{parameter.name}]"
        )
    return " ".join(words)


def _lines(command: AnyCommand) -> list[str]:
    """The lines of a command on its page (one per subcommand of a group)."""
    reserved = RESERVED.get(command.name)
    mark = f" {LINKED}" if reserved else ""
    who = f"\n-# {reserved}" if reserved else ""
    if isinstance(command, app_commands.ContextMenu):
        return [
            f"**Clic droit sur un message › Applications › {command.name}**{mark}"
            f"\n{MENU_HELP.get(command.name, 'Action sur un message')}{who}"
        ]
    if isinstance(command, app_commands.Group):
        found = []
        for sub in command.commands:
            if isinstance(sub, app_commands.Command):
                found.append(
                    f"`{_usage(sub, command.name + ' ')}`{mark}\n{sub.description}"
                )
        if found and who:
            found[-1] += who
        return found
    return [f"`{_usage(command)}`{mark}\n{command.description}{who}"]


def build_pages(commands: list[AnyCommand]) -> list[Page]:
    """One page per theme, in the order of THEMES, plus "Autres" for the
    commands of no theme. Themes without any registered command are left
    out; /aide itself is not listed."""
    by_name = {c.name: c for c in commands if c.name != HELP_COMMAND}
    pages = []
    placed: set[str] = set()
    for theme in THEMES + (OTHERS,):
        names = theme.commands
        if theme is OTHERS:
            names = tuple(sorted(n for n in by_name if n not in placed))
        page = Page(theme.title, theme.summary)
        for name in names:
            if name in by_name and name not in placed:
                placed.add(name)
                page.lines.extend(_lines(by_name[name]))
        if page.lines:
            page.lines.extend(theme.notes)
            pages.append(page)
    return pages


def page_embed(pages: list[Page], index: int) -> discord.Embed:
    page = pages[index]
    embed = discord.Embed(
        title=f"Aide · {page.title}",
        description="\n\n".join([f"*{page.summary}*"] + page.lines)[:4096],
        color=BLUE,
    )
    embed.set_footer(
        text=f"Page {index + 1}/{len(pages)} · {LINKED} compte du site lié "
        f"requis (/lier) · {FOOTER}"
    )
    return embed


class HelpPages(discord.ui.View):
    """A menu of the themes and Précédent / Suivant under the help. The reply
    is visible of its reader only, so who clicks needs no check."""

    def __init__(self, pages: list[Page], index: int = 0) -> None:
        super().__init__(timeout=900)
        self.pages = pages
        self.index = 0
        single = len(pages) < 2
        self.previous.disabled = single
        self.next.disabled = single
        self.go(index)

    def go(self, index: int) -> discord.Embed:
        """Turn to the page `index` (wraps around) and return its embed."""
        self.index = index % len(self.pages)
        self.menu.options = [
            discord.SelectOption(
                label=page.title[:100],
                description=page.summary[:100],
                value=str(i),
                default=i == self.index,
            )
            for i, page in enumerate(self.pages)
        ]
        return page_embed(self.pages, self.index)

    async def _show(self, interaction: discord.Interaction, index: int) -> None:
        embed = self.go(index)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.select(placeholder="Aller à un thème", row=0)
    async def menu(
        self, interaction: discord.Interaction, select: discord.ui.Select
    ) -> None:
        await self._show(interaction, int(select.values[0]))

    @discord.ui.button(label="Précédent", emoji="◀️", row=1)
    async def previous(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self._show(interaction, self.index - 1)

    @discord.ui.button(label="Suivant", emoji="▶️", row=1)
    async def next(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self._show(interaction, self.index + 1)


def theme_choices() -> list[app_commands.Choice[str]]:
    return [app_commands.Choice(name=t.title, value=t.title) for t in THEMES]


def start_index(pages: list[Page], theme: Optional[str]) -> int:
    for i, page in enumerate(pages):
        if page.title == theme:
            return i
    return 0
