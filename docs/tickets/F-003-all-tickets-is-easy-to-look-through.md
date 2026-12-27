# F-003 All tickets is easy to look through

- **Status:** done
- **Kind:** small  **Assigned:** claude  **Reviewer:** none
- **Way:** solo

## What you will see

You find a ticket without scrolling through 246 rows, and the order makes sense.

## How

- Now: the page is 15,800 pixels long. It is sorted by the last change but shows the merge date, so a ticket from 9 days ago stands between tickets from 3 days ago.
- Group the tickets by week, newest first, by the date that is shown.
- Show the last two weeks at once and the rest on request. Searching still looks through all.

## Done when

- At first the page is at most 4,000 pixels long at 1280 wide with the game's records.
- The dates never go up when reading down.
- Searching for an old ticket finds it without opening anything first. Works with the keyboard and at 390 wide.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

Built with the live view: Tickets shows what needs you, what is under way and what is done by week, with a search.
