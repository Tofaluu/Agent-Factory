"""Matches the sessions of Codex and Claude with tickets, or with projects when there are no tickets."""

import bisect
import datetime as dt
import re
from pathlib import Path

from . import config, logs, prices
from .logs import by_script, key_of, launcher_of, moment, parent_of, unused
from .programs import ANY
from .projects import at_top, called, inside_tree, ours, root_of, ticket_in, tidy
from .state import BRANCH, COMMIT
from .words import work_of

NEAR = 120  # seconds between a job's start and its session's
AT_WORK = 6 * 3600  # seconds from a commit within which a ticket was being worked on


class Match:
    """What a session worked on, and how that is known."""

    def __init__(self, how="not connected", ticket=None, folder=None, attempt=None, work="unknown"):
        self.how, self.ticket, self.folder, self.attempt, self.work = how, ticket, folder, attempt, work


class Matcher:
    """A session belongs to a ticket if it ran in the ticket's worktree, or if its agent's name ends in the ticket's
    number and only one ticket with that number was being worked on. The rest is shared or not matched, and says so."""

    def __init__(self, tickets, attempts, worked, branches=None, commits=None):
        self.tickets, self.worked, self.numbers, self.starts = tickets, worked, {}, {}
        self.branches = branches or {}
        self.commits = commits or {}  # of the tickets that only commits tell of
        self.codes = {t.replace("-", ""): t for t in self.commits.values()}
        for ticket in tickets:
            self.numbers.setdefault(ticket.split("-")[1].lstrip("0"), set()).add(ticket)
        for key, attempt in attempts.items():
            if attempt["started_at"] and not attempt["day_only"]:
                start = (attempt["started_at"], key, attempt["role"])
                self.starts.setdefault(attempt["ticket_id"], []).append(start)

    def match(self, state, cwd, at, agent, talked_to):
        if not self.tickets:
            work = "coordinate" if talked_to else work_from(agent)
            return Match("ran in the project's folder", folder=state.get("root") or root_of(cwd), work=work)
        if (ticket := ticket_in(cwd)) in self.tickets:
            return self.in_worktree(ticket, at, agent)
        codex = state["tool"] == "codex"
        main = talked_to and not inside_tree(cwd) and (codex or at_top(cwd))
        if not main and (found := place_of(state, self.tickets, agent)):
            place, how = self.named(found[0]), found[1]
            known = place in self.tickets
            return Match(how, place if known else None, None if known else place, work=work_from(agent))
        if self.branches and not talked_to and len(only := self.pulls(state)) == 1:
            return Match("worked on the branch of its pull request", only.pop(), work=work_from(agent))
        if number := re.search(r"[a-z](\d{2,3})(?:final)?$", agent):
            return self.by_number(number[1].lstrip("0"), at, agent)
        if talked_to and codex:
            return Match("runs the other agents, many tickets", work="coordinate")
        if talked_to and at_top(cwd):
            return Match("ran in the main folder, many tickets", work="coordinate")
        return Match()

    def place(self, name, at):
        """The ticket or folder of a place. A branch stands for its first pull request that was not closed yet; a
        branch without one, such as main, for nothing."""
        if name.startswith(COMMIT):
            return self.commits.get(name.removeprefix(COMMIT), "")
        if not name.startswith(BRANCH):
            name = self.named(name)
            return name if name in self.tickets or not re.match(r"PR-\d+$", name) else ""
        for closed, ticket in self.branches.get(name.removeprefix(BRANCH), ()):
            if not closed or closed >= at:
                return ticket
        return ""

    def named(self, folder):
        """US04-lamps is a folder of US-04, when only commits tell of that ticket."""
        m = re.match(r"([A-Za-z]+)-?(\d+)(?=-|$)", folder)
        return self.codes.get((m[1] + m[2]).upper(), folder) if m else folder

    def pulls(self, state):
        """All tickets that its work belongs to."""
        return {
            t for act in state.get("acts", ()) if (t := self.place(act[4], moment(act[0]))) in self.tickets
        }

    def in_worktree(self, ticket, at, agent):
        found = Match("ran in the ticket's folder", ticket, work=work_from(agent))
        starts = [(abs((s - at).total_seconds()), key, role) for s, key, role in self.starts.get(ticket, [])]
        if starts and min(starts)[0] < NEAR:
            _, found.attempt, role = min(starts)
            found.work = "review" if role == "review" else "build"
        return found

    def by_number(self, number, at, agent):
        alike = self.numbers.get(number, set())
        begun = at.timestamp()
        close = [t for t in alike if any(abs(c - begun) < AT_WORK for c in self.worked.get(t, []))]
        if len(close) == 1:
            return Match("agent's name and time", close[0], work=work_from(agent))
        return Match("could be " + ", ".join(sorted(close or alike))) if alike else Match()


