# Sprint 1: see what the factory is doing

**Goal.** Understand what the factory does while it runs, and where it loses time and tokens, on a page that is simple and pleasant to use.

| Ticket | State |
|---|---|
| The live view: Live, Tickets, Bottlenecks, Compare | done after two reviews: 7 serious findings, then 1, all corrected |
| F-003 All tickets is easy to look through | done with the live view |
| F-004 What the tokens went to, in fewer rows | done with the live view |
| F-007 Reviews are counted the same everywhere | done with the live view |
| F-005 Was this ticket expensive? | done, reviewed |
| F-006 What happened since I last looked | done, reviewed |
| F-008 Work without a ticket gets its name | done, reviewed |
| F-001 More than one project | later |
| F-002 Compare two ways of working | later |

## How

A new agent that sees only the repository and its ticket builds each one on a branch of its own and runs every check. Another agent with fresh eyes reviews it, at most two rounds. What is still open after that is written down.

**What was dropped.** The first plan compared three tickets with a review against three without. The live view took over three of the six, and one pair would show nothing, so there is no comparison in this sprint.

**What the reviews were worth.** They found eight serious mistakes that every test had passed, such as time credited to the wrong script. Each was a wrong number or state on the page. The corrections after the second review were checked against the reviewer's own counts, not reviewed again.

## Rules

- After building starts, a ticket's "Done when" does not change.
- The app never writes to a watched project, uses no AI while running, and only this PC can open it.
- Short words, few of them. A page that needs an explanation needs a change.
