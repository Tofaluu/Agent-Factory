# F-007 Reviews are counted the same everywhere

- **Status:** open
- **Kind:** hard  **Assigned:** claude  **Reviewer:** none
- **Way:** solo  **Pair:** C
- **Depends on:** F-001, F-002

## What you will see

A ticket never says "0 reviews" beside tokens that went to reviews.

## How

- Now: 6 tickets used 0.9M tokens for reviews but show 0 reviews, such as C-061 and C-136. Their reviews were done by helpers and left no result file.
- Find out from the records which of these really were reviews and what they said.
- Where the result is unknown, say "reviewed, result not recorded". Never invent a verdict.

## Done when

- Each of the 6 tickets is explained in the ticket's Handoff, with the record that proves it.
- The count of reviews with a verdict, and Compare, do not change unless a real verdict was found.
- A helper that only looked something up is not counted. There is a test for each case.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

Not started.
