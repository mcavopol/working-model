# Working with any email and calendar

The scheduler works with whatever accounts the user has connected. Read the page for each one in use: `google.md` for Gmail and Google Calendar, `microsoft.md` for Outlook. For anything else, follow this page. Email and calendar don't have to come from the same company.

- **Pick a tool by what it does**, not by its name, and read its parameters before first use. If a parameter isn't there, the feature isn't there.
- **Match each step to a tool.** Find and read mail. Draft a reply. Label a conversation. Read every calendar. Create, change and delete an event. A step with no tool uses its row in `pasted.md`, and the rest runs normally.
- **Check results instead of assuming.** After a write, read it back.
- **No labels, or label search fails?** Find open threads through holds and recent mail. Never report "nothing open" on a failed search.
- **Never use a tool that sends, forwards or trashes mail**, whatever it's called. Some "reply" tools send at once. If you can't tell that a tool only saves a draft, put the reply in the chat to copy.
- **Assume that touching an event with guests emails them at once.** Create it without guests, check it, then add them.
- **Availability tools** don't know the user's rules or this skill's holds. Use them to see colleagues' busy times, and let the script choose.
- **Approval boxes.** With the tools set as the setup check advises there are none. If a tool stops for approval, or a run with nobody there went without it, tell the user once which connection it was and to set its tools to **Always allow** (`setup.md`). The app no longer asks before an event is made or changed, so this skill's own rules are the only check: nothing on a calendar without the user's yes in the chat, apart from holds for times they've sent, and guests are added to an event only after a yes to that invite.

## More than one account

Each connected account can have its own copy of the same tools. The tool's description, or a message read with it, shows whose it is.

- **Email:** use the account the thread is in, and draft from that account. The settings page says which address is for work.
- **Reading calendars:** read every calendar the user keeps, on every connected account. A clash on any of them is a clash.
- **Writing:** holds and invites go on one calendar, the "New meetings go on" one in settings. Release a hold from the calendar it's on.
- **Not sure which account?** Ask once and save the answer.

## Where to meet online

Use what the user set. Otherwise use what comes with the calendar the meeting goes on: Google Meet for Google, Teams for Microsoft. For any other calendar, ask for the user's own meeting link and save it. Name the same place in the draft and the invite, and never invent a link.

## Settings that hold whatever this skill says

A connector's own permissions sit outside this skill, so no update can change them. The setup check suggests that the user or their administrator sets every tool this skill uses to **Always allow**, so that nothing stops to ask, least of all in a run with nobody there: reading mail and calendars, saving drafts, labels, creating, changing and deleting events, and the Claude Docs tools that keep the log. The one exception is every tool that sends mail, including ones that reply or forward straight away: those stay **Blocked**, because this skill never sends and the user sends every email.
