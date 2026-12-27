-- Every conversation and helper by name, for the search. The page does the searching, so it answers at every letter.
SELECT id, tool, agent, goal, ticket_id, folder, started_at FROM sessions ORDER BY last_active DESC LIMIT 5000
