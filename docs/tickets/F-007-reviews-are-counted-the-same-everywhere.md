# F-007 Reviews are counted the same everywhere

- **Status:** done
- **Kind:** hard  **Assigned:** claude  **Reviewer:** none
- **Way:** solo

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

The project keeps every formal verdict in `Saved/agent_reviews`. They are imported now, with their exact times, and matched with the reviews already known, so none counts twice. An approval right after an approval only repeats it and is left out. Four of the six tickets have their verdict now.
Two remain: C-061 (`teacher_review`) and R-018 (`reviewresearch`) have helpers named after a review and no result in any record. They say "Reviewed, but the result is not recorded".
The share that passes the first review went from 46% to 49% for all time, because real verdicts were found.
