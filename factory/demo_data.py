"""Three weeks of an invented ferry-booking project, written to .data/demo exactly as the agents would leave it."""

import datetime as dt
import json
import os
import random
import shutil
import subprocess
from datetime import timedelta

from . import config
from .demo_logs import Agy, Claude, Codex, agy_index

NAME = "Harbour"
HOME = config.DATA / "demo"
REPO = HOME / NAME
JOBS = REPO / "Saved/agent_jobs"
NOW = dt.datetime.now(dt.UTC).replace(microsecond=0)
BETTER_FROM = NOW - timedelta(days=7)  # a new rule began, and more work passes its first review since
TITLES = """Timetable for each pier|Search by date and pier|Seat count under load|Pay by card|Refund a cancelled trip|Ticket as a QR code|Scan tickets offline|Child and senior fares|Season tickets|Bikes and prams|Wheelchair spaces
Storm warnings on the booking page|Move passengers after a cancellation|Email with the ticket|Text message on delays|Crew rota|Captain's checklist|Fuel log|Fleet map|Arrival times from GPS|Group bookings|School trips|Invoices for companies
Price rules by season|Discount codes|Login without a password|Delete my account|Export for the accountant|Daily sales report|Rate limit on search|Faster timetable queries|Backup and restore|Error page in plain words|Keyboard use in the seat map
Contrast in dark mode|Printable timetable|Lost and found|Snack orders|Weather at the pier|Holiday timetable|Two trips in one booking|Seat map for the new ferry""".replace(
    "\n", "|"
).split("|")
GOALS = {  # what some of them are for; the others say nothing, as happens
    "Seat map for the new ferry": "The new ferry has two decks. Passengers choose a seat on either one, and see which seats are taken.",
    "Two trips in one booking": "Somebody who goes out and comes back on the same day pays once and gets one email with both tickets.",
    "Holiday timetable": "On public holidays the boats leave at other times. The timetable shows them without anybody changing it by hand.",
    "Weather at the pier": "Show wind and rain at the pier for the hours of the trip, so that people dress for it.",
    "Snack orders": "Passengers order coffee and sandwiches with their ticket, and the crew sees what to prepare for each trip.",
    "Lost and found": "The crew writes down what was found on board. A passenger can look for it by day and by boat.",
    "Printable timetable": "The harbour offices hang the timetable on the wall. It must fit on paper and be readable from two steps away.",
    "Price rules by season": "Summer weekends cost more than winter weekdays. The office sets the seasons itself, without a programmer.",
}
PROBLEMS = [
    (
        "missing-test",
        "missing_test",
        "Nothing tests a booking that is made twice within a second. Add a test that fails without the lock.",
    ),
    (
        "double-booking",
        "bug",
        "Two requests can take the last seat. The count is read before the row is locked.",
    ),
    (
        "wrong-time-zone",
        "bug",
        "The 00:10 sailing shows on the day before. The query compares UTC with the pier's own date.",
    ),
    (
        "no-screen-proof",
        "missing_proof",
        "The ticket asks for a picture of the page on a phone. There is none.",
    ),
    (
        "unclear-refund-rule",
        "unclear_ticket",
        "The ticket says that refunds are full and also that a fee is kept. Both cannot hold.",
    ),
    ("fare-rounding", "bug", "Three children at 4.35 come to 13.04. Add up in cents."),
    ("old-handoff", "paperwork", "The handoff describes the version before the last fix."),
    ("search-slower", "regression", "The new index made search by pier three times slower."),
]

STUCK, WAITS, ASKS, FORGOTTEN = 5, 6, 7, 20  # tickets with a story of their own, counted from the last


def write(path, text, at):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (at.timestamp(), at.timestamp()))


def ago(minutes=0, **more):
    return NOW - timedelta(minutes=minutes, **more)


