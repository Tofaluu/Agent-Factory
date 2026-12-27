# Agent factory dashboard

Shows what a team of coding agents (Codex and Claude) is doing on one project, while they do it, from the records they already leave behind.
Who is working on what, where the time goes, what uses the most tokens, and what is done again and again.

![The Live page with made-up data](docs/live.png)

It only watches: it never starts, stops or changes anything in the project, uses no AI while running, and only this PC can open it.

## Use it

Set it up once (below), then double-click **Agent factory** on the desktop. It starts in a few seconds and opens the page. **Stop the dashboard** is at the bottom of every page.

| Page | What it is for |
|---|---|
| Live | One row for each agent, with its helpers below it, a few seconds behind. Colours show thinking, writing, running and waiting. Click an agent for its last steps. Step back in time or press **Replay** to see it again. After two hours away it says what happened since. Below: where time goes, who used the most tokens, what was run repeatedly |
| Tickets | What needs you, what is under way and what is done. Each ticket has its own page with every review, what it asked for, the time and tokens it took, and whether that was more than usual |
| Bottlenecks | The same three questions over days: **Time**, **Tokens** and **Reviews** (why work is sent back, which problems return, which checks fail) |
| Compare | Two periods side by side, such as before and after a new rule. It says "better" or "worse" only when chance is an unlikely cause, and "too few tickets" when it cannot say |

Three things it stores cannot be read again: your own reasons and noted changes (copies are kept in `.data/your-labels.json` and `.data/your-changes.json`), and the token counts of session logs that Codex or Claude
have deleted since. Keep the `.data` folder if you want to keep those.

**Notify me when it is my turn** at the bottom of the page turns on Windows notifications: an agent finished its turn, or something new needs you. It waits until its helpers and background commands are done too. They come while the dashboard runs, also with the page closed. They are off until you
click it. The first one adds an entry named AgentFactory.Dashboard to your own Windows settings (`HKCU\Software\Classes\AppUserModelId`), which Windows needs to show the name.

## Try it without a project

```
.venv\Scripts\python -m factory demo
```

This shows an invented ferry-booking project at http://127.0.0.1:8331, in its own database. Your records are not touched. It needs the set-up below, except the shortcut.

## How it works

```
The project: tickets, job folders, git, STATE.md ┐
Codex's and Claude's session logs ───────────────┴─> importer ─> PostgreSQL ─> SQL ─> FastAPI ─> React
                                                     every minute                      this PC only
```

- `factory/importer.py` reads the records, `factory/sessions.py` the session logs, `factory/activity.py` turns their times into thinking, writing, running and waiting, `factory/words.py` turns review text into facts.
- `factory/live.py` reads on in the logs between two imports, in memory, whenever the Live page asks.
- `factory/rows.py` compares everything with the database and changes only what differs, in one transaction (`COPY` and `MERGE`).
- `sql/` holds the schema and one file for each question a page asks.
- `factory/visits.py` compares now with your last visit, which is kept in `.data/last-visit.json`.
- `factory/notify.py` decides what is worth a notification and shows it.
- `factory/server.py` is the API, `factory/__main__.py` starts and stops it, `factory/postgres.py` runs a private database.
- `web/src/` is the React and TypeScript page.

Decisions worth knowing:

- **Logs are read once.** The session logs are about 1 GB. The importer remembers how far it got in each, so a refresh takes about a second.
- **It says when it does not know.** A session belongs to a ticket if it ran in that ticket's folder, if its agent's name carries the number of the one
  ticket being worked on at that time, or if nearly all its commands used that ticket's folder. A long conversation about several tickets is divided
  by the folder it last used, which is an estimate. Folders without a ticket are listed by name, or by their heading in `STATE.md` (`US-04 · Night` names US04-lamps), and the rest is shown as "not connected".
- **Nothing private is stored.** From session logs it keeps numbers, times, folders, model and agent names, the names of the files written and the scripts run, and the few words a helper was started with ("Review the lamps"), never what was said or the commands themselves.
- **Thinking is what is left over.** The logs say when a command starts and ends. The rest of a turn, up to the next step, counts as thinking, and so do commands shorter than five seconds. The time before a file is written, or before a very long command, counts as writing.
- **A long command is followed.** Codex lets it run and asks for it again later. It counts until Codex last heard of it. Each script in a command is counted, but with several in one, only the time of all together is known. Bottlenecks splits it by how long each usually takes alone and marks that with ~. Live leaves it out and marks that with +.
- **Suggested reasons are marked.** A model can read the findings once and suggest a reason for each (`suggested_causes.json` in the data folder, optional
  and not in this repository). Yours always win.
- **One answer is enough.** When you give a finding a reason, others with the same name get it too, as long as all reasons for that name agree.
- **"Better" needs evidence.** Compare shuffles the tickets of both periods 1,000 times and reports a difference only if fewer than 5% of the shuffles make one as large.
- **Changing the schema is safe.** All tables except your reasons, noted changes and hidden alerts are rebuilt from the records.
- **The forecast is simple.** Usage left comes from Codex's own logs. "Runs out" assumes that the pace of the last day goes on. Claude writes a limit down only when it is reached, so for Claude there is no percentage.

Limits: token counts are not dollars. A turn that never wrote a result shows as running for 90 minutes. Reviews done in an app, without a result file, are
taken from the ticket's own text; without a recorded verdict they have only a date. New findings get no suggested reason until someone gives one of that name a reason. It expects this one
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

The tests build a small made-up project and run the whole path. Token counts were also compared with five sessions counted by hand: all five are equal. Another agent recounted tokens, turn times and review counts from the raw logs with code of its own.

Built with Claude Code.
