-- Commands by the scripts in them: how long they took, and how much of that ended in an error. Not every log tells whether a command failed.
SELECT names, count(*) AS times, sum(seconds)::bigint AS seconds, percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) AS usual, count(failed) AS known, count(*) FILTER (WHERE failed) AS failed,
  coalesce(sum(seconds) FILTER (WHERE failed), 0)::bigint AS failed_seconds, count(*) FILTER (WHERE again) AS again, coalesce(sum(seconds) FILTER (WHERE again), 0)::bigint AS again_seconds,
  count(*) FILTER (WHERE behind) AS behind, coalesce(sum(seconds) FILTER (WHERE behind), 0)::bigint AS behind_seconds
FROM runs WHERE day > %(today)s::date - %(days)s AND cardinality(names) > 0 GROUP BY names
