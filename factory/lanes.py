"""Turns the sessions of some hours into the rows of the Live page: one lane for each job, the agents that people talk
to first, and below each the helpers it started."""

import re
from dataclasses import asdict, dataclass, field

from . import activity, config, sessions, trouble
from .logs import by_script, key_of, launcher_of, parent_of
from .projects import called, root_of, ticket_in
from .state import step


@dataclass
class Worker:
    """One session in the time shown."""

    id: str
    tool: str
    state: dict
    acts: list
    going: list  # what it is doing at this moment
    parent: str | None
    ticket: str | None
    folder: str | None
    about: str | None
    agent: str
    work: str
    goal: str | None
    round: int | None

    @property
    def begins(self):
        return self.acts[0][0] if self.acts else None

    @property
    def unnamed(self):
        return self.agent == self.tool

    @property
    def talks(self):
        """A conversation with a person."""
        return not self.parent and self.unnamed and self.work in ("coordinate", "unknown")


@dataclass
class Lane:
    """One row. Helpers with the same name and work share it, so that a third review stands beside the first two."""

    id: str
    name: str
    tool: str
    lead: bool
    group: str
    ticket: str | None = None
    folder: str | None = None
    about: str | None = None
    goal: str | None = None
    step: list | None = None
    note: str | None = None  # what it says it is doing
    last: list | None = None  # the last file or script with a name
    round: int | None = None
    trouble: dict | None = None
    jobs: int = 0
    acts: list = field(default_factory=list)
    runs: list = field(default_factory=list)
    spent: list = field(default_factory=list)
    now: list | None = None
    since: int | None = None
    who: str | None = None  # the session that is at work, or waits for its helpers
    turn: int | None = None  # when it began with this
    task: str | None = None  # what a helper was asked to do
    talk: dict | None = None  # see talk.py

    def meets(self, worker):
        """Were both at work at once? Then they need two lanes."""
        if not self.acts or not worker.acts:
            return False
        return worker.acts[0][0] < self.acts[-1][1] and self.acts[0][0] < worker.acts[-1][1]


def build(logs, known, usual, start, end, now):
    """logs: (path, state) of each session. known: what the last import found out about them. usual: how long each
    script usually takes. Returns the lanes in the order to show them."""
    people = workers(logs, known, start, end, now)
    lanes = fill(people, usual, start, end, now)
    add_absent_leads(lanes, people)
    order = in_order(lanes, end)
    number_talks(order, people, end)
    return [asdict(lane) for lane in order]


def workers(logs, known, start, end, now):
    launched = [(at, key_of(path, s)) for path, s in logs for at in s.get("launched", ())]
    roots = {id(s): s.get("root") or root_of(s.get("cwd", "")) for _, s in logs}
    projects = called(set(roots.values())) if config.REPO is None else {}
    people, scripts = {}, {}
    for path, state in logs:
        key, script = key_of(path, state), by_script(path, state)
        row = known.get(key) or {}
        going = activity.current(state, now) if end >= now else []
        parent = row.get("parent") or parent_of(path, state)
        if script and not parent:
            parent = launcher_of(activity.seconds(state["at"]), launched)
        people[key] = worker = Worker(
            id=key,
            tool=state["tool"],
            state=state,
            acts=within([*state.get("acts", ()), *going], start, end),
            going=going,
            parent=parent,
            ticket=row.get("ticket_id") or ticket_in(state.get("cwd", "")),
            folder=row.get("folder"),
            about=row.get("about"),
            agent=row.get("agent") or state.get("agent") or state.get("title") or state["tool"],
            work=row.get("work", "unknown"),
            goal=state.get("goal") or row.get("goal") or row.get("title"),
            round=row.get("round"),
        )
        if projects and not parent:
            worker.about = projects[roots[id(state)]]  # several projects at once: say which
        if script and not parent and not worker.ticket:
            # Nobody talks to these, and who started them is not known: one group for each project.
            worker.agent = config.NAMES[state["tool"]] + " from a script"
            first = scripts.setdefault((worker.agent, worker.about), key)
            worker.parent = first if first != key else None
    return people


def within(acts, start, end):
    return [[max(a[0], start), min(a[1], end), *seen(a)] for a in acts if a[1] > start and a[0] < end]


def seen(act):
    """A script that starts agents: its own agent waits for them."""
    launcher = act[2] == "run" and act[3].split(" + ")[0] in sessions.learned
    return ["wait", "", *act[4:]] if launcher else act[2:]


def lead_of(worker, people):
    """The agent at the top, whose helpers, and their helpers, it is among."""
    seen = set()
    while worker.parent in people and worker.id not in seen:
        seen.add(worker.id)
        worker = people[worker.parent]
    return worker


