"""/aide: the bot's commands, one page per theme (bot/help_pages.py)."""

import asyncio

import discord
from discord import app_commands

from bot import help_pages, slash

GUILD = 123


def _registered():
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)
    commands = slash.SlashCommands(tree, None, "https://aide.example", GUILD)
    return commands, tree.get_commands(guild=discord.Object(id=GUILD))


def _in_loop(build):
    """Views need a running event loop."""

    async def run():
        return build()

    return asyncio.run(run())


def test_every_command_has_a_theme():
    _, registered = _registered()
    names = {c.name for c in registered} - {help_pages.HELP_COMMAND}
    themed = [n for t in help_pages.THEMES for n in t.commands]
    assert len(themed) == len(set(themed))
    # A new command must be given a theme (else it lands on "Autres")
    assert names - set(themed) == set()
    # And a theme names no command that was removed
    assert set(themed) - names == set()


def test_the_pages_follow_the_themes():
    _, registered = _registered()
    pages = help_pages.build_pages(list(registered))
    assert [p.title for p in pages] == [t.title for t in help_pages.THEMES]
    text = "\n".join(line for p in pages for line in p.lines)
    assert "/aide" not in text
    # Usage from the parameters, required <> and optional []
    assert "`/carte <x> <z> [dimension] [nom]`" in text
    # One line per subcommand of a group
    assert "`/alerte ajouter <mot_cle> [type] [monnaie]`" in text
    assert "`/alerte liste`" in text
    # The context menu, and the buttons that are not commands
    assert "Applications › Ouvrir sur la carte" in text
    assert "**Accepter**" in text


def test_reserved_commands_are_marked():
    _, registered = _registered()
    pages = help_pages.build_pages(list(registered))
    lines = {line.split("`")[1]: line for p in pages for line in p.lines if "`" in line}
    assert help_pages.LINKED in lines["/annonce <portee>"]
    assert "admins" in lines["/annonce <portee>"]
    assert help_pages.LINKED not in lines["/ligne <ligne>"]


def test_a_command_of_no_theme_goes_to_others():
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)

    @tree.command(name="nouvelle", description="Une commande sans thème")
    async def nouvelle(interaction: discord.Interaction) -> None:
        pass

    pages = help_pages.build_pages(list(tree.get_commands()))
    assert [p.title for p in pages] == ["Autres"]
    assert pages[0].lines == ["`/nouvelle`\nUne commande sans thème"]


def test_the_reply_is_private_and_turns_pages():
    commands, _ = _registered()
    message = _in_loop(commands.help_message)
    assert message["ephemeral"] is True
    view = message["view"]
    assert message["embed"].title == "Aide · Carte et réseau"
    assert "Page 1/4" in message["embed"].footer.text
    assert view.go(view.index - 1).title == "Aide · Annonces et notifications"
    assert view.go(view.index + 1).title == "Aide · Carte et réseau"
    assert [o.default for o in view.menu.options] == [True, False, False, False]
    assert len(message["embed"].description) <= 4096


def test_opening_at_a_theme():
    commands, _ = _registered()
    choice = app_commands.Choice(name="Marché", value="Marché")
    message = _in_loop(lambda: commands.help_message(choice))
    assert message["embed"].title == "Aide · Marché"
    assert message["view"].index == 1