def collect(rows, positions, tickets, worked, branches=None, commits=None):
    """Reads what is new in all logs and fills the tables about sessions. Returns the logs that moved on."""
    matcher = Matcher(tickets, rows.get("attempts"), worked, branches, commits)
    names, moved, launched, scripts, states = logs.thread_names(), {}, [], [], []
    for tool, path, state in every_state(positions, moved):
        put_limits(rows, tool, state)
        cwd = tidy(state.get("cwd", ""))
        if "at" not in state or logs.homeless(state) or not ours(cwd, state.get("root")) or unused(state):
            continue
        if tool == "claude" and "title" not in state:
            state["title"] = logs.titled(path)
        key, at = key_of(path, state), when(state["at"])
        agent = state.get("agent") or state.get("title") or ""
        found = matcher.match(state, cwd, at, agent, talked_to(path, state))
        launched += [(start, key) for start in state.get("launched", ())]
        if by_script(path, state):
            scripts.append((key, at.timestamp()))
        states.append(state)
        put_session(rows, key, path, state, at, agent or tool, found, names.get(key))
        put_activity(rows, key, state, matcher.place if tickets else None)
        put_tokens(rows, key, state, matcher.place, shared=not found.ticket and not found.folder)
    learned.clear()
    learned.update(launchers(states, sorted(at for _, at in scripts)), config.PLACES["launchers"])
    as_waiting(rows)
    sessions = rows.get("sessions")
    for key, at in scripts:
        sessions[key]["parent"] = started_by(rows, key, at, launched)
    for_commits(rows, set((commits or {}).values()))
    projects = {} if tickets else called({row["folder"] for row in sessions.values()})
    for row in sessions.values():
        if row["parent"] not in sessions:
            row["parent"] = None
        row["folder"] = projects.get(row["folder"], row["folder"])
    return moved


def for_commits(rows, only):
    """Tickets that only commits tell of: a helper worked on what the agent that started it committed next, and the tool
    of who made the commit built it."""
    if not only:
        return
    acts, sessions = {}, rows.get("sessions")
    for act in rows.get("activity").values():
        acts.setdefault(act["session_id"], []).append((act["started_at"], act["place"]))
    makers = {
        place: sessions[key]["tool"] for key, mine in acts.items() for _, place in mine if place in only
    }
    for ticket, tool in makers.items():
        rows.get("tickets")[ticket]["assigned"] = tool
    for mine in acts.values():
        mine.sort()
    for row in sessions.values():
        if row["ticket_id"] or row["folder"] or row["work"] == "coordinate" or row["parent"] not in acts:
            continue
        mine = acts[row["parent"]]
        i = bisect.bisect_right(mine, (row["started_at"], "~")) - 1
        if mine[max(i, 0)][1] in only:
            row["ticket_id"], row["matched_by"] = mine[max(i, 0)][1], "helped with what was committed next"


def every_state(positions, moved):
    """Each session once. The tools delete old logs; what was read from them stays."""
    here, met = set(), set()
    for tool, path in logs.every_log():
        name = logs.plain(path)
        position, state, new = logs.read_log(path, positions.get(name), tool)
        if new:
            moved[name] = (position, state)
        here.add(name)
        met.add(key_of(path, state))
        yield tool, path, state
    for name, (_, state) in positions.items():
        if name not in here and state.get("tool") and key_of(Path(name), state) not in met:
            yield state["tool"], Path(name), state


def when(stamp):
    return dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def talked_to(path, state):
    """Does a person talk to it? Not to a helper, nor to an agent from a command line."""
    helper = state.get("child") or "subagents" in path.parts
    return not helper and not by_script(path, state)


