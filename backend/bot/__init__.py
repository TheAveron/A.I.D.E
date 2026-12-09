"""The Discord bot of A.I.D.E: a process of its own, beside the site.

    cd backend && python -m bot

It shares nothing with the site but the site's internal API (api.py): no
database, no code of app/, none of the site's secrets. It posts what the
site queued in discord_outbox, tells the site which channels it sees and
that it is running, and passes the slash commands on, with the Discord id of
whoever ran them. See the README, "Bot Discord".
"""
