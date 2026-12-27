-- How many reviews a finished ticket needed until its last approval, for those approved in this time.
WITH counted AS (
  SELECT a.ticket_id, count(*) AS reviews FROM attempts a JOIN tickets t ON t.id = a.ticket_id AND t.status LIKE 'done%%'
  WHERE a.role = 'review' AND a.outcome IN ('approved', 'changes needed') GROUP BY a.ticket_id HAVING max(a.day) FILTER (WHERE a.outcome = 'approved') > %(today)s::date - %(days)s)
SELECT least(reviews, 6) AS reviews, count(*) AS tickets, array_agg(ticket_id ORDER BY ticket_id) AS ids FROM counted GROUP BY 1 ORDER BY 1
