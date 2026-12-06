---
name: claude-recap
description: Builds a personal "year in review" of someone's Claude usage as shareable story cards (1080x1920 PNG) plus an interactive page, from data on their own machine. Covers tokens, conversations, projects, active days and streaks, hours of the day, models, tool calls, pull requests, records and favorite words. Use when the person asks for a Claude recap, Claude wrapped, year in review, usage summary, "retrospectiva do Claude", "meu ano com Claude", or pastes the link github.com/mateussja/claude-recap.
license: MIT
---

# claude-recap

You are about to build a recap of how this person used Claude: a set of story cards ready for Instagram and an interactive page. Everything runs on their machine with the Python standard library. The person should have to do almost nothing: you run the commands, you look at the result, you ask one short round of questions, you deliver the images.

`SKILL_DIR` below is the folder that holds this file (in Claude Code it is `${CLAUDE_SKILL_DIR}`). Use `python3`; on Windows use `python` or `py -3`. Python 3.8 or newer.

## Rules that do not bend

1. **Counts only.** The scripts write numbers, dates, project names, model ids, tool names and single-word counts. Never open transcripts or export files yourself to read conversations, never quote or summarize what the person talked about, never paste raw data into the chat.
2. **Nothing leaves the machine.** No uploads. The only network use is `gh` reading the person's own pull requests (skippable with `--no-github`) and Google Fonts when the page renders.
3. **Ask before acting outside the recap.** Opening a link in their browser, changing `settings.json`, publishing the page anywhere: say what you will do and wait for a yes.
4. **Real numbers, honest coverage.** Never invent or round up. When a source is missing, the card is left out and you say why. Each card already states the period it covers.
5. **Speak the person's language** in the chat. The cards exist in Portuguese (`pt-BR`) and English (`en`).

## Flow

### 1. See what exists (10 seconds)

```bash
python3 "SKILL_DIR/scripts/recap.py" doctor
```

It reports Claude Code transcripts, a claude.ai export in the Downloads folder, the `gh` CLI, a browser for rendering images, and a list of next steps. Add `--json` if you prefer structured output.

### 2. Build right away with what is there

Do not wait for answers. Local data is enough for a first version.

```bash
python3 "SKILL_DIR/scripts/recap.py" run
```

Useful options: `--name "Ana"` (printed on the cards), `--lang pt-BR|en` (default: guessed from the prompts), `--year 2025`, `--since 2025-06-01 --until 2026-05-31`, `--out DIR` (default `~/claude-recap`), `--export PATH` (a zip, folder or manifest outside Downloads), `--extra-dir DIR` (transcripts copied from another machine), `--no-github`.

The default period is the current calendar year (the previous year when run in January). The scan reads every transcript once: about 20 seconds per GB.

The command prints a summary and writes, inside the output folder:

| Path | What it is |
|---|---|
| `stories/*.png` | The cards, 1080x1920, numbered in order |
| `site/index.html` | Interactive page with the same cards |
| `data/sheets/sheet-N.png` | All cards side by side, for you to inspect |
| `data/review.json` | Names and words that will be public, candidates, what was left out |
| `config.json` | The person's choices (edit, then `build`) |

If it prints `NOTHING TO SHOW`, no source has data in the period: go to "claude.ai export" below, or try another `--year`.

### 3. Look at the result yourself

Read every `data/sheets/sheet-N.png` with your image-capable file tool. Check that nothing looks broken or odd. Lines starting with `PROBLEM` in the output must be fixed before you show anything (see "Problems").

### 4. One round of questions

Read `data/review.json`, then send **one** message with concrete proposals, so the person only has to say "ok" or adjust. Cover:

- **Name on the cards.** Propose their first name if you know it, or none.
- **Project and repository names.** List `projects_on_cards` and `repos_on_card`. These go public: ask if any is confidential (a client, an employer). Offer to hide or rename. Also hide entries that are not projects (a home folder, a downloads folder, a scratch folder).
- **Words.** From `word_candidates`, pick 9 to 12 words that sound like this person's voice: fillers, pet adjectives, verbal tics, catchphrases. Leave out names of people, companies and products, anything sensitive, and dull technical terms. Show your pick. If the candidates look like noise (mostly code or another alphabet), drop the card with `skip_cards`.
- **Paid amount (optional).** The "API value" card can show what they paid for Claude subscriptions next to the list-price value. Ask only if they want it; they tell you the number.
- **claude.ai export.** If `doctor` found no export, say what it adds and offer the steps below. It can be merged later; it does not block delivery.

### 5. Apply the answers

Edit `config.json` in the output folder, then rebuild (seconds, no rescan):

```bash
python3 "SKILL_DIR/scripts/recap.py" build
```

```json
{
  "name": "Ana",
  "lang": "pt-BR",
  "hide_projects": ["client-x", "Downloads"],
  "rename_projects": {"acme-internal-api": "API", "api-v2": "API"},
  "hide_repo_names": false,
  "words": ["tipo", "basicamente", "bora", "capricha"],
  "paid": {"amount": 1200, "currency": "US$", "note": "12 invoices"},
  "skip_cards": [],
  "extra_dirs": [],
  "export_paths": [],
  "github": true
}
```

