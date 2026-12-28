# Working Model

Claude plugins and skills from [Working Model](https://workingmodel.ai).

## Install

In the Claude app:

1. Open [Plugins](https://claude.ai/customize/plugins).
2. Select **Add**, then **Add marketplace**.
3. Enter `mcavopol/working-model`.
4. Choose a plugin and add it.

To get the latest version later, open the marketplace and select **Check for updates**.

In Claude Code:

```bash
claude plugin marketplace add mcavopol/working-model
claude plugin install scheduler-prototype@working-model
```

## Plugins

| Plugin | Command | Status |
|---|---|---|
| `scheduler-prototype` | `/scheduler-prototype` | Placeholder. Confirms the install works; does no scheduling yet. |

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