def put_limits(rows, tool, state):
    """A limit is the account's, whatever project the session was for."""
    for minutes, resets, used, first, last in state.get("limits", []):
        key = (tool, minutes, resets, used)
        old, first, last = rows.get("limits").get(key), when(first), when(last)
        rows.put(
            "limits",
            key,
            tool=tool,
            minutes=minutes,
            resets_at=moment(resets),
            used=used,
            at=min(first, old["at"]) if old else first,
            seen=max(last, old["seen"]) if old else last,
        )


def put_session(rows, key, path, state, at, agent, found, thread_name):
    background = state.get("bg")
    rows.put(
        "sessions",
        key,
        id=key,
        parent=parent_of(path, state),
        tool=state["tool"],
        ticket_id=found.ticket,
        attempt_id=found.attempt,
        agent=agent,
        goal=state.get("goal") or thread_name or None,
        work=found.work,
        model=state.get("model"),
        started_at=at,
        last_active=max(at, when(state.get("last", state["at"]))),
        finished=bool(state.get("done")),
        behind=moment(max(b[2] for b in background.values())) if background else None,
        matched_by=found.how,
        folder=found.folder,
    )


def put_activity(rows, key, state, place_of):
    for start, end, kind, name, place in state.get("acts", ()):
        rows.put(
            "activity",
            (key, start),
            session_id=key,
            started_at=moment(start),
            day=moment(start).astimezone().date(),
            seconds=end - start,
            kind=kind,
            name=name,
            place=place_of(place, moment(start)) if place_of else "",
        )
    again = run_again(state)
    for number, (start, took, names, *rest) in enumerate(state.get("runs", ())):
        failed, more = told(took, *rest)
        rows.put(
            "runs",
            (key, number),
            session_id=key,
            number=number,
            started_at=moment(start),
            day=moment(start).astimezone().date(),
            seconds=took,
            names=sorted(names),
            failed=failed,
            held=min(more["held"], took),
            said=more.get("said"),
            error=more.get("error"),
            again=number in again,
            behind="behind" in more,
        )


def told(took, failed=None, more=None):
    """A log that was deleted since cannot be read again. What older versions kept of it has no waiting time: True stood
    for a command in the background."""
    return failed, more if isinstance(more, dict) else {"held": 0, "behind": True} if more else {"held": took}


def run_again(state):
    """The numbers of the commands that this agent had already run since it last edited a file. An edit by a command,
    or by another agent, is not seen, so the page says "no edit recorded"."""
    writes = [act[0] for act in state.get("acts", ()) if act[2] == "write"]
    since, found = [], set()  # since: the names of each command after the last edit
    edited = 0
    for number, (start, _, names, *_) in enumerate(state.get("runs", ())):
        last = max((at for at in writes if at <= start), default=0)
        if last > edited:
            since, edited = [], last
        if names and not names[0].endswith(ANY) and any(set(names) <= before for before in since):
            found.add(number)
        since.append(set(names))
    return found


ALONE = 60  # seconds; shorter commands say nothing about who waits for whom
SOON = 120


def launchers(states, begun):
    """Scripts that start agents, without being told: after at least half of their long runs, a session from a command
    line began within two minutes. begun: when each such session began, in order."""
    counts = {}
    for state in states:
        for start, took, names, *_ in state.get("runs", ()):
            if took < ALONE:
                continue
            i = bisect.bisect_left(begun, start - 2)
            hit = i < len(begun) and begun[i] <= start + min(took, SOON)
            for name in set(names):
                count = counts.setdefault(name, [0, 0])
                count[0] += 1
                count[1] += hit
    return {name for name, (runs, hits) in counts.items() if name and hits >= 5 and 2 * hits >= runs}


learned = set()  # the launchers found by the last import; the Live page uses them too


def as_waiting(rows):
    """While a launcher runs, its agent waits for the helper, and the helper's own work is counted already."""
    for key, act in rows.get("activity").items():
        if act["kind"] == "run" and act["name"].split(" + ")[0] in learned:
            rows.get("activity")[key] = act | {"kind": "wait", "name": ""}
    for key in [k for k, run in rows.get("runs").items() if learned & set(run["names"])]:
        del rows.get("runs")[key]


