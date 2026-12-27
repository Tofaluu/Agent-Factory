-- What the other questions leave out, so that the page can say it.
SELECT count(*) FILTER (WHERE outcome = 'no clear verdict') AS unclear, count(*) FILTER (WHERE outcome IN ('approved', 'changes needed')) AS clear
FROM attempts WHERE role = 'review' AND day > %(today)s::date - %(days)s
