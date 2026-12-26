# Sprint 1: the factory builds its own app

**Goal.** Six useful improvements, and a first answer to one question: when is a separate review worth what it costs?

**Why this app.** Its tickets are small, quick to check, and cannot break the game.

## Order

1. **Preparation**, not part of the comparison: F-001 (more than one project), F-002 (compare two ways of working).
2. **Six tickets in three pairs.** Both tickets of a pair are about the same size. A random draw decided which one gets a review, before any work began.
3. **Blind check** of all six, then the result.
4. A design pass follows after the sprint.

| Pair | Size | Solo | With review |
|---|---|---|---|
| A | small | F-003 All tickets is easy to look through | F-004 What the tokens went to, in fewer rows |
| B | medium | F-006 What happened since I last looked | F-005 Was this ticket expensive? |
| C | hard | F-007 Reviews are counted the same everywhere | F-008 Work without a ticket gets its name |

## The two ways

- **Solo.** One agent builds it and runs every check. If all are green, it is merged.
- **With review.** The same, and then another agent with fresh eyes reviews it. At most two rounds. What is still open after that is written down, not argued about.

Everything else is equal: both use a new Opus agent that sees only the repository and its ticket, on a branch of its own. The two of a pair are built one after the other.

## What is measured

| Measure | How |
|---|---|
| Problems left | The blind check, see below. This one counts most |
| New input tokens | From the session logs, reviews included |
| Time | From the first commit to the merge |
| Rounds | Reviews with a verdict |

**Blind check.** Another agent gets the six finished changes in random order, each as one difference, without knowing which had a review. It tries each "Done when" line and looks for faults.
Serious: a wrong number, lost data, or something in the ticket that does not work. Small: everything else.

## What we decide with it

- The reviewed three have fewer serious problems: keep reviews for this kind of ticket.
- No difference, and reviews cost much more: build small tickets solo, and review only what is hard to undo.
- Mixed: another six tickets before deciding.

Six tickets show only a large difference. This is a first look, not a proof, and the app will say "too few tickets" about it.

## Rules

- Every ticket is looked over by the owner before building starts. After that its "Done when" does not change.
- The app never writes to a watched project, uses no AI while running, and only this PC can open it.
- Stop and ask the owner if a ticket turns out twice as large as its pair.