def put_models(rows, key, day, bills):
    models = {}
    for bill in bills:
        for kind, (new, *kept, reused, output) in bill.items():
            sums = models.setdefault(prices.model_of(kind), [0] * 5)
            dollars, tokens = prices.worth({kind: (new, *kept, reused, output)})
            used = [new + sum(kept), reused, output]
            for i, n in enumerate([*used, dollars, sum(used) - tokens]):
                sums[i] += n
    for model, (new, reused, output, dollars, unpriced) in models.items():
        if new or reused or output:
            rows.put(
                "model_days",
                (key, day, model),
                session_id=key,
                day=day,
                model=model,
                new_input=new,
                reused_input=reused,
                output=output,
                dollars=round(dollars, 6),
                unpriced=unpriced,
            )


def put_tokens(rows, key, state, place_of, shared):
    """A conversation about several tickets is divided by the folder it last worked in."""
    for day, whole in state["days"].items():
        parts, morning = {}, dt.datetime.fromisoformat(day).astimezone()
        for name, some in state.get("parts", {}).get(day, {}).items() if shared else ():
            if place := place_of(name, morning):
                parts[place] = [a + b for a, b in zip(parts.get(place, (0, 0, 0)), some, strict=True)]
        parts[""] = [n - sum(part[i] for part in parts.values()) for i, n in enumerate(whole)]
        bills = {}
        put_models(rows, key, day, state.get("bills", {}).get(day, {}).values())
        for name, bill in state.get("bills", {}).get(day, {}).items():
            place = (place_of(name, morning) if shared and name else None) or ""
            dollars, tokens = prices.worth(bill)
            sums = bills.setdefault(place, [0, 0])
            sums[0] += dollars
            sums[1] += tokens
        for place, (new_input, reused, output) in parts.items():
            if new_input or reused or output:
                dollars, priced = bills.get(place, (0, 0))
                rows.put(
                    "session_days",
                    (key, day, place),
                    session_id=key,
                    day=day,
                    place=place,
                    new_input=max(0, new_input),
                    reused_input=max(0, reused),
                    output=max(0, output),
                    dollars=round(dollars, 6),
                    unpriced=max(0, new_input + reused + output - priced),
                )


def place_of(state, tickets, agent=""):
    """The folder nearly all commands used, which is a ticket's or nobody's; without any folder, the only ticket whose
    file was opened. A Codex helper's log begins with a copy of the conversation that started it, so a folder named
    after the helper goes first."""
    folders, files = state.get("folders", {}), state.get("files", {})
    own = (
        [f for f in folders if f not in tickets and f.lower().endswith("-" + agent.lower())] if agent else []
    )
    if own:
        return max(own, key=folders.get), "worked in a folder with its own name"
    if folders:
        best = max(folders, key=folders.get)
        if folders[best] < 0.8 * sum(folders.values()):
            return None
        known = best in tickets
        return best, "worked in the ticket's folder" if known else "worked in a folder without a ticket"
    if len(files) == 1 and (only := next(iter(files))) in tickets:
        return only, "used only this ticket's file"
    return None


def builder(rows, session):
    """An agent from the command line that nobody seems to have started, such as a review that had to wait for its
    turn: it is put below the conversation that was building its ticket then."""
    if not session["ticket_id"]:
        return None
    assigned = str(rows.get("tickets")[session["ticket_id"]]["assigned"]).lower()
    tool = next((tool for tool in config.NAMES if assigned.startswith(tool)), None)
    then = [
        (other["started_at"], other["id"])
        for other in rows.get("sessions").values()
        if other["tool"] == tool
        and other["work"] == "coordinate"
        and other["started_at"] <= session["started_at"] <= other["last_active"]
    ]
    return max(then)[1] if then else None


def tool_of(key):
    return key.split(":")[0] if ":" in key else "codex"


def started_by(rows, key, at, launched):
    """The conversation that builds the ticket, or one of the same tool that just gave such a command; without a ticket, whoever gave it."""
    lead = builder(rows, rows.get("sessions")[key])
    same = [x for x in launched if not lead or tool_of(x[1]) == tool_of(lead)]
    return launcher_of(at, same) or lead


def work_from(agent):
    return work_of(agent) if agent else "unknown"
