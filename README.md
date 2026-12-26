# Agent factory dashboard: five-ticket trial

Reads what the agents working on CampusHD2D leave behind and tells each ticket's story. It never writes to CampusHD2D.

    python importer.py C-138 C-021 C-042 C-112 C-127    # records -> factory.db
    python stories.py > stories.md                       # factory.db -> readable stories
    python test_importer.py

- `schema.sql` the tables. `labels.json` why work was sent back: suggestions by Claude, for the owner to correct.
- Reads: `Saved/agent_jobs/`, `docs/tickets/`, git history and `~/.codex/sessions/`. Not yet: Claude's session logs.
- `factory.db` and `stories.md` hold private paths and findings. Do not publish them.
- Python only, nothing to install. SQLite for the trial; PostgreSQL if the project goes ahead.
