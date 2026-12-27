# F-008 Work without a ticket gets its name

- **Status:** review
- **Kind:** hard  **Assigned:** claude  **Reviewer:** opus
- **Way:** reviewed

## What you will see

Live says "Square build and night" instead of "US04 3 helpers".

## How

- Now: folders such as US04-lamps appear as US04. The project's `STATE.md` has headings such as "US-05 · Midpoint selected" and "US-02 through US-04".
- Match them carefully, ranges too, and show the newest heading.
- On Bottlenecks the same work has the same name. Without a sure match it stays as it is.

## Done when

- Right for all US folders of the last week, checked by hand and listed in the Handoff.
- A folder that only looks similar gets no name. There is a test.
- The name goes away or changes when `STATE.md` does, at the next reading.
- All earlier tests pass, and the page was looked at in light, dark and 390 wide.

## Handoff

The importer reads the headings of `STATE.md` once a minute (`words.headings`) and stores a name for each folder with a sure match (`folder_names`). The newest heading, the one nearest the top, wins. Dates and words at the end that only say how far the work is, such as "ready for owner review", are left out. Live shows the name beside the helper, and in its details, also on a phone. Bottlenecks shows one row for all folders of the same named work.

Checked by hand against `STATE.md` on 2026-12-26, all 60 US folders of the last week (a code alone counts as a folder too):

| Folders | Result |
|---|---|
| US01, US05 to US14 (32 folders) | right. US05 has two headings and shows the newer one |
| US02, US03, US04 (9) | no name. Their only heading, "US-02 through US-04", is matched, but says only that the work stopped for a review |
| USBay (5), USDetail (7), USSchool (7) | no name, right: no heading has their code |

US14 began during the check and got its name at the next reading.

**Open.** The example at the top, "Square build and night", is in no heading of `STATE.md`, so US04 stays US04 until its heading says what the work is.

34 tests pass. Looked at in light, dark and 390 wide.
