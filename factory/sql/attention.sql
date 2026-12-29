-- What deserves a look now. level says how bad it is; an alert the reader hid comes back when its level rises.
WITH verdicts AS (SELECT * FROM attempts WHERE role = 'review' AND outcome IN ('approved', 'changes needed')),
last_verdict AS (SELECT DISTINCT ON (ticket_id) ticket_id, outcome, ended_at FROM verdicts ORDER BY ticket_id, ended_at DESC, id DESC),
unfinished AS (SELECT id, title FROM tickets WHERE mine AND source <> 'commits' AND status NOT LIKE 'done%%' AND status !~* 'superseded|shelved'),
seen AS (SELECT ticket_id, max(at) AS at FROM (SELECT ticket_id, at FROM commits UNION ALL SELECT ticket_id, coalesce(ended_at, started_at) FROM attempts
    UNION ALL SELECT id, file_changed FROM tickets) x GROUP BY ticket_id),
topics AS (SELECT DISTINCT ON (ticket_id) ticket_id, topic, reviews FROM (
    SELECT a.ticket_id, coalesce(f.suggested_topic, replace(f.name, '-', ' ')) AS topic, count(DISTINCT a.id) AS reviews
    FROM findings f JOIN attempts a ON a.id = f.attempt_id GROUP BY 1, 2) t WHERE topic IS NOT NULL AND reviews > 1 ORDER BY ticket_id, reviews DESC, topic),
usual AS (SELECT role, percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM ended_at - started_at) / 60) AS minutes FROM attempts
    WHERE NOT day_only AND ended_at > started_at GROUP BY role),
week AS (SELECT sum(new_input + reused_input) AS input FROM session_days WHERE day > %(today)s::date - 7),
alerts AS (
  SELECT 'owner' AS kind, u.id AS about, u.title, 1::bigint AS level, t.waits AS detail, NULL::bigint AS amount, seen.at
    FROM unfinished u JOIN tickets t USING (id) LEFT JOIN seen ON seen.ticket_id = u.id WHERE t.status LIKE 'blocked: needs owner%%'
  UNION ALL
  SELECT 'loop', u.id, u.title, count(*), max(topics.topic), max(topics.reviews), max(v.ended_at)
    FROM unfinished u JOIN verdicts v ON v.ticket_id = u.id AND v.outcome = 'changes needed' JOIN last_verdict l ON l.ticket_id = u.id AND l.outcome = 'changes needed'
    LEFT JOIN topics ON topics.ticket_id = u.id JOIN seen ON seen.ticket_id = u.id AND seen.at > now() - interval '3 days' GROUP BY u.id, u.title
      HAVING count(*) >= 3 OR count(*) = 2 AND max(topics.reviews) >= 2  -- the same problem again: those tickets went on longest
  UNION ALL
  SELECT 'unmerged', u.id, u.title, 1, NULL, NULL, l.ended_at FROM unfinished u JOIN last_verdict l ON l.ticket_id = u.id AND l.outcome = 'approved' JOIN seen ON seen.ticket_id = u.id
    WHERE l.ended_at < now() - interval '2 hours' AND seen.at > now() - interval '3 days'
  UNION ALL
  SELECT 'slow', a.ticket_id, t.title, 1, a.role, round(usual.minutes)::bigint, a.started_at FROM attempts a JOIN tickets t ON t.id = a.ticket_id JOIN usual ON usual.role = a.role
    WHERE a.ended_at IS NULL AND t.status NOT LIKE 'done%%' AND a.started_at > now() - interval '90 minutes' AND now() - a.started_at > greatest(20, 3 * usual.minutes) * interval '1 minute'
  UNION ALL
  SELECT 'quiet', NULL, string_agg(u.id, ', ' ORDER BY seen.at DESC), count(*), NULL, NULL, min(seen.at) FROM unfinished u JOIN tickets t USING (id) JOIN seen ON seen.ticket_id = u.id
    WHERE seen.at < now() - interval '3 days' AND NOT (t.status LIKE 'open%%' AND NOT EXISTS (SELECT 1 FROM verdicts v WHERE v.ticket_id = u.id)) AND t.status NOT LIKE 'blocked: needs owner%%' HAVING count(*) > 0
  UNION ALL
  SELECT 'check', replace(c.suite, 'tools/', ''), NULL, count(*), CASE WHEN bool_and(c.reason LIKE 'timed out%%') THEN 'timeout' END, count(DISTINCT a.ticket_id), max(a.ended_at)
    FROM check_results c JOIN attempts a ON a.id = c.attempt_id JOIN tickets t ON t.id = a.ticket_id AND t.mine WHERE NOT c.passed AND a.ended_at > now() - interval '7 days' GROUP BY c.suite HAVING count(*) >= 3
  UNION ALL
  SELECT 'limit', concat_ws(' ', tool, minutes, to_char(resets_at, 'YYYY-MM-DD')), tool, CASE WHEN used >= 100 THEN 3 WHEN used >= 90 THEN 2 ELSE 1 END,
    CASE WHEN used >= 100 THEN 'out' WHEN used >= 80 THEN 'high' ELSE 'early' END, round(used)::bigint, CASE WHEN used < 80 THEN runs_out ELSE resets_at END
    FROM limits_now WHERE resets_at > now() AND (used >= 80 OR used >= 10 AND runs_out < resets_at - interval '12 hours')
  UNION ALL
  SELECT 'conversation', s.id, s.tool, 1 + floor(sum(d.new_input + d.reused_input) / 500000000)::bigint, to_char(s.started_at, 'YYYY-MM-DD'), sum(d.reused_input)::bigint, s.last_active
    FROM session_days d JOIN sessions s ON s.id = d.session_id CROSS JOIN week WHERE d.day > %(today)s::date - 7 AND s.last_active > now() - interval '2 days'
      AND NOT EXISTS (SELECT 1 FROM sessions n WHERE n.tool = s.tool AND n.folder IS NOT DISTINCT FROM s.folder AND n.work = 'coordinate' AND n.started_at > s.last_active)      -- the reader already began a fresh one
    GROUP BY s.id, s.tool, s.started_at, s.last_active, week.input HAVING sum(d.new_input + d.reused_input) > 0.25 * week.input AND sum(d.new_input + d.reused_input) > 100000000)
SELECT a.kind || ':' || coalesce(a.about, '') AS key, a.* FROM alerts a LEFT JOIN hidden_alerts h ON h.key = a.kind || ':' || coalesce(a.about, '')
WHERE h.key IS NULL OR a.level > h.level
ORDER BY array_position(ARRAY['owner', 'limit', 'loop', 'unmerged', 'slow', 'check', 'conversation', 'quiet'], a.kind), a.level DESC, a.at DESC
