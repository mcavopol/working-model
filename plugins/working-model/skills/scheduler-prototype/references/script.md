# The script

All dates, zones, weekdays, open times and nudge timing come from this script, never from your head. Write the input as JSON, run it, use the answer as given. If the path below doesn't resolve, it's `scripts/sched.py` beside this skill's SKILL.md.

    python3 ${CLAUDE_SKILL_DIR}/scripts/sched.py slots input.json

Only text under `send` may go to guests. Everything under `private`, clashes included, is for the requester. On `"status": "error"` (exit code 2), fix what `errors` says and rerun. If it can't run, say so and stop.

| Command | Use it to |
|---|---|
| `slots` | find 2 or 3 times to offer, or windows for a group |
| `check` | test times or windows someone proposed, or recheck offers before a reply or invite |
| `intersect` | combine a group's replies |
| `format` | write known times in the guest's zone with the host's in brackets |
| `weekday` | check that a weekday matches a date, or find the next one |
| `leaks` | catch private names in a draft before a guest sees it |
| `nudge` | see what's due on each open thread, and when holds expire |

## Shared input (`slots`, `check`, `intersect`)

- `host_zone` (needed), `now` (defaults to this machine's clock), `length_minutes` (30), `this_thread`, `label` (who the hold is for).
- `people`: the host side. Each has `name`, `calendars`, and optionally `required` (true), `zone`, `hours`, `free`, `cannot`, `away`.
- `calendars`: `{"name", "loaded": true, "covers": ["2027-01-04", "2027-01-19"], "events": [...]}`. List every calendar. If one failed, give `"loaded": false`; it will never read as free. `covers` is the first and last date you actually loaded. Load from today through at least 14 days ahead.
- `events`: `title`, `start`, `end`, `show_as` (busy, tentative, oof, free), and `all_day`, `response`, `location` where known. Copy all of them, free ones too. List each occurrence of a repeating event. Outlook's and Google's own field names, times and zone names work. For Google, include `attendees`, `transparency` or `availability`, and `eventType`, which say whether the event really blocks.
  - `in_person`: say true or false if the location doesn't make it clear. `travel_before` and `travel_after`: minutes, if known. Otherwise 30 is assumed.
  - `kind` settles an unclear event: `meeting`, `tentative`, `hold`, `travel`, `away`, or `ignore` (doesn't block).
  - `thread` on a hold says which thread it's for. With the same `this_thread`, a thread's own holds don't block it.
  - All-day: give `last_day`. Outlook and Google both report an all-day event's end as the day after it finishes, so subtract a day, unless you pass Google's `end` object (`{"date": ...}`) untouched. A bare `end` date is read as the last day.
  - An all-day trip, conference or anything marked "attending" takes the day even if it's shown as free: say `"kind": "travel"` or `"away"`. Birthdays and reminders are `ignore`.
- `free`, `cannot`: windows someone typed or wrote, such as `{"date": "2027-01-06", "after": "1 PM", "before": "4 PM"}` or `{"start", "end"}`, in that person's zone. `free` replaces their usual hours and stands in for a calendar that didn't load.
- `away`: `[{"from": "2027-01-12", "to": "2027-01-14", "zone": "America/New_York"}]` uses local hours there. An all-day trip on the calendar still blocks the day, so mark that event `ignore` if they can take meetings.
- `guests`: `name`, `zone` (one zone for the whole run, needed; ask if unknown. If a guest changes zones partway through, run once for each part, with `not_before` and `not_after`), and optionally `required`, `hours`, `holidays`, `free`, `cannot`, `zone_label`.
- `other_offers`: every time offered on other open threads, `{"start", "end", "thread"}`.
- One-off changes: `hours` (["08:00","17:00"]), `buffer_minutes` (15), `clear_before_minutes`, `in_person` with `travel_minutes`, `not_before`, `not_after`, `weekdays`, `between` (host's clock), `count` (3), `days_ahead` (14), `max_days_ahead` (42).
- `holidays`: `"us_federal"` unless changed. Use `"none"`, a list of dates, or `{"add": [], "remove": ["2027-01-18"]}`. Skipped days are listed in the answer.

Times with no zone or offset are read in the calendar's zone, then that person's.

## What each command adds

- `slots`: `mode` "windows" for groups. `named_times`: times the requester asked for by name, offered even over a clash, with the clash in `tell_requester_first`. Several threads at once: put shared fields at the top and `"requests": [{"this_thread", "guests", ...}]`, most important first; no slot is given twice.
  - `status`: `ok`; `calendar_missing` (`unconfirmed` lists times open on the calendars that did load; draft with them, and ask the user to check them before sending); `load_more_calendar` (load the dates in `dates_not_loaded`, rerun); `few_options`, `no_times` (see `one_change_away`); `no_shared_hours` (see `exceptions`, which need the requester's yes). `spares_if_requester_wants_another` has more open times, for swaps.
- `check`: `proposed`: `[{"start", "end", "zone", "by", "weekday", "requester_named"}]`. Leave out `end` for a single time. An `end` longer than the meeting makes it a window. `by` is the guest who proposed it, whose own usual hours are then ignored.
  - `verdict`: `works`, `ask_requester` (only bends hours, buffer or notice), `no`, `unknown` (nothing against it on the calendars that loaded, but one is missing), `works_but_tell_requester` (they named it; tell them the clash).
- `intersect`: `offered` windows (host's clock) and each guest's `free` or `cannot`, or `"replied": false`. Include `people` so calendars are rechecked. `status`: `match`, `waiting`, `no_match` (with `ideas_for_requester`), `calendar_missing`.
- `format`: `{"host_zone", "guest_zones": [], "input_zone", "times": [{"start", "end"}]}`.
- `weekday`: `{"zone", "items": [{"date": "2027-01-05", "weekday": "Tuesday"}]}`. If they disagree, `ask` holds the question.
- `nudge`: `{"host_zone", "threads": [{"thread", "sent_at", "guest_zone", "nudges_sent": [], "heads_up_given", "do_not_nudge", "replied", "reply_times": [], "offered": []}]}`. `sent_at` is the first unanswered message. `reply_times` are the dates and times of at least three past replies, in their zone. Follow `do_now`.
- `leaks`: `{"draft": "...", "thread": "...", "private": ["titles, guests and companies from calendars and other threads"]}`. `matches` lists private words that are in the draft and not in the thread. It catches copied names, not paraphrases such as "after my hospital call", so still read the draft yourself.

## Example

```json
{"now": "2027-01-04T09:00", "host_zone": "America/Chicago", "this_thread": "Dr. Lee intro",
 "people": [{"name": "Host", "calendars": [{"name": "Work", "loaded": true, "covers": ["2027-01-04", "2027-01-19"],
   "events": [{"title": "Review", "start": "2027-01-05T09:00", "end": "2027-01-05T10:30", "show_as": "busy"},
              {"title": "Boston trip", "start": "2027-01-06", "last_day": "2027-01-07", "all_day": true}]}]}],
 "guests": [{"name": "Dr. Lee", "zone": "Europe/Dublin"}],
 "other_offers": [{"start": "2027-01-08T09:00", "end": "2027-01-08T09:30", "thread": "Acme"}]}
```

`send.times` comes back as below. January 5 lost to its meetings, the trip blocks the 6th and 7th, and 9:00 on the 8th is on offer to Acme.

    Friday, January 8, 4:00 PM Dublin time (10:00 AM CT)
    Monday, January 11, 3:00 PM Dublin time (9:00 AM CT)
    Tuesday, January 12, 3:00 PM Dublin time (9:00 AM CT)

`private.offers` gives each one's `start`, `end`, `why` and a ready `hold` (title, start, end, expiry). A hold expires when its slot starts, if that comes before the three days are up.
