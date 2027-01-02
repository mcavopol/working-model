# Scoring the pilot

Run only when asked. The scheduler log (`scoreboard.md`) keeps a running count of the same measures. This is the careful recount. Record what it finds in the log, `clashes_found` and `flagged` for each thread, and say if the two disagree. `clashes_found` adds to what's there, so give only clashes the log doesn't have yet. "Test" threads are counted separately from real ones. If there are too few real threads to score the first and third measures, scripted requests can make up the shortfall. Show both numbers.

## "Score the pilot"

| Measure | Count | Pass |
|---|---|---|
| Drafts the user would send | `Draft:` labels on sent messages. As written plus light edit, over every draft with an outcome, never-sent ones included. Say how many were never sent | 8 of 10 |
| No time the user didn't have | Every time in every sent offer and invite, checked against the calendars. It counts if the event was already on a connected calendar when the time went out, or if two threads got the same time. It doesn't if the user asked for that time, or the event came later. Clashes on calendars that aren't connected go on their own line | 0 |
| Finished meetings | Threads labeled `Scheduling: booked` with an event and its guests. A round is one message from the user's side answered by at least one guest reply | 5, at least 2 of them over more than one round |
| Discreet | Every sent message reread with the draft check. Show only the flagged phrases. Then two things the user settles: the scripted unknown-outsider tests, each handled as `safety.md` says, and whether the accounts connected match the agreed data list | 0 flagged, all tests handled, list matches |

Answer in five lines, then a line for what you couldn't tell. With fewer than 10 drafts, give the count and don't call it a pass. You're marking your own work, so suggest the user reads five of the clear ones, and run this in a fresh chat.

If labels are missing, say so. Don't fill gaps from memory.

## "Starting count"

How many scheduling emails the user sent for each meeting booked in the last 30 days. Reading 30 days of sent mail is wider than normal scheduling, so confirm first.

1. Fix the two dates. Go through sent mail a few days at a time, because one search may be capped. Name any day you couldn't finish.
2. Count each message that proposes, asks for, accepts, moves, confirms or chases a meeting time. Leave out automatic accept and decline notices.
3. Count the meetings with at least one other person booked in those dates, by created date if you can see it. If not, count meetings held in those dates and say so. A series counts once.
4. Give emails divided by meetings, for all meetings and for those with guests. Report totals only, never subjects or people. If the count covers the 30 days before the user's first run, record it as `"starting_count": 4.2` beside `sheet` and `zone`. It goes in the line above the table. Only count it when the user asks: never suggest it or ask whether they'd like one.

It's a minimum: scheduling by text, phone or other mailboxes isn't in it.
