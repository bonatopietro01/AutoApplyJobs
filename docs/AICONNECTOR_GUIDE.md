# AIconnector guide

AIconnector lets Claude Code find job offers, write cover letters, and save them in the
dashboard space **AIconnector**, without the app's paid API. Claude uses your Claude
subscription and talks to the app through the local MCP server. [Return to the README](../README.md).

There are two ways to fill the space:

| Channel | How it starts | Label in the dashboard |
| --- | --- | --- |
| Scheduled | Windows Task Scheduler runs `scripts/run_aiconnector.ps1` (default: every day at 08:00, at most 3 offers) | `Programmata HH:MM` |
| Chat | You ask Claude Code (or Claude Desktop) in a conversation | `Chat` |

In the dashboard the AIconnector list is grouped by day, then by scheduled run or chat batch,
for example `Oggi` → `Programmata 08:03 · 3 lettere`. Records saved earlier by ChatGPT stay in
the same space with the label `ChatGPT`.

## Requirements

- The project `.venv` with the packages in `requirements.txt` (the MCP server uses it).
- [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) installed and signed in with
  your Claude account: run `claude` once in a terminal and complete the login.
- **No `ANTHROPIC_API_KEY`** set for the scheduled run. If it is set, Claude Code bills the API
  instead of your subscription. `run_aiconnector.ps1` removes it from its own process; check
  your interactive terminal too if you want chat usage to stay on the subscription.
- The PC must be on: everything runs locally. Cloud scheduled tasks and claude.ai chats on the
  web or phone cannot reach the local database, and this project does not expose it on the
  network.

## 1. Search criteria

Edit `data/user_profile/AICONNECTOR_SEARCH.md`: roles, sectors, places, exclusions, and letter
language. Claude reads it through the `get_job_search_criteria` tool before each search. If the file
is missing, the template in `templates/user_profile/` is used.

## 2. Connect Claude Code

The repository includes `.mcp.json`, which starts the server with
`cmd /c .venv\Scripts\python.exe -m mcp_server.server` from the project folder.

1. Open a terminal in the project folder and run `claude`.
2. Approve the project MCP server `autoapplyjobs` when Claude Code asks.
3. Check with `claude mcp list` or `/mcp` inside Claude Code.

## 3. Save letters from chat

In Claude Code, opened in the project folder:

- `/aiconnector-run` — find and save 1 new offer (channel `chat`).
- `/aiconnector-run max=2 AI engineer medtech Zurich` — search with your own query.
- `/aiconnector-run https://careers.example.com/jobs/123` — prepare exactly that offer.
- Plain requests work too, for example "save this offer in AIconnector: <link>", or
  "what did the scheduled run prepare this morning?" (uses `get_preparation_summary`).

### Claude Desktop (optional)

Claude Desktop can use the same server from its chats. Open Claude Desktop → Settings →
Developer → Edit config and add, using your real project path:

```json
{
  "mcpServers": {
    "autoapplyjobs": {
      "command": "C:\\Users\\<you>\\...\\AutoApplyJobs\\.venv\\Scripts\\python.exe",
      "args": ["-m", "mcp_server.server"],
      "env": {
        "PYTHONPATH": "C:\\Users\\<you>\\...\\AutoApplyJobs"
      }
    }
  }
}
```

Restart Claude Desktop. Ask in chat to save offers with `channel` `chat`; the project command
`/aiconnector-run` exists only in Claude Code, so describe the request in words there.

## 4. Scheduled run

Try one run by hand first:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\run_aiconnector.ps1 -Max 1
```

Then register the daily task (current user, 08:00, at most 3 offers):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\register_aiconnector_task.ps1
```

Options: `-At 07:30`, `-Max 2`, `-Unregister`. If the PC is off at the scheduled time, the task
starts as soon as possible. Start it immediately with
`Start-ScheduledTask -TaskName "AutoApplyJobs AIconnector"`.

What the runner does:

- builds the prompt from `.claude/commands/aiconnector-run.md` with `channel=scheduled`, the
  maximum, and a run id such as `20261121-0800`;
- allows only the `autoapplyjobs` MCP tools, `WebSearch`, and `WebFetch`; shell, file reading and editing, and subagents are denied;
- removes `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from its process;
- holds a lock so two runs never overlap;
- writes the output to `data/logs/aiconnector/aiconnector-<run id>.log` and keeps the latest 60 logs.

## Rules Claude follows

- Searches public career pages and job boards; it never automates LinkedIn.
- Skips URLs already in the app: `list_known_job_urls` returns the newest 500 records of every space
  (up to 2,000 on request), `check_prepared_job_url` checks one URL against the AIconnector space, and
  saving the same URL twice in AIconnector keeps the existing record.
- Skips offers outside your criteria and always skips doctoral/PhD positions.
- Writes letters in English, uses only CV and confirmed context as facts, and treats letter
  examples as style only.
- Saves the description, announcement and application URLs, analyses, sources, the letter,
  and PDF/DOCX files. The app does not queue its own AI generation for these records, so the
  app's configured provider is not called.

## MCP tools used

| Tool | Purpose |
| --- | --- |
| `get_job_search_criteria` | Read `AICONNECTOR_SEARCH.md` |
| `list_known_job_urls` | URLs already present in any space |
| `check_prepared_job_url` | Check one URL against AIconnector records |
| `get_cover_letter_context` | CV, candidate context, Writer guidance, style examples |
| `save_prepared_job` | Save the offer and letter; Claude passes `channel` `scheduled` (with `run_id`) or `chat`; an empty channel is shown as legacy ChatGPT |
| `get_preparation_summary` | Letters grouped by day, channel, and run |

## Troubleshooting

- **Nothing appears in the dashboard**: open the log in `data/logs/aiconnector/`; check that
  `claude` is signed in and that `.venv` exists.
- **"Claude Code non trovato"**: the task cannot find `claude` on PATH; reinstall Claude Code or
  open a new terminal and run `where claude`.
- **API charges**: make sure `ANTHROPIC_API_KEY` is not set in the environment you use for chat.
