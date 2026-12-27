-- Commands by the scripts in them. seconds: how long agents waited for them, so two at once do not count twice. usual: how long one takes from start to end.
SELECT names, count(*) AS times, sum(held)::bigint AS seconds, percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds) AS usual, count(failed) AS known, count(*) FILTER (WHERE failed) AS failed,
  coalesce(sum(held) FILTER (WHERE failed), 0)::bigint AS failed_seconds, count(*) FILTER (WHERE again) AS again, coalesce(sum(held) FILTER (WHERE again), 0)::bigint AS again_seconds,
  count(*) FILTER (WHERE behind) AS behind, coalesce(sum(seconds - held) FILTER (WHERE behind), 0)::bigint AS alongside
FROM runs WHERE day > %(today)s::date - %(days)s AND cardinality(names) > 0 GROUP BY names
