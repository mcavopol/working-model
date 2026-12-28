# Google: which tool for which step

Read `connected.md` first. These names come from Claude's Gmail and Google Calendar connectors and may differ. They're two separate connections, so one can work without the other.

| Step | Usual tool |
|---|---|
| Find a thread, sent replies or labeled mail | `search_threads`, with Gmail's own search: `in:sent`, `newer_than:30d`, `label:"Scheduling: open"` |
| Read a thread in full | `get_thread` |
| Find and read a waiting draft | `list_drafts`, full view. Threads don't show their drafts |
| Create a label | `list_labels` first, then `create_label` |
| Label a conversation | `label_thread`, with the label's ID, not its name. `unlabel_thread` removes it |
| Label one sent message | `label_message`, with the label's ID |
| Reply draft to everyone | `create_draft`, with `replyToMessageId` set to the newest message |
| A separate note to one person, such as a colleague | `create_draft` with no `replyToMessageId` |
| Fix a waiting draft | `update_draft` |
| Every calendar the user has | `list_calendars` |
| The user's events and holds | `list_events`, once per calendar |
| When colleagues are free | `list_events` with the colleague's address as the calendar, or `suggest_time` |
| Hold, or an event before its guests | `create_event` |
| Add guests, move a meeting, renew a hold | `update_event` |
| Release a hold, cancel a meeting | `delete_event` |
| Accept a guest's invite | `respond_to_event` |

**Email**
- Search results are previews. They can miss the newest message and alter addresses, so read the thread before deciding anything or copying an address.
- A reply draft doesn't copy the recipients. Fill in To and Cc yourself from the newest message: its sender and everyone on it, without the user.
- Write the draft as plain text. Markdown shows up as symbols. The user's signature isn't added unless you ask for it.
- Never use: `send_message`, `reply`, `forward`, or anything that trashes mail or marks spam. `reply` sends straight away.

**Calendar**
- `list_events` covers one calendar and about a week unless told otherwise. Give the calendar, start, end and time zone every time, and follow every page. `search_events` only sees the main calendar, so it can't show that a time is free.
- Skip calendars that aren't the user's commitments, such as holidays, birthdays or a colleague's they only follow. Unsure? Ask.
- `suggest_time` leaves out people whose calendars it can't see. Those people are unknown, never free. Its suggestions ignore the user's rules, so let the script choose.
- Pass events to the script with Google's own fields, including `attendees`, `transparency` or `availability`, and `eventType`. It reads them, all-day end dates included. All-day trips and conferences still need a `kind`, since Google often shows them as free (`script.md`).
- Hold: no attendees, private, shown as busy.
- Online meetings are Google Meet: ask for a Meet link when creating the event. If it doesn't come back, ask the user to add one, or use their own link.
- Changing or deleting an event emails its guests unless told not to. Leave that on when booking, moving or cancelling, after the user's yes.
