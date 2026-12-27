-- Lines of logs from the last seven days that this app could not understand, as after a new version of Codex or Claude Code.
SELECT coalesce(sum((state->>'unread')::int), 0)::int AS lines FROM log_positions
WHERE state ? 'unread' AND (state->>'seen')::bigint > extract(epoch FROM now() - interval '7 days')
