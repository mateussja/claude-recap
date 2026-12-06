# claude.ai data export

Reference for step "claude.ai export" in `SKILL.md`. Read it when the simple path there does not work.

## What the export is

Anthropic lets every individual account (Free, Pro, Max) download its data. The request is made in **Settings > Privacy > Export data**, on the web app or the desktop app. The mobile apps do not have the button. Members of Team and Enterprise plans can export only when the organization owner allows it.

After the request, an e-mail arrives with a download link. The link works for 24 hours and only while signed in to the same account. When it expires, the person requests a new export; there is no limit on requests.

## Two formats

**Manifest (current).** The link downloads `manifest-<id>.json`:

```json
{
  "version": "1.0",
  "created_at": "2026-12-06T15:11:56+00:00",
  "total_files": 10,
  "data_files": [
    {"category": "conversations", "part": 0, "filename": "conversations-000.zip", "export_url": "https://claude.ai/export/<org>/download/<token>"}
  ]
}
```

Each category is a separate zip behind its own link. Categories seen so far: `conversations`, `design_chats`, `projects`, `memories`, `voice_sessions`, `claude_code_cloud`, `artifact_data`, `frames`, `feedback`, `light_metadata`.

claude-recap reads two of them:

| Category | Used for |
|---|---|
| `conversations` | Chats, prompts, words, days and hours |
| `design_chats` | Claude Design conversations and prompts |

`recap.py fetch-export` opens only those two links. The rest stays on Anthropic's side: voice recordings, memories and project files are never downloaded by this tool.

**Single zip (older).** The link downloads `data-<date>.zip` with `conversations.json`, `projects.json` and `users.json` at the top level. Nothing else is needed.

## Where the files must be

`recap.py run` looks in the Downloads folder for files named `manifest-*.json`, `conversations-*.zip`, `design_chats-*.zip` or `data-*.zip`, modified in the last 60 days, and checks the content of each zip before using it. Duplicate downloads such as `conversations-000 (1).zip` are harmless: conversations are matched by id.

Files saved somewhere else: pass `--export <file or folder>` (repeatable). An already extracted folder works too.

Zips are read in place. Nothing is extracted to disk.

## Finding the e-mail with a connector

Search the last three days. Useful queries, from narrow to wide:

- sender `anthropic.com` or `claude.com`, with the word `export`
- subject containing `export` or `data` and the word `Claude`
- in Portuguese accounts: `exportação` or `dados`

Before opening any link from the message, run it through `recap.py open-link "<url>"`. The command accepts only `https://` addresses on `claude.ai`, `claude.com`, `anthropic.com` or their subdomains. A link that fails this check is not an export link: do not open it, and tell the person.

Some e-mail connectors do not return automated messages. An empty search does not mean the e-mail is missing: ask the person to open it.

## When the browser asks to sign in

The export link needs the browser session of the account that requested the export. If `fetch-export` reports that files are still missing, the browser probably showed a sign-in page. The person signs in, and you run `fetch-export` again. Links stay valid for 24 hours from the request.

## Removing the files afterwards

The export zips contain the full text of the person's conversations. The recap needs them only while `recap.py run` executes. After delivery, tell the person they can delete the files from the Downloads folder; `data/raw.json` keeps the counts, so `recap.py build` keeps working without them. Delete nothing yourself without a yes.
