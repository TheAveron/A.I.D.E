"""Text for Discord messages, written by the site (the bot's commands).

The same escaping as discord.py's `utils.escape_markdown`, without importing
discord.py in the backend.
"""

import re

_URL = r"(?P<url><[^: >]+:\/[^ >]+>|(?:https?|steam):\/\/[^\s<]+" r"[^<.,:;\"\'\]\s])"
_MARKDOWN = r"(?P<markdown>[_\\~|\*`]|^>(?:>>)?\s|\[.+\]\(.+\)|^#{1,3}|^\s*-)"
_PATTERN = re.compile(f"(?:{_URL}|{_MARKDOWN})", re.MULTILINE)


def escape_markdown(text: str) -> str:
    """`text` with Discord's Markdown escaped; links are left alone."""

    def replacement(match: re.Match) -> str:
        url = match.group("url")
        return url if url else "\\" + match.group("markdown")

    return _PATTERN.sub(replacement, text)


def plain(text: str) -> str:
    """Text shown as it is inside a Markdown link: no formatting, no link of
    its own (a faction named "[x](https://...)")."""
    text = escape_markdown(text)
    # escape_markdown leaves "]", "(" and ")" (and "[" only sometimes)
    for char in "[]()":
        text = text.replace("\\" + char, char).replace(char, "\\" + char)
    return text
