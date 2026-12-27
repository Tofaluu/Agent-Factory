# F-006 What happened since I last looked

- **Status:** review
- **Kind:** medium  **Assigned:** claude  **Reviewer:** opus
- **Way:** reviewed

## What you will see

When you come back, Live tells you in a few lines what changed while you were away.

## How

- Merged, sent back, started, newly waiting for you, and the tokens used since the last visit.
- A visit counts as new after two hours away. The last visit is kept on this PC only.
- Nothing is shown when nothing happened or on the very first visit.

## Done when

- Right for a made-up night with one of each event. There is a test.
- Reloading the page or changing pages does not empty it. "Seen" does.
- Each line leads to its ticket.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

A note on Live between the heading and the alerts: since when, new tokens, and a line each for waiting for you, merged, sent back and started. Six tickets a line, the rest behind "more".

- `factory/visits.py` compares two pictures of the tickets, kept in `.data/last-visit.json`. `PUT /api/visit` says that the reader is here, or has seen the note.
- A visit is somebody using the page (pointer, keys, opening it). A page left open alone does not count.
- What happens after you are back is not added. Each ticket is told once, under the most important thing.
- "Merged" needs a merge commit. A ticket set to done without one is not told as merged.
- Tests: `test_what_happened_while_away`, `test_a_ticket_is_told_once`. Looked at in light, dark and 390 wide with real records and a made-up last visit.
