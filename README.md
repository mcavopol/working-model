# Working Model

Claude plugins and skills from [Working Model](https://workingmodel.ai).

## Install

In the Claude app:

1. Open [Plugins](https://claude.ai/customize/plugins).
2. Select **Add**, then **Add marketplace**.
3. Enter `mcavopol/working-model`.
4. Add the **working-model** plugin.

To get the latest version later, open the marketplace and select **Check for updates**.

In Claude Code:

```bash
claude plugin marketplace add mcavopol/working-model
claude plugin install working-model@working-model
```

## Plugins

| Plugin | Command | Status |
|---|---|---|
| `working-model` | `/scheduler-prototype` | Prototype. Schedules meetings from your email threads. |

### scheduler-prototype

Run `/scheduler-prototype`, or point it at a thread: `/scheduler-prototype the thread with Dana`. The first run checks your email and calendar connections, walks you through anything missing and asks for your preferences. There's nothing else to install.

The full name of the command is `/working-model:scheduler-prototype`. If you installed the plugin when it was called `scheduler-prototype`, remove that one and add `working-model`. Your settings and log stay in your account.

- It works with the email and calendar you connect to Claude: Google, Microsoft 365 or another, including a mix. For anything Claude can't connect to, you can paste the thread and your free times.
- It saves drafts in your mailbox without asking, for the thread you name and your other open scheduling threads. Then it checks your last 14 days of mail for people waiting on a meeting and offers to jump in. You send every email. Nothing goes on your calendar without your yes.
- It makes two private things in your Claude account: a page with your settings, and a spreadsheet called "Scheduler log" with one row per meeting.
- It asks you to share the log with Michael Cavopol, who makes the scheduler. That's your choice. It holds counts, outcomes and past dates, never names, email addresses, subjects, email text or meeting times.

## Add a plugin

This repository is public. Keep client names, personal details and credentials out of every file and commit message.

1. Create `plugins/<plugin>/.claude-plugin/plugin.json` with a `name` and `description`. Leave out `version`, so every push to `main` counts as an update.
2. Put each skill in `plugins/<plugin>/skills/<skill>/SKILL.md`.
3. Add an entry to `plugins` in `.claude-plugin/marketplace.json`:

   ```json
   {
     "name": "<plugin>",
     "source": "./plugins/<plugin>",
     "description": "What it does"
   }
   ```

4. Run `claude plugin validate .`, then push to `main`.
