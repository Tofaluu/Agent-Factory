# F-001 The app follows more than one project

- **Status:** open
- **Kind:** preparation  **Assigned:** claude  **Reviewer:** opus

## What you will see

You choose between the game and this app at the top of the page. Each project has its own tickets, costs and comparisons, and nothing is mixed.

## How

- A list of projects in one settings file in `.data/`, with name and folder. Without the file it works as today.
- Each project gets its own database, so equal ticket numbers cannot clash and the schema stays as it is.
- The chosen project is part of the page address, so a link and the Back button keep it.
- A project without job folders or `STATE.md` works: this app has neither yet.
- Notifications name the project.

## Done when

- Both projects are read each minute, and every number of the game is the same before and after (`.data/same.py`, plus ticket and review counts).
- A test with two small projects that both have a ticket F-001: no number of one appears in the other.
- A project whose folder is missing shows a clear message and the other one still works.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

Not started.
