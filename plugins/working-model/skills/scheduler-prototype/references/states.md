# Where a thread stands

Nothing is saved between runs, so work it out from evidence each time. Evidence outranks memory: the sent email beats the hold, and the hold beats anything remembered.

- **Sent**: the user's last sent message on the thread and any times in it. This is the real offer, whatever the draft said. If sent mail doesn't show up, look for it separately before deciding nothing was sent.
- **Reply**: guest messages newer than Sent.
- **Holds**, any real **event** with these guests, the **label**, and any **unsent draft**.

## First, compare the holds with what was sent

| Found | Do |
|---|---|
| Sent times match the holds | Carry on |
| A sent time has no hold | Check it. Open: add the hold now, since sending was the user's yes (Holds, in SKILL.md), and say so. Clash: the draft swaps it for a new time, and the chat names what it clashed with, since the guest already has it |
| A held time wasn't sent | The user dropped it. Ready: release it |
| People were added or removed | The user's edit is the instruction. Use the sent list |

If the user sent a draft since the last run, also score it, as the end of this file says.

A hold past its expiry no longer protects anything. Unless this run renews it with a nudge, or its thread is about to be booked at that time, Ready: release it. On a stuck thread, put the release inside the closing question, so the thread appears once. Until it's released, still treat its time as offered to that guest.

## Then take the first state that fits

| State | Evidence | Do |
|---|---|---|
| Half booked | An event for this meeting, guests missing | Ready: check it and add the guests |
| Change asked | A guest writes after booking to move or cancel | Changes and cancellations, in SKILL.md |
| Being moved | The event is there, and the user has since sent new times to replace it | Leave the event. Work the new offer with the rows below, holds, replies and nudges included. Its clear yes updates this event |
| Booked | An event with the guests, at the agreed time, and no newer request or offer to move it | Ready: release leftover holds. Label booked. Until the meeting happens, look for later messages about it |
| Settled elsewhere | The user says so, or a new event with these guests and this purpose exists | Ready: name the event, release the holds, close. If it could be a different meeting, ask |
| Needs the user | Bad news, upset, unclear, not about scheduling, or a request to add a guest, change the purpose or send a document | Question. After bad news: no times, no nudges, no draft |
| Ready to book | A clear yes to one time from every required person | Recheck. Open: Ready, send the invite. Gone: save a new offer, no reason given |
| Reply to work | A reply that isn't a clear yes | Reading a reply, below |
| Stuck | Two failed rounds, or the script says `suggest_close` | Two failed rounds: save a draft with the best option, and list the others. Two unanswered nudges: Question, recommend closing |
| Draft waiting | Holds or an unsent draft, nothing sent since | Draft waiting, below. Nobody owes a reply, so never nudge |
| Nudge due | Sent is the last word and the script says so | Nudges, below |
| Waiting | Sent is the last word, nothing due | Say when the nudge falls due. No draft |
| New | No offer has gone out | First draft, saved |

If a guest wrote last and nothing fits, it's the user's turn: treat it as a reply to work. A thread the user has just taken from the audit works the same way: read its sent times as the offer. Without holds, recheck each one first.

"Ready" in these tables means it goes on the list that needs the user's yes, because it touches a calendar. Emails are drafted and saved without one.

## Reading a reply

| They say | It means | Do |
|---|---|---|
| "Thursday works", one Thursday time offered | A clear yes | Prepare the invite. It's the answer, so no extra reply draft |
| "Tuesday works", two Tuesday times offered | A yes to the day | Ask which |
| "Tuesday works", Tuesday never offered | A proposal | Check it, offer one or two times on it |
| "Any of those work" | Yes to each | Pick the best and prepare the invite |
| "Any time after 2", "between 8 and 11" | A window, never a yes to 2:00 and never the length | Propose one start time and ask for a yes |
| "Could we do 3 instead?", 3 is open | A yes from them | Prepare the invite. The user's yes completes it |
| "10 works", which fits two offers or zones | Unclear | Repeat the full time with its zone and ask |
| A weekday that doesn't match its date | The facts conflict | Ask in the draft, naming both dates. Book nothing |
| "Yes, if we can do it by phone" | Conditional | Format only: draft the acceptance and flag it. Who, why or how long: ask the user |
| "Yes, and I'll bring our CFO" | Yes to the time only | Ask the user about the extra guest first |
| "Let me check" | Not a yes | Keep the holds. The nudge clock restarts from this message |
| Out-of-office | Not a reply | Offer times after they're back. No nudges until then |
| "Not a priority now" | The meeting may be off | Stop, tell the user, suggest closing |
| Illness, a death, a layoff, anger | Not scheduling any more | Stop. A personal note from the user comes before any date |
| A yes after the hold expired | A late yes | Still open: honor it. Gone: say so, no reason, offer new times |
| They send their own invite | It replaces ours | Check it against the thread, recommend accepting |

A round has failed when times were sent and no time works for every required person. Narrowing that makes progress isn't a failure.

## Draft waiting

First read the draft as it is now. If the guest has written since, it's out of date: work the reply, and update that same draft. If its times are still good, don't write a second draft, just say it's still in Drafts and which day it's from. Some gone, too soon, or now needed by another thread: update that same draft now, and put the hold swap on the yes list. If the user changed the words, leave it alone and say what you'd change. If you can't tell whether it was sent, ask one question: "Did the reply to Dana go out?" With nobody there to answer, record it as `unknown` and carry on.

## Nudges

- The clock starts when the offer was **sent**, or at their last message if they're the one who went quiet mid-conversation.
- **First look for an explanation**: an out-of-office, another thread, an invite that already arrived.
- **Save it and say when to send it.** Due now, or by the end of the next business day: save the nudge now, with the send time you suggest, and ask if they've heard another way. That's the script's, worked out from when this guest's past replies arrived, so an overdue nudge in their quiet hours waits for their next usual hour. They might not run this again before it's due.
- **Recheck every time in it.** Replace what's gone, without a reason. The nudge is saved either way. Holding a new time, and renewing the holds on the times it repeats, goes on the yes list. The nudge clock doesn't restart.
- **The second nudge** falls due just as the holds expire. Renew the holds on the times it repeats, in the same yes, or offer fresh ones. Tell the user it's the last.
- If a run comes late, send one nudge, never two to catch up.
- In a group, reply to everyone on the thread and name the people you still need: "Tom, does either work for you?"
- **"Don't nudge"** from the user: add the label `Scheduling: no nudge`, so the next chat knows.

## Two threads want one time

- Offered on neither yet: thread order decides.
- Offered on one: the other can't have it. A time offered to one outside person is never taken back for another, however important the other is. Find that one a different time.
- Offered on both, usually after an edited draft: tell the user now. The first clear yes gets it. Prepare a replacement for the other.
- An unsent draft isn't an offer yet. Move the unsent one and say so.

## How the drafts are doing

When a sent email appears, compare it with the draft as first shown in chat.

- **as written**: nothing changed but spacing
- **light edit**: wording only
- **rewritten**: any time or person changed, or the user wrote their own instead

If the chat with the original isn't available, the log still holds a code of it: record what was sent and use the script's answer (`scoreboard.md`, step 3). With no code either, compare times and people with the holds, and ask once, for all such drafts together, whether the wording changed. No answer: leave the label off. Label the sent message `Draft: as written`, `Draft: light edit` or `Draft: rewritten`, and say it in the report's last line. The user can correct it by saying so or by changing the label.
