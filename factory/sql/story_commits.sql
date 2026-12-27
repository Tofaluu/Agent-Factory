SELECT sha, at, subject, is_merge FROM commits WHERE ticket_id = %(id)s ORDER BY at, sha
