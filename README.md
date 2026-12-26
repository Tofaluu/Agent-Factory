# Agent factory dashboard

Shows what a team of coding agents (Codex and Claude) is doing on one project, from the records they already leave behind.
It answers four questions: who is working, which tickets are stuck or waiting on a person, why reviews send work back, and where the tokens go.

It never writes to the watched project, uses no AI while running, and only this PC can open it.

## Use it

Set it up once (below), then double-click **Agent factory** on the desktop. It starts in a few seconds and opens the page. **Stop the dashboard** is at the bottom of every page.

| Page | What it is for |
|---|---|
| Now | Agents at work, the coordinator's latest note, and tickets that are running, under way, quiet or waiting on you |
| All tickets | Find any ticket |
| A ticket | Every review in order, what it asked for, problems that came back, tokens. You can correct the reason for each finding |
| Patterns | How often work passes at once, why it is sent back, which problems keep returning, which checks fail |
| Costs | Tokens by day, by kind of work, by ticket and by conversation |

Two things it stores cannot be read again: your own reasons (a copy is kept in `.data/your-labels.json`), and the token counts of session logs that Codex or Claude
have deleted since. Keep the `.data` folder if you want to keep those.

## How it works

```
The project: tickets, job folders, git, STATE.md ┐
Codex's and Claude's session logs ───────────────┴─> importer ─> PostgreSQL ─> SQL ─> FastAPI ─> React
                                                     every minute                      this PC only
```

- `factory/importer.py` reads the records, `factory/sessions.py` the token counts, `factory/words.py` turns review text into facts.
- `factory/rows.py` compares everything with the database and changes only what differs, in one transaction (`COPY` and `MERGE`).
- `sql/` holds the schema and one file for each question a page asks.
- `factory/server.py` is the API, `factory/__main__.py` starts and stops it, `factory/postgres.py` runs a private database.
- `web/src/` is the React and TypeScript page.

Decisions worth knowing:

- **Logs are read once.** The session logs are about 1 GB. The importer remembers how far it got in each, so a refresh takes about a second.
- **It says when it does not know.** A session belongs to a ticket only if it ran in that ticket's folder, or its agent's name carries the number of the
  one ticket being worked on at that time. Everything else is shown as "no ticket named".
- **Nothing private is stored.** From session logs it keeps numbers, times, folders, model and agent names, never what was said.
- **Suggested reasons are marked.** A model can read the findings once and suggest a reason for each (`suggested_causes.json` in the data folder, optional
  and not in this repository). Yours always win.
- **Changing the schema is safe.** All tables except your reasons are rebuilt from the records.

Limits: token counts are not dollars. A turn that never wrote a result shows as running for 90 minutes. Reviews done in an app, without a result file, are
taken from the ticket's own text and have only a date. New findings get no suggested reason until someone gives them one. It expects this one
project's layout: tickets in `docs/tickets/`, job folders in `Saved/agent_jobs/` and a `STATE.md`.

## Set up on another PC

Needs Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 26 and the PostgreSQL 18 programs. No admin rights are needed.

```
uv sync
cd web && npm ci && npm run build && cd ..
powershell -ExecutionPolicy Bypass -File shortcut.ps1
```

`factory/config.py` lists the folders and the environment variables that change them, such as `FACTORY_REPO` and `FACTORY_POSTGRES`.

## Checks

```
.venv\Scripts\python -m unittest discover tests     (the dashboard must be running, it uses a separate test database)
cd web && npm run check
```

The tests build a small made-up project and run the whole path. Token counts were also compared with five sessions counted by hand: all five are equal.

Built with Claude Code.
