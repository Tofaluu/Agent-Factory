SELECT coalesce(sum(new_input) FILTER (WHERE day BETWEEN %(before_from)s AND %(before_to)s), 0)::bigint AS before,
  coalesce(sum(new_input) FILTER (WHERE day BETWEEN %(after_from)s AND %(after_to)s), 0)::bigint AS after, min(day) AS first_day FROM session_days
