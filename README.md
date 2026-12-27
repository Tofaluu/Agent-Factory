# Agent factory dashboard

[![checks](https://github.com/Tofaluu/Agent-Factory/actions/workflows/checks.yml/badge.svg)](https://github.com/Tofaluu/Agent-Factory/actions/workflows/checks.yml)

When several coding agents work at once, it is hard to see what is going on. This shows it live, from the logs that Claude Code and Codex already write: who is working on what,
where the time goes, what uses the most tokens, and what is done again and again.

![Replay of two hours of agents at work, then the time, token and review pages, with made-up data](docs/live.gif)

- **Any project.** It reads the logs on your PC. No hooks, no change to your projects, no account.
- **It only watches.** It never starts, stops or changes an agent, uses no AI while running, and only your PC can open it.
- **It goes further with tickets.** If your agents work from ticket files, it also shows why reviews send work back and whether a new rule helped.

## Start

Needs [uv](https://docs.astral.sh/uv/), Node 26 and PostgreSQL 17 or newer. Only PostgreSQL's programs are used: the app runs a private database of its own, and needs no admin rights.

```
git clone https://github.com/Tofaluu/Agent-Factory.git
cd Agent-Factory
uv sync
cd web && npm ci && npm run build && cd ..
uv run python -m factory
```

It opens http://127.0.0.1:8321 and shows every project that Claude Code or Codex worked on. Codex's compressed older logs are read too. The first reading of about 6 GB of logs took 34 seconds on the author's PC.

| Command | |
|---|---|
| `uv run python -m factory demo` | shows an invented project, without touching your records |
| `uv run python -m factory follow <folder>` | follows only one project from the next start, `follow all` goes back |
| `uv run python -m factory stop` | stops it, like the link at the bottom of every page |
| `powershell -ExecutionPolicy Bypass -File shortcut.ps1` | puts a shortcut on the Windows desktop |

It looks for PostgreSQL on the PATH and in the usual places. If it is somewhere else, set `FACTORY_POSTGRES` to the folder with `initdb`. `factory/config.py` lists the other settings.

## Pages

| Page | What it is for |
|---|---|
| Live | One row for each agent, with its helpers below it, a few seconds behind. Colours show thinking, writing, running and waiting. Click an agent for its last steps. Step back in time or press **Replay** to see it again. After two hours away it says what happened since. Below: where time goes, who used the most tokens, what was run repeatedly |
| Tickets \* | What needs you, what is under way and what is done. Each ticket has its own page with every review, what it asked for, the time and tokens it took, and whether that was more than usual |
| Bottlenecks | The same three questions over days: **Time**, **Tokens** and **Reviews** \* (why work is sent back, which problems return, which checks fail) |
| Compare \* | Two periods side by side, such as before and after a new rule. It says "better" or "worse" only when chance is an unlikely cause, and "too few tickets" when it cannot say |

\* Only for one project that you follow and that has tickets: Markdown files in `docs/tickets/` named like `C-012-title.md`, with a status line such as `- **Status:** open`. Job folders in `Saved/agent_jobs/` and a `STATE.md` add
more detail but are optional. `python -m factory demo` writes an example of all of it to `.data/demo`.

Keep the `.data` folder: your own reasons and notes are only there, and so are the numbers from logs that Codex or Claude have deleted since.

**Notify me when it is my turn** at the bottom of the page turns on Windows notifications: an agent finished its turn, or something new needs you. It waits until its helpers and background commands are done too. They come while the dashboard runs, also with the page closed. They are off until you
click it. The first one adds an entry named AgentFactory.Dashboard to your own Windows settings (`HKCU\Software\Classes\AppUserModelId`), which Windows needs to show the name.

## Other tools

There are good tools that show more agents or more detail. This one is for finding out what slows the work down.

| | Good for |
|---|---|
| [agentsview](https://github.com/kenn-io/agentsview) | Searching sessions and counting costs, for more than 50 agents |
| [Claude Code Agent Monitor](https://github.com/hoangsonww/Claude-Code-Agent-Monitor) | Watching, starting and resuming agents, with conversations and costs |
| [agents-observe](https://github.com/simple10/agents-observe) | Every single event of a session as it happens, through hooks |
| [claude-session-dashboard](https://github.com/dlupiak/claude-session-dashboard) | One Claude session and its helpers on a timeline, search, numbers for each project |
| [ai-observer](https://github.com/tobilg/ai-observer) | Telemetry (OpenTelemetry) and session files from several tools, with costs |
| **This one** | All agents side by side with a replay, the time split into thinking, writing, running and waiting, what is run repeatedly, why reviews send work back, and a before-and-after comparison that says when the difference could be chance |

It has no dollar costs, no search and no conversation text, and it reads only Claude Code and Codex.

## How it works

```
Optional: tickets, job folders, git, STATE.md    ┐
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

- **Logs are read once.** The session logs are several GB. The importer remembers how far it got in each, so a refresh takes about a second.
- **A project is a git repository.** Work in a folder inside it or in one of its worktrees counts for the repository. A folder without one is listed by its own name, and two with the same name get the folder above them too.
- **Scripts are not conversations.** Sessions started with `codex exec` or `claude -p` are helpers. If the log does not tell who started them, they share one group.
- **It says when it does not know.** A session belongs to a ticket if it ran in that ticket's folder, if its agent's name carries the number of the one
  ticket being worked on at that time, or if nearly all its commands used that ticket's folder. A long conversation about several tickets is divided
  by the folder it last used, which is an estimate. Folders without a ticket are listed by name, or by their heading in `STATE.md` (`US-04 · Night` names US04-lamps), and the rest is shown as "not connected".
- **Nothing private is stored.** From session logs it keeps numbers, times, folders, model and agent names, the names of the files written and the scripts run, and the few words a helper was started with ("Review the lamps"), never what was said or the commands themselves.
- **Thinking is what is left over.** The logs say when a command starts and ends. The rest of a turn, up to the next step, counts as thinking, and so do commands shorter than five seconds. The time before a file is written, or before a very long command, counts as writing.
- **A long command is followed.** Codex lets it run and asks for it again later. It counts until Codex last heard of it. Each script in a command is counted. With several in one command only the time of all together is known, so times are shown for whole commands.
- **Suggested reasons are marked.** A model can read the findings once and suggest a reason for each (`suggested_causes.json` in the data folder, optional
  and not in this repository). Yours always win.
- **One answer is enough.** When you give a finding a reason, others with the same name get it too, as long as all reasons for that name agree.
- **"Better" needs evidence.** Compare shuffles the tickets of both periods 1,000 times and reports a difference only if fewer than 5% of the shuffles make one as large.
- **Changing the schema is safe.** All tables except your reasons, noted changes and hidden alerts are rebuilt from the records.
- **The forecast is simple.** Usage left comes from Codex's own logs. "Runs out" assumes that the pace of the last day goes on. Claude writes a limit down only when it is reached, so for Claude there is no percentage.

Limits: token counts are not dollars. A turn that never wrote a result shows as running for 90 minutes. Reviews done in an app, without a result file, are
taken from the ticket's own text; without a recorded verdict they have only a date. New findings get no suggested reason until someone gives one of that name a reason.

## Checks

```
uv run python -m unittest discover tests
cd web && npm run check
```

The tests start a PostgreSQL of their own, build small made-up projects and run the whole path from log file to page data. GitHub runs them on Windows and Linux for every change. Token counts were also compared with five sessions counted by hand, and another
agent recounted tokens, turn times and reviews from the raw logs with code of its own.

## Who made it

Thomas Liu had the problem, building a game with many Codex and Claude agents at once, and decided what this should answer, that it only watches, and that it stays simple.
`docs/tickets/` has the tickets it was built from.

[MIT licence](LICENSE).