def fill(people, usual, start, end, now):
    lanes = {}
    busy = {lead_of(w, people).id for w in people.values() if w.going and w.parent}
    for worker in sorted(people.values(), key=lambda w: w.begins or end):
        top = lead_of(worker, people)
        lead = worker is top and worker.talks
        if not worker.acts and not (lead and worker.id in busy):
            continue
        # Agents that nobody is seen to lead stand together by their ticket: its builds and its reviews.
        group = "ticket " + top.ticket if top.ticket and not top.talks else top.id
        name = config.NAMES[worker.tool] if lead else named(worker)
        key = worker.id if lead else (group, name, worker.ticket, worker.about)
        while key in lanes and lanes[key].meets(worker):
            key = (key, "beside")
        if key not in lanes:
            lanes[key] = Lane(
                worker.id, name, worker.tool, lead, group, worker.ticket, worker.folder, worker.about
            )
        lane = lanes[key]
        add(lane, worker, start, end)
        if worker.going:
            lane.now, lane.since = worker.going[-1][2:], worker.going[-1][0]
            lane.trouble = trouble.of(worker.state, worker.going[-1], usual, now)
            lane.who, lane.turn = worker.id, worker.state.get("turn") or worker.going[0][0]
            lane.task = None if lead else worker.goal or worker.state.get("task")
        elif lead and end >= now and not lane.now:
            lane.now, lane.since = ["helpers" if worker.id in busy else "yours", ""], worker.state.get("upto")
            lane.who = worker.id if worker.id in busy else None
    return lanes


def add(lane, worker, start, end):
    state = worker.state
    lane.jobs += 1
    lane.goal, lane.step, lane.round = worker.goal, step(state), worker.round
    lane.note = state.get("note") or state.get("task")
    lane.acts = sorted(lane.acts + worker.acts)
    ran = [
        [at, min(took, end - at), names, bad]
        for at, took, names, bad, *_ in state.get("runs", ())
        if start <= at < end and not sessions.learned & set(names)
    ]
    lane.runs = sorted(lane.runs + ran, key=lambda run: run[0])
    lane.last = next((a[2:4] for a in reversed(lane.acts) if a[3] and a[2] in ("write", "run")), None)
    lane.spent = sorted(lane.spent + [s for s in state.get("spent", ()) if start - 59 <= s[0] < end])


def add_absent_leads(lanes, people):
    """A lead that did nothing itself in this time still stands above its helpers."""
    led = {lane.group for lane in lanes.values() if lane.lead or lane.id == lane.group}
    for group in {lane.group for lane in lanes.values()} - led:
        if group in people and people[group].unnamed:
            lead = people[group]
            lanes[group] = Lane(
                group,
                config.NAMES[lead.tool],
                lead.tool,
                True,
                group,
                about=lead.about,
                goal=lead.goal,
                jobs=1,
            )


def in_order(lanes, end):
    """Groups by when they began, each with its lead first."""

    def begins(lane):
        return lane.acts[0][0] if lane.acts else end

    first = {}
    for lane in lanes.values():
        first[lane.group] = min(first.get(lane.group, end), begins(lane))
    return sorted(lanes.values(), key=lambda l: (first[l.group], l.group, not l.lead, begins(l)))  # noqa: E741


def number_talks(order, people, end):
    """Two conversations with Codex: Codex and Codex 2, by which began first, whatever part of the day is shown."""
    talks = {}
    for worker in sorted(people.values(), key=lambda w: w.state["at"]):
        begun = activity.seconds(worker.state["at"]) < end
        lately = worker.state.get("seen", 0) > end - 86400
        if worker.talks and begun and lately:
            talks.setdefault((worker.tool, worker.about), []).append(worker.id)
    leads = [lane for lane in order if lane.lead]
    for lane in leads:
        same = [other for other in leads if (other.tool, other.about) == (lane.tool, lane.about)]
        ids = talks.get((lane.tool, lane.about), [])
        if len(same) > 1 and lane.id in ids[1:]:
            lane.name += " %d" % (ids.index(lane.id) + 1)


def named(worker):
    """school_live -> School live. A helper without a name of its own is called after its work."""
    if worker.unnamed:
        return {"review": "Review", "build": "Build"}.get(worker.work, "Helper")
    words = re.sub(r"(?<=[a-z])(\d{2,3})$", r" \1", worker.agent)
    words = re.sub(r"_+|(?<=[a-z])-(?=[a-z])", " ", words).strip()
    return words[:1].upper() + words[1:]
