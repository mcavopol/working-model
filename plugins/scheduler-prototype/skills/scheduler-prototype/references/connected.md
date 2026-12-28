# Outlook: which tool for which step

These names come from Claude's Microsoft 365 connector and may differ. Pick by what a tool does, and read its parameters before first use. If a parameter isn't there, the feature isn't there. Check results instead of assuming.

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

- Creating or changing an event that has attendees emails them immediately. Deleting one can too.
- When adding guests, change only the guest list. Rewriting the body of an event can break its Teams link.
- Availability tools don't know the user's rules or this skill's holds. Use them to see colleagues' busy times, and let the script choose.
- Label search may not work. If it doesn't, find open threads through holds and recent mail, and check their labels. Never report "nothing open" on a failed search.
- Each calendar write may bring up its own approval box. Warn the user once: one yes here can still mean a tap per event. Don't suggest "Always allow", because the tool that makes holds also sends invites.
- Never use: `outlook_send_mail`, `outlook_send_draft`, `outlook_forward_mail`, or anything that trashes mail or edits inbox rules.
- Only one Microsoft account connects at a time. Another connected calendar, such as Google, follows the same steps.

## Settings that hold whatever this skill says

The connector's own permissions sit outside this skill, so no update can change them. The setup check suggests that the user or their administrator sets sending and forwarding mail to **Blocked**, and creating, changing and deleting events to **Always ask**. Leave labels and drafts as they are.
