# Agent factory dashboard

[![checks](https://github.com/Tofaluu/Agent-Factory/actions/workflows/checks.yml/badge.svg)](https://github.com/Tofaluu/Agent-Factory/actions/workflows/checks.yml)

When several coding agents work at once, it is hard to see what is going on. This shows it live, from the logs that Claude Code, Codex and Google's Antigravity CLI already write: who is working on what, who is stuck, and what costs the most time and tokens.

**[Try it in your browser](https://tofaluu.github.io/Agent-Factory/)** with made-up data, nothing to install.

![Replay of two hours of agents at work, then the time, token and review pages, with made-up data](docs/live.gif)

- **Tells you what to fix first.** "F-038 took 3 h 13 min more after its first review. “No screen proof” came back in 5 reviews. Make it a rule in the ticket."
- **Says what each agent is doing, in plain words.** "Seat map: fix the seat map, which shows taken seats as free." These are the agents' own words, or for a helper the first request in its instructions; no AI makes them up.
- **Shows who is stuck.** The same test failed five times in a row, a command takes many times longer than usual, or there is no sign of life.
- **Any project, no setup.** No hooks, no account, no change to your projects. It can also read your GitHub pull requests, if you turn that on.
- **Only watches.** It never starts, stops or changes an agent, uses no AI while running, and only your PC can open it.

## Start

With [uv](https://docs.astral.sh/uv/getting-started/installation/) on Windows, Linux or a Mac:

```
uvx --from https://github.com/Tofaluu/Agent-Factory/releases/download/v0.16.0/agent_factory_dashboard-0.16.0-py3-none-any.whl agent-factory
```

It opens http://127.0.0.1:8321 and shows every project that one of them worked on. The first start took 42 seconds on the author's PC, and the first reading of 6 GB of logs 31 seconds.

The app keeps a private PostgreSQL database and needs no admin rights. If you have no PostgreSQL 17 or newer, it fetches the programs once (14 to 71 MB) and checks them. Everything is in one folder: `%LOCALAPPDATA%\agent-factory` on Windows, `~/.local/share/agent-factory` elsewhere.

| Add to the command | |
|---|---|
| `demo` | shows an invented project, without touching your records |
| `follow <folder>` | follows only one project from the next start, `follow all` goes back |
| `github on` | also reads the pull requests and issues of that project, `github off` ends that |
| `stop` | stops it, like the link at the bottom of every page |

If a port is taken, set `FACTORY_PORT`, also for the demo. `factory/config.py` lists the other settings. Tested on Windows and Linux; not yet on a Mac.

## Pages

| Page | What it is for |
|---|---|
| Live | One row for each agent, with its helpers below it, a few seconds behind. Colours show thinking, writing, running and waiting. On top, one short row for each agent at work: what it is doing, what it was asked, and whether it seems stuck. Click it for its own words and last steps. Step back in time or press **Replay** to see it again. After two hours away it says what happened since |
| Tickets \* | What needs you, what is under way and what is done. Each ticket has its own page with every review, what it asked for, the time and tokens it took, and whether that was more than usual |
| Bottlenecks | The most expensive problems first, with what to do about them. Then **Time**, **Cost** (in dollars at API prices or in tokens, by model, ticket and conversation) and **Reviews** \* (why work is sent back, which problems return, which checks fail). A click on a command shows for which tickets and agents it ran, how often it failed, and how often it ran again without an edit |
| Search | Press `/`: tickets, conversations, files, commands and the problems that reviews found, as you type. A conversation has its own page: what it ran and wrote, what it cost, and its helpers |
| Compare \* | Two periods side by side, such as before and after a new rule. It says "likely better" or "likely worse" only when chance is an unlikely cause, and "too few tickets" when it cannot say |

\* Only for one project that you follow and that has tickets: GitHub pull requests and issues, or Markdown files.

**GitHub.** With [gh](https://cli.github.com) installed and signed in:

```
agent-factory follow C:/code/shop
agent-factory github on
```

Every pull request becomes a ticket, with its reviews, review comments, automatic checks and merge, and so does every issue that none closes. An agent's time and tokens go to the pull request of the branch it worked on. A comment of a review bot that was followed by new commits counts as sent back.
It is off until you turn it on. Then the app asks GitHub every five minutes, through `gh` and its sign-in, which the app never sees, and it only reads. The first time it reads the newest 300 pull requests and 300 issues. Results that review bots write as plain comments are understood too, and those that are not are counted on the Reviews page. It keeps their titles, names, times, branches and results, the first paragraph of each description and the first sentence of each review comment, only on your PC. Nothing from your logs is sent.
`github off` ends it and deletes what was read. In `settings.json`, `"github": "owner/name"` names another repository than the one your project pushes to.

**Markdown files** in `docs/tickets/` named like `C-012-title.md`, with a status line such as `- **Status:** open`. Job folders in `Saved/agent_jobs/` and a `STATE.md` add
more detail but are optional. If your project keeps these elsewhere, write a `settings.json` in the data folder with only what differs:

```json
{ "tickets": "planning/issues", "jobs": "logs/agents", "notes": "STATUS.md", "worktrees": "../{project}-trees", "launchers": ["my_agents.py"] }
```

Scripts that start agents are noticed by the sessions that begin right after them, and count as waiting; name others in `launchers`. Common words for a status or a review result are understood, such as "closed", "cancelled", "changes requested" and "LGTM". Everything on Live, Time and Cost works for any project without settings. The demo writes an example of all of it into its data folder.

Keep the data folder: your own reasons and notes are only there, and so are the numbers from logs that the tools have deleted since.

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

It keeps no conversation text, so the search finds names, not sentences, and it reads only Claude Code, Codex and the Antigravity CLI (`agy`), not Antigravity's own editor.

## How it works

```
Optional: GitHub, or tickets, job folders, git   ┐
Session logs of Codex, Claude and Antigravity ───┴─> importer ─> PostgreSQL ─> SQL ─> FastAPI ─> React
                                                     every minute                      this PC only
```

| Where | What it does |
|---|---|
| `logs.py`, `codex_log.py`, `claude_log.py`, `agy_log.py` | Read the session logs, each only from where the last read stopped |
| `talk.py` | Reads what an agent at work was asked, what it last said and its latest steps, for the Live page only |
| `activity.py`, `state.py` | Turn the times into thinking, writing, running and waiting. `Session` lists everything that is kept |
| `sessions.py`, `projects.py` | Find the ticket or project of each session |
| `importer.py`, `words.py`, `rows.py` | Read tickets, reviews and git, then change only what differs, in one transaction (`COPY` and `MERGE`) |
| `github.py`, `pulls.py` | Ask GitHub, and turn pull requests into tickets, reviews and checks |
| `live.py`, `lanes.py`, `trouble.py` | The Live page: read on between two imports, build the rows, notice who is stuck |
| `conclusions.py`, `compare.py`, `sql/` | The answers: one SQL file for each question |
| `server.py`, `postgres.py`, `fetched.py` | The API and the private database |
| `demo_*.py`, `web/src/online.ts` | The made-up project, and the demo without a server |
| `web/src/` | The page, in React and TypeScript |

<details>
<summary><b>Decisions worth knowing</b>: what it counts, what it stores, and when it says that it does not know</summary>

- **Logs are read once.** The session logs are several GB. The importer remembers how far it got in each, so a refresh takes about a second.
- **A project is a git repository.** Work in a folder inside it or in one of its worktrees counts for the repository. A folder without one is listed by its own name, and two with the same name get the folder above them too.
- **Scripts are not conversations.** Sessions started with `codex exec`, `claude -p` or `agy -p` are helpers. If the log does not tell who started them, they share one group.
- **It says when it does not know.** A session belongs to a ticket if it ran in that ticket's folder, if its agent's name carries the number of the one
  ticket being worked on at that time, or if nearly all its commands used that ticket's folder. A long conversation about several tickets is divided
  by the folder it last used, which is an estimate. Folders without a ticket are listed by name, or by their heading in `STATE.md` (`US-04 · Night` names US04-lamps), and the rest is shown as "not connected".
- **Little is stored, and only on your PC.** From session logs it keeps numbers, times, folders, model and agent names, the names of the files written and the scripts run, the last error line of a command that failed, and a few words on what the work is for: the title that the tool gave a conversation, what a helper was started with ("Review the lamps") and the first request in its instructions, the steps of an agent's own to-do list, the few words with which it describes a command, and the last sentence in which it said what it is doing. With GitHub on, also the names of branches. The rest of the conversation and the commands themselves are not kept. While an agent works, the Live page also shows what you last asked it and what it last said. That comes straight from its log and stays in memory: it is never written to the database.
- **Thinking is what is left over.** The logs say when a command starts and ends. The rest of a turn, up to the next step, counts as thinking, and so do commands shorter than five seconds. The time before a file is written, or before a very long command, counts as writing.
- **"Stuck" is a sign from the log, not a guess.** The same command failed three times in a row, or an agent that was thinking wrote nothing for ten minutes. A command that runs over ten minutes, three times longer than usual and clearly longer than ever before, is marked as slow. Codex does not say for every command whether it failed; those count as neither.
- **A long command is followed.** Codex lets it run and asks for it again later. It counts until Codex last heard of it. Each script in a command is counted. With several in one command only the time of all together is known. It counts for one of them only if that script, run alone, takes about as long. Otherwise the app calls it a chain, or a wait when the command has a loop that waits, and does not guess which part was slow.
- **Waiting for permission is worked out for Antigravity.** Its log does not say when it asks whether it may run something. But it moves a command to the background after a few seconds, so one that blocked it for over 30 seconds more had not been allowed to start. That time counts as waiting for you, and the Live page says so while it happens.
- **Work without a ticket file still counts.** In a project with ticket files, a commit such as `[US-70] Light the rooms` makes US-70 a ticket too. Git's answer in the log tells which agent made the commit; what that agent did since its commit before, outside other tickets' folders, counts for it, and so do the helpers it started then. Such work has no recorded reviews, so Compare leaves it out.
- **A program left open is not work.** A command in the background, such as an editor or a server, no longer counts after two hours.
- **Every command has a name, or its time is shown without one.** A program that the app does not know is named after what it ran (`Rscript fit.R`). Helpers that Codex writes for itself are followed to the script they run. What is left is told under **Time**.
- **Suggested reasons are marked.** A model can read the findings once and suggest a reason for each (`suggested_causes.json` in the data folder, optional
  and not in this repository). Yours always win.
- **One answer is enough.** When you give a finding a reason, others with the same name get it too, as long as all reasons for that name agree.
- **"Better" needs evidence.** Compare shuffles the tickets of both periods 1,000 times and reports a difference only if fewer than 5% of the shuffles make one as large.
- **Changing the schema is safe.** All tables except your reasons, noted changes and hidden alerts are rebuilt from the records.
- **The forecast is simple.** Usage left comes from Codex's own logs. "Runs out" assumes that the pace of the last day goes on. Claude writes a limit down only when it is reached, so for Claude there is no percentage. Antigravity's logs do not tell a limit at all.

- **Dollars are the makers' API prices.** Each request is priced by its own model and size, with cache writes and reads apart (`factory/prices.json`, checked on 2026-12-27). With a subscription you do not pay them, but they show what weighs most. Tokens of a model without a known price are counted as missing, not guessed; add a price as `"prices"` in `settings.json`. Codex does not log a faster service tier, so its tokens count at the standard price. A separate script that shares no code with the app got the same dollars, to a tenth of a cent, for all 814 conversations it could read.

Limits: a turn that never wrote a result shows as running for 90 minutes. Reviews done in an app, without a result file, are
taken from the ticket's own text; without a recorded verdict they have only a date. New findings get no suggested reason until someone gives one of that name a reason.

</details>

## Would it have helped?

A replay of the author's own project, 229 reviewed tickets, using only what was known at each moment:

- **A problem that comes back is the best warning.** 50 tickets were sent back at least twice. Of the 19 where the same problem was back by the second time, 11 needed three or more further reviews. Of the other 31, 6 did. So the app warns at that moment, not one round later. The costliest ticket would have been marked at its second review, with 18 still to come.
- **"Slower than usual" was a poor warning.** 20 of 24 such commands ended well. The rule is stricter now: 6 marks, of which 3 failed.
- **Three failures in a row are rare,** 9 times in this project, too few to say how good that sign is.

This is one project, and the rules were chosen with the same data. It shows what the app would have said, not that somebody would have acted on it.

## Work on it

Needs uv and Node 26.

```
git clone https://github.com/Tofaluu/Agent-Factory.git
cd Agent-Factory/web && npm ci && npm run build && cd ..
uv run python -m factory
```

`powershell -ExecutionPolicy Bypass -File shortcut.ps1` puts a shortcut on the Windows desktop. The checks, which GitHub runs for every change:

```
uv run ruff check factory tests
uv run python -m unittest discover tests
cd web && npm run check && npm test
npm run online && uv run python -m factory demo --answers web/dist/answers.json && npm run browser
```

The Python tests start a PostgreSQL of their own, build small made-up projects and run the whole path from log file to page data. The browser tests use the online demo. Token counts were also compared with five sessions counted by hand, and another
agent recounted tokens, turn times and reviews from the raw logs with code of its own.

Made-up logs only show what the author expected. Before each release, `tests/real_logs.py` also reads 20 real logs whose right answers were written down from the logs themselves, before the app had read them, and compares every session, token, minute and review in the author's database with the last release. Real logs are private, so neither is in this repository.

## Who made it

Thomas Liu had the problem, building a game with many Codex and Claude agents at once, and decided what this should answer, that it only watches, and that it stays simple.
`docs/tickets/` has the tickets it was built from.

[MIT licence](LICENSE).
