"""The Discord bot of A.I.D.E: a process of its own, beside the site.

    cd backend && python -m bot

It shares the database (and the code of app/) with the site, nothing else:
it posts what the site queued in discord_outbox, and tells the site which
channels it sees and that it is running. See the README, "Bot Discord".
"""
