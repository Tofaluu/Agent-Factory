# F-005 Was this ticket expensive?

- **Status:** review
- **Kind:** medium  **Assigned:** claude  **Reviewer:** opus
- **Way:** reviewed

## What you will see

On a ticket's page you see whether it cost more than usual, and which part made it so.

## How

- Compare its new input, reviews and time with the finished tickets of the same project.
- Say it in one sentence, such as "Used more than 9 of 10 finished tickets, mostly in reviews".
- Say nothing when there are too few finished tickets or the ticket's sessions are not known.

## Done when

- The sentence is right for three tickets counted by hand: a cheap one, a usual one and C-139.
- An unfinished ticket says "so far".
- With fewer than 8 finished tickets no comparison is shown. There is a test for each.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

One sentence under "What it took" on a ticket's page, made in `compare.py` from `compare_tickets.sql`.

- More or fewer than 8 of 10 finished tickets is unusual, anything between is "a usual amount". Tickets without known tokens are not counted.
- "Mostly" means more than half of the ticket's new tokens. Reviews and time are added only when they are in the top fifth.

Counted by hand from the base tables, beside 203 other finished tickets with known tokens (2026-12-26):

| Ticket | New tokens | More than | Less than | The page says |
|---|---|---|---|---|
| K-030, cheap | 37,899 | 34 | 169 | Used fewer new tokens than 8 of 10 finished tickets. |
| C-097, usual | 174,882 | 107 | 96 | Used a usual amount of new tokens. |
| C-139 | 3,599,027, 51% in reviews | 203 | 0 | Used more new tokens than all other finished tickets, mostly in reviews, with more reviews and time than usual. |

C-139 also has the most reviews (17) and the most time (6 h 11 min).
