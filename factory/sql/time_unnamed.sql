-- Running time of commands without a name: code written on the spot, and those that only look at files.
SELECT coalesce(sum(seconds), 0)::bigint AS seconds FROM activity WHERE kind = 'run' AND name = '' AND day > %(today)s::date - %(days)s
