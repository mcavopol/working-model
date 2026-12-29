# Microsoft 365: which tool for which step

Read `connected.md` first. These names come from Claude's Microsoft 365 connector and may differ.

| Step | Usual tool |
|---|---|
| Find a thread, sent replies or labeled mail | `outlook_email_search` |
| Read a message or event in full | `read_resource` |
| The user's events and holds, all pages | `outlook_calendar_search` |
| When colleagues are free | `outlook_find_available_time` or `find_meeting_availability` |
| Create a label (Outlook calls it a category) | `outlook_create_label` |
| Label a conversation | `outlook_modify_thread_labels` |
| Label one sent message | `outlook_modify_labels` |
| Reply draft to everyone | `outlook_create_reply_all_draft` |
| A separate note to one person, such as a colleague | `outlook_create_draft`, never a reply on the guests' thread |
| Fix a waiting draft | `outlook_update_draft` |
| Hold, or an event before its guests | `outlook_create_event` |
| Add guests, move a meeting, renew a hold | `outlook_update_event` |
| Release a hold, cancel a meeting | `outlook_delete_event` |
| Accept a guest's invite | `outlook_respond_to_event` |

- One connection covers email and calendar, and only one Microsoft account connects at a time.
- Outlook calls a label a category. Label search may not work.
- Online meetings are Teams. When adding guests, change only the guest list: rewriting the body of an event can break its Teams link. No link on the event? Ask the user to switch on Teams in Outlook.
- Notes on a hold may not come back when you read the calendar.
- Never use: `outlook_send_mail`, `outlook_send_draft`, `outlook_forward_mail`, or anything that trashes mail or edits inbox rules.