`rename_projects` with the same target merges projects. A hidden project name is also removed when it appears as a repository name. Card ids for `skip_cards`: `tokens`, `conversas`, `projetos`, `calendario`, `horario`, `horas`, `modelos`, `ferramentas`, `prs`, `recordes`, `palavras`, `valor` (the cover and the summary always stay).

Look at the sheets again after every rebuild.

### 6. Deliver

Tell the person, briefly:

- Where the images are (`stories/` in the output folder) and how many. Open the folder for them if you can (`open`, `xdg-open`, `explorer`).
- Three or four headline numbers, and what each source covered (`coverage` in `review.json`). Say plainly when Claude Code history is short because old transcripts were already deleted.
- How to post: send the PNGs to the phone (AirDrop, a message to themselves, a cloud drive) and post them as stories in order. The link `github.com/mateussja/claude-recap` is printed on every card; a link sticker with it lets friends make their own.
- That `site/index.html` opens in any browser with autoplay, arrows and a grid of all cards.
- If you have a tool that publishes a private page (Claude artifacts, for example), offer to publish the `site/` folder so they can open it on the phone. Publish privately and only after a yes.

Then offer "Keep history" below when `doctor` reported `cleanupPeriodDays NOT SET`.

## claude.ai export

Why it matters: Claude Code keeps transcripts for 30 days by default, so older months may be gone. The claude.ai export has every chat since the account was created. With it, the conversation, calendar, time-of-day and word cards cover the whole period.

Only the person can request it (about 30 seconds):

1. Open claude.ai in a browser or the desktop app (not the mobile app).
2. Initials at the bottom left, then **Settings**, then **Privacy**.
3. **Export data**, confirm.
4. An e-mail arrives with a download link. It usually takes a few minutes and can take longer for big accounts. The link works for 24 hours, signed in.

If you can drive their browser and they agree, you may do the clicks for them.

Getting the files with the least effort:

- **E-mail tool connected** (Gmail, Outlook or similar): search the last few days for a message from Anthropic about the data export (sender domains `anthropic.com`, `claude.com`; words like "export", "data"). Take the download link from it and run `python3 "SKILL_DIR/scripts/recap.py" open-link "<url>"`. The command refuses anything that is not an https link to a Claude or Anthropic address, then opens it in the default browser, where the person is signed in. Ask before opening. If the search finds nothing (some connectors hide automated mail), fall back to the next option.
- **No e-mail tool:** ask the person to click the link in the e-mail.

The download lands in the Downloads folder in one of two shapes, both detected automatically:

- A `manifest-*.json` file listing one link per data category. Run `python3 "SKILL_DIR/scripts/recap.py" fetch-export`: it opens only the two links the recap needs (conversations and Claude Design chats) and waits for the files. Voice recordings, memories and the other categories are never downloaded.
- A single `data-*.zip`. Nothing else to do.

Then run `recap.py run` again. Zips are read in place; nothing is extracted. Details and edge cases: `references/export.md`.

## Keep history

When `cleanupPeriodDays` is not set, Claude Code deletes transcripts older than 30 days, and next year's recap would cover one month. Explain this and offer to add `"cleanupPeriodDays": 400` to `~/.claude/settings.json` (keep every other key as it is). Change the file only after a yes. Independently of that, each run stores daily totals in `data/ledger.json`, so days already counted stay counted after their transcripts are deleted: running the recap again every few weeks also preserves history.

## Problems

| Output | What to do |
|---|---|
| `PROBLEM Card "x" has text outside its area` | A name is too long. Use `rename_projects` to shorten it, or hide it. Rebuild and look again. |
| `PROBLEM Web fonts did not load` | The machine was offline. Images used fallback fonts. Run `build` again when online. |
| `PROBLEM No Chromium-family browser found` | Images need Chrome, Edge, Brave or Chromium. Set `CLAUDE_RECAP_BROWSER` to the executable, or ask the person to install one. The page still works. |
| `WARNING github: ...` | `gh` is missing or not signed in. Pull requests are skipped. Optional fix: `gh auth login`. |
| `NOTHING TO SHOW` | No data in the period. Get the claude.ai export, or pass `--year` / `--since`. |
| Export links expired | Older than 24 hours. The person requests a new export. |
| Numbers look too low | Check `coverage` in `review.json`. Transcripts from another machine can be added with `--extra-dir`. |

## What each card needs

| Card | Source |
|---|---|
| Cover, calendar, records, summary | Any source |
| Conversations, time of day, words | Claude Code transcripts or claude.ai export |
| Tokens, projects, hours, models, tools, API value | Claude Code transcripts |
| Pull requests | `gh` CLI signed in to GitHub |

How every number is computed: `references/metrics.md`.