class Harbour:
    """The project. It always comes out the same, apart from the time."""

    def __init__(self):
        self.rng = random.Random(7)
        self.commits, self.causes, self.logs = [], {}, 0

    def build(self):
        if HOME.exists():  # git's own files are read-only
            shutil.rmtree(HOME, onexc=lambda again, path, _: (os.chmod(path, 0o700), again(path)))
        for number, title in enumerate(TITLES, 1):
            self.ticket("F-%03d" % number, title, len(TITLES) - number + 1)
        self.long_conversation()
        self.crew()
        self.records()
        self.git()

    # Finished work, ticket by ticket

    def ticket(self, tid, title, left):
        rng = self.rng
        at = ago(days=18 - (len(TITLES) - left) * 0.42, hours=rng.random() * 5)
        worker = rng.choice(("codex", "codex", "claude"))
        self.commits.append((at, tid, "Start: " + title))
        if left <= 3:
            status = "open"
        elif left == ASKS:
            status = "blocked: needs owner (one page for all piers, or a page for each pier? Both are ready to print)"
        else:
            status = self.work_on(tid, worker, at, left)
        name = title.lower().replace(" ", "-").replace("'", "")
        reviewer = "codex" if worker == "claude" else "claude"
        write(
            REPO / f"docs/tickets/{tid}-{name}.md",
            f"# {tid} {title}\n\n- **Status:** {status}\n- **Assigned:** {worker}  **Reviewer:** {reviewer}\n"
            + (f"\n## Goal\n\n{GOALS[title]}\n" if title in GOALS else ""),
            ago(days=19),
        )

    def work_on(self, tid, worker, at, left):
        """Builds and reviews until it is approved, or as far as this ticket's story goes. Returns its status."""
        weights = (80, 15, 5, 0) if at > BETTER_FROM else (15, 40, 30, 15)
        rounds = self.rng.choices((1, 2, 3, 5), weights)[0]
        if left == STUCK:
            rounds, at = 5, ago(330)
        elif left == WAITS:
            rounds, at = 1, ago(420)
        job = JOBS / f"{tid}-{worker}-{at:%Y%m%dT%H%M%SZ}"
        reviewer = "codex-review" if worker == "claude" else "claude-review"
        write(job / "loop.json", json.dumps({"worker": worker, "reviewer": reviewer}), at)
        returning = self.rng.choice(PROBLEMS[:6])
        for number in range(1, rounds + 1):
            back = number < rounds or left in (STUCK, FORGOTTEN)
            at = self.round(
                job, number, tid, worker, at, self.problems(number, returning, left) if back else []
            )
        if left == WAITS:
            return "review"
        if left in (STUCK, FORGOTTEN):
            return "in progress"
        self.commits.append((min(at, ago(30)), tid, "Merge"))
        return "done"

    def problems(self, number, returning, left):
        """What a review found: one problem likes to come back."""
        others = self.rng.sample([p for p in PROBLEMS if p != returning], self.rng.randint(1, 2))
        again = number == 1 or left == STUCK or self.rng.random() < 0.5
        return [returning, *others[: 1 if number == 1 else 2]] if again else others

    def round(self, job, number, tid, worker, at, found):
        """One build, one check and one review. Returns when the next round can begin."""
        rng, begin = self.rng, at

        def file(part, text, when):
            write(job / f"round-{number}-{part}.txt", text, when)

        file("worker-prompt", "Build it.", at)
        at += timedelta(minutes=rng.randint(14, 50))
        file("worker-result", "Done.", at)
        file("worker-output", "", at)
        at += timedelta(minutes=3)
        slow = rng.random() < 0.12
        speed = "FAIL {} (timed out after 20 s, 20.0 s)" if slow else "PASS {} (ok, 6.0 s)"
        file(
            "check",
            "PASS tools/test_booking.py (ok, 4.1 s)\n{}\ncheck: {}\n".format(
                speed.format("tools/test_search_speed.py"), "red" if slow else "green"
            ),
            at,
        )
        file("reviewer-prompt", "Review it.", at)
        asked = at
        at += timedelta(minutes=rng.randint(2, 9))
        findings = "\n".join(f"- [finding:{name}] {words}" for name, _, words in found)
        said = "changes needed\n\n" + findings if found else "approved\n\nIt does what the ticket asks."
        file("reviewer-result", said, at)
        for position, (_, cause, _) in enumerate(found):
            self.causes[f"{job.name}/{number}/review#{position}"] = [cause, None]
        folder = REPO.parent / (NAME + "-wt") / tid
        self.session(worker, "builder", folder, begin, asked, rng.randint(60, 240) * 1000)
        reviewer = "codex" if worker == "claude" else "claude"
        self.session(reviewer, "reviewer", folder, asked, at, rng.randint(20, 70) * 1000)
        return at + timedelta(minutes=rng.randint(5, 60))

    def session(self, tool, agent, folder, begin, end, tokens):
        self.logs += 1
        name = "s%03d" % self.logs
        if tool == "codex":
            log = Codex(name, begin, folder, agent, rng=self.rng)
            log.work(begin, end, tokens)
            write(HOME / "codex" / (name + ".jsonl"), log.text(), end)
        else:
            log = Claude(name, folder, rng=self.rng)
            log.work(begin, end)
            write(HOME / "claude" / (NAME + "-made-up") / (name + ".jsonl"), log.text(), end)

    # What goes on right now

    def long_conversation(self):
        """Two weeks in one conversation: it reads itself again at every step, and fills the weekly limit."""
        resets = (NOW + timedelta(days=3, hours=5)).timestamp()
        begin = ago(days=15)
        log = Codex("long", begin, REPO)
        for day in range(16):
            log.used(
                begin + timedelta(days=day, minutes=-4 if day else 0),
                (day + 1) * 610_000,
                (day + 1) ** 2 * 5_400_000,
                limit=((day - 11) * 14, resets) if day > 11 else None,
            )
        write(HOME / "codex/long.jsonl", log.text(), NOW)

    def crew(self):
        """Two conversations with their helpers, at work until now. Seat map goes in circles."""
        lead = Codex("crew", ago(114), REPO, rng=self.rng)
        lead.work(
            ago(114),
            ago(seconds=5),
            420_000,
            running="check.py",
            says="I'll split this into parts and give each one to a helper.",
            asked="Finish the holiday timetable and the new seat map today. Ask me before you change prices.",
        )
        lead.says(
            ago(19),
            "Search, photos and fares are done. I'm putting them together while two helpers finish the rest.",
        )
        write(HOME / "codex/crew.jsonl", lead.text(), NOW)
        names = {"id": "crew", "thread_name": "Holidays and the new seat map"}
        write(HOME / "session_index.jsonl", json.dumps(names) + "\n", NOW)
        ticket = "F-%03d" % (len(TITLES) - 2)
        write(JOBS / f"{ticket}-codex-{NOW:%Y%m%dT%H%M%SZ}" / "prompt.txt", "Build it.", ago(9))
        helpers = (
            ("timetable_model", 108, 71, 160_000, "I'll build the table that holds each ferry's departures."),
            ("search_page", 104, 80, 90_000, "I'll let people search ferries by pier and day."),
            ("pier_photos", 101, 92, 30_000, "I'll shrink the pier photos so the page loads faster."),
            ("fare_rules", 63, 24, 210_000, "I'll work out the price for children and groups."),
            ("seat_map", 58, 0, 340_000, "I'll fix the seat map, which shows taken seats as free."),
            (
                "holiday_times",
                31,
                0,
                150_000,
                "I'll build the timetable for holidays, when fewer ferries sail.",
            ),
        )
        for number, (agent, begin, end, tokens, says) in enumerate(helpers):
            folder = REPO.parent / (NAME + "-wt") / ticket if agent == "holiday_times" else REPO
            log = Codex("crew%d" % number, ago(begin), folder, agent, parent="crew", rng=self.rng)
            until = ago(end, seconds=9)
            if agent == "seat_map":
                log.work(ago(begin), ago(26), tokens // 2, ends=False, says=says)
                log.circles(ago(26), until, "test_seat_map.py", tokens)
            else:
                log.work(ago(begin), until, tokens, running=None if end else "check.py", says=says)
            write(HOME / f"codex/crew{number}.jsonl", log.text(), until)
        self.chat()
        self.posters()

    def chat(self):
        folder = HOME / "claude" / (NAME + "-made-up")
        log = Claude("chat", REPO, rng=self.rng)
        log.titled("Season tickets and price rules")
        log.planned(["Read the price rules", "Season ticket table", "Prices on the booking page", "Tests"], 2)
        spans = ((117, 95), (88, 60), (52, 33), (12, 0))
        for begin, end in spans[:-1]:
            log.work(ago(begin), ago(end))
        log.said(
            ago(33, seconds=-2),
            {
                "type": "text",
                "text": "The table is ready.\n\nShall I show the prices on the booking page too?",
            },
            "end_turn",
        )
        log.work(
            ago(12),
            ago(0),
            running="check.py",
            asked="yes please",
            says="I'm adding the season prices to the booking page, then I'll run every check.",
        )
        write(folder / "chat.jsonl", log.text(), NOW)
        jobs = (
            ("Review the fare rules", ((94, 86), (59, 53), (22, 13))),
            ("Find slow queries", ((80, 62),)),
        )
        for number, (title, spans) in enumerate(jobs):
            log = Claude("helper%d" % number, REPO, rng=self.rng)
            for begin, end in spans:
                log.work(ago(begin), ago(end))
            path = folder / f"chat/subagents/agent-{number}.jsonl"
            write(path, log.text(), ago(spans[-1][1]))
            write(path.with_suffix(".meta.json"), json.dumps({"description": title}), NOW)

    def posters(self):
        """A conversation with Antigravity, which waits for an answer now."""
        log = Agy(rng=random.Random(11))
        for day in (9, 6, 2):
            begin = ago(days=day)
            log.work(
                begin, begin + timedelta(minutes=35), "Go on with the posters.", "The next poster is ready."
            )
        log.work(
            ago(44),
            ago(16),
            "Make a poster for each pier, with its departures this week.",
            "All six posters are drawn. Shall the pier's photo go behind the times, or above them?",
        )
        write(HOME / "agy/brain/posters/.system_generated/logs/transcript.jsonl", log.text(), ago(16))
        agy_index(HOME / "agy/conversation_summaries.db", [("posters", REPO, "Posters for the piers")])

    # The project's own records

    def records(self):
        write(
            REPO / "STATE.md",
            "# State\nWave: Bookings\n\n"
            "**Status** Search and payment are live on the test pier. Refunds are next.\n"
            "**Remaining** Refunds, storm warnings.\n"
            "**Blockers** The owner decides whether the timetable gets one page or a page for each pier.\n",
            ago(50),
        )
        causes = {"findings": self.causes, "not_findings": []}
        write(HOME / "data/suggested_causes.json", json.dumps(causes), NOW)
        rule = {
            "day": str(BETTER_FROM.astimezone().date()),
            "text": "Tickets list their tests before work starts",
        }
        write(HOME / "data/your-changes.json", json.dumps([rule]), NOW)

    def git(self):
        stream = ""
        for at, tid, subject in sorted(self.commits):
            text = f"[{tid}] {subject}"
            stream += "commit refs/heads/main\ncommitter Demo <demo@example.com> %d +0000\n" % at.timestamp()
            stream += "data %d\n%s\n" % (len(text.encode()), text)
        subprocess.run(["git", "init", "-q", str(REPO)], check=True, capture_output=True)
        subprocess.run(
            ["git", "-C", str(REPO), "fast-import", "--quiet"],
            input=stream.encode(),
            check=True,
            capture_output=True,
        )
