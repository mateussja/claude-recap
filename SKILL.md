---
name: claude-recap
description: Builds a personal "year in review" of someone's Claude usage from data on their own machine. Delivers shareable story cards (1080x1920 PNG), single-number posters, an interactive page and an optional Reel video, in the person's language. Covers tokens, conversations, prompts, projects, active days and streaks, hours of the day, models, tool calls, pull requests, records and favorite words. Use when the person asks for a Claude recap, Claude wrapped, year in review, usage summary, "retrospectiva do Claude", "meu ano com Claude", "resumen de Claude", or pastes the link github.com/mateussja/claude-recap.
license: MIT
---

# claude-recap

You are about to build a recap of how this person used Claude: story cards ready for Instagram, posters with one number each, an interactive page and, if they want, a Reel. Everything runs on their machine with the Python standard library. The person should have to do almost nothing: you run the commands, you look at the result, you ask one short round of questions, you deliver the files.

`SKILL_DIR` below is the folder that holds this file: the folder you cloned or found it in (in an installed Claude Code skill it is `${CLAUDE_SKILL_DIR}`). Use `python3`; on Windows use `python` or `py -3`. Python 3.8 or newer.

## Language

Work in the person's language from the first message to the last file.

- The language is the one of the text they sent with the link. A message such as "quiero mi recap" means Spanish everywhere.
- A message with only the link: use the system language that `doctor` reports.
- Use that language for the chat, the questions, the cards (`--lang <code>`, for example `pt-BR`, `en`, `es`, `fr`, `de`, `ja`) and the Reel.
- Card text ships in Portuguese (`pt-BR`), English (`en`) and Spanish (`es`). For any other language you write the translation yourself: copy `SKILL_DIR/assets/locales/en.json` to `<output folder>/locale.json`, translate every value, keep the keys and the `{placeholders}`, adapt `dateFmt`, `hour12` and `hourSuffix` to local habits, and add the Reel strings under a `"reel"` key (see `references/reel.md`). Numbers, month names and weekday names are localized automatically. Run `build`, then check the sheets: translated text that is too long shows up as a `PROBLEM` line.

## Rules that do not bend

1. **Counts only.** The scripts write numbers, dates, project names, model ids, tool names and single-word counts. Never open transcripts or export files yourself to read conversations, never quote or summarize what the person talked about, never paste raw data into the chat.
2. **Nothing leaves the machine.** No uploads. The only network use is `gh` reading the person's own pull requests (skippable with `--no-github`) and Google Fonts when the page renders.
3. **Ask before acting outside the recap.** Opening a link in their browser, changing `settings.json`, publishing the page anywhere: say what you will do and wait for a yes. Installing this skill folder, writing inside the output folder and opening that folder for them are part of the job and need no question.
4. **Real numbers, honest coverage.** Never invent or round up. When a source is missing, the card is left out and you say why. Each card already states the period it covers.
5. **Project names are private by default.** Real project names appear on one card only, and the person decides about it before sharing (see "Project names").

## Flow

### 1. See what exists (10 seconds)

```bash
python3 "SKILL_DIR/scripts/recap.py" doctor
```

It reports Claude Code transcripts, a claude.ai export in the Downloads folder, the `gh` CLI, a browser for rendering images, the system language and a list of next steps. `--json` gives structured output; `--no-github` skips the `gh` check.

### 2. Build right away with what is there

Do not wait for answers. Local data is enough for a first version.

```bash
python3 "SKILL_DIR/scripts/recap.py" run --lang <code>
```

Options: `--name "Ana"`, `--year 2025`, `--since 2025-06-01 --until 2026-05-31`, `--out DIR` (default `~/claude-recap`), `--export PATH` (a zip, folder or manifest outside Downloads), `--extra-dir DIR` (transcripts copied from another machine), `--names projects_card|all_cards|anonymous`, `--no-github`. Options given once are stored in `config.json` and reused by later runs.

The default period is the current calendar year (the previous year when run in January). The scan reads every transcript once: about 20 seconds per GB.

The command prints a summary and writes, inside the output folder:

| Path | What it is |
|---|---|
| `stories/*.png` | Every image, 1080x1920, numbered: the story first, the extras after |
| `site/index.html` | Interactive page with the same cards |
| `data/sheets/sheet-N.png` | All cards side by side, five per sheet, for you to inspect |
| `data/review.json` | What will be public (names, words), candidates, coverage, what was left out |
| `config.json` | The person's choices (edit, then `build`) |

If it prints `NOTHING TO SHOW`, no source has data in the period: go to "claude.ai export" below, or try another `--year`.

### 3. Look at the result yourself

Read every `data/sheets/sheet-N.png` with your image-capable file tool. Check that nothing looks broken or odd and that every text is in the right language. Lines starting with `PROBLEM` in the output must be fixed before you show anything (see "Problems").

### 4. One round of questions

Read `data/review.json`, then send **one** message with concrete proposals, so the person only has to say "ok" or adjust. The first build does not wait for these answers and neither does the export. Cover:

- **Name on the cards.** Propose their first name if you know it, or none.
- **Project names.** Say that only the Projects card shows real names, list them (`real_project_names_printed`), and offer the options in "Project names". Mention that a version of that card without names is already in the folder.
- **Words.** From `word_candidates`, pick exactly 9 words that sound like this person's voice: fillers, pet adjectives, verbal tics, catchphrases. Leave out names of people, companies and products, anything sensitive, and dull technical terms. Show your pick. If the candidates look like noise (mostly code or a script without spaces between words), drop the card with `skip_cards`.
- **Paid amount (optional).** The "API value" card can show what they paid for Claude subscriptions next to the list-price value. Ask only if they want it; they tell you the number.
- **Charts along the calendar.** Only when the build printed `NOTE Claude Code history starts ...`: say in one sentence that the charts by day and by month start thin because older Claude Code sessions are no longer on the machine, and let the person choose. Keeping them is the default. With `"timeline": false` the cards and the Reel show totals only (see "Totals only").
- **Reel.** Offer the video and ask what goes in (see "Reel").
- **claude.ai export.** If `doctor` found no export, say what it adds and offer the steps below. It can be merged later; it does not block delivery.

### 5. Apply the answers

Edit `config.json` in the output folder (never pass the answers again as flags), then rebuild. It takes seconds and does not rescan:

```bash
python3 "SKILL_DIR/scripts/recap.py" build
```

```json
{
  "name": "Ana",
  "lang": "pt-BR",
  "project_names": "projects_card",
  "anonymous_projects": ["client-x"],
  "hide_projects": ["Downloads"],
  "rename_projects": {"acme-internal-api": "API", "api-v2": "API"},
  "words": ["basicamente", "bora", "olha", "beleza", "então", "show", "massa", "valeu", "certinho"],
  "paid": {"amount": 1200, "currency": "US$", "note": "12 invoices"},
  "skip_cards": [],
  "timeline": true,
  "extra_dirs": [],
  "export_paths": [],
  "github": true,
  "reel": {}
}
```

Look at the sheets again after every rebuild.

### 6. Deliver

Tell the person, briefly and in their language:

- Where the images are (`stories/` in the output folder) and how many. Open the folder for them (`open`, `xdg-open`, `explorer`).
- Three or four headline numbers, and what each source covered (`coverage` in `review.json`: the first day with any Claude Code record, the first day with full transcripts and tokens, the first day of the claude.ai export, the first pull request). Say plainly when Claude Code history is short because old transcripts were already deleted.
- Which images carry real project names (`cards_that_print_real_project_names`) and that the rest are safe to post as they are.
- How to post: send the PNGs to the phone (AirDrop, a message to themselves, a cloud drive). The numbered story goes out in order; posters work alone, one per story. The link `github.com/mateussja/claude-recap` is printed on every card; a link sticker with it lets friends make their own.
- That `site/index.html` opens in any browser with autoplay, arrows and a grid of all cards.
- If you have a tool that publishes a private page (Claude artifacts, for example), offer to publish the whole `site/` folder (`index.html` plus `cards/`) so they can open it on the phone. Publish privately and only after a yes.
- If export zips were used: they hold the full text of their conversations and can now be deleted from Downloads; the recap keeps working without them.

Then offer "Keep history" below when `doctor` listed the weekly snapshot among its next steps.

## What the person gets

**The story**, up to 19 cards in order: cover, tokens, conversations, prompts, projects, calendar, time of day, hours, models, tools, pull requests, months, peak day, records, words, orders of magnitude, API value, more numbers, summary.

**Extras**, in the same folder after the story: posters with a single number (tokens, prompts, hours, pull requests, active days, streak, words written by Claude) and the Projects card with letters in place of names. They exist so the person can post one image alone or pick the version that suits the audience.

A card whose source is missing is left out, and the summary of `run` says why. Card ids for `skip_cards`: `tokens`, `conversations`, `prompts`, `projects`, `calendar`, `clock`, `hours`, `models`, `tools`, `prs`, `months`, `peak`, `records`, `words`, `scale`, `value`, `numbers`, `poster-tokens`, `poster-prompts`, `poster-hours`, `poster-prs`, `poster-days`, `poster-streak`, `poster-words`, `projects-anon`.

| Card | Source |
|---|---|
| Cover, calendar, months, peak day, records, summary, posters of days and streak | Any source |
| Conversations, prompts, time of day, words | Claude Code transcripts or claude.ai export |
| Tokens, projects, hours, models, tools, orders of magnitude, API value, more numbers | Claude Code transcripts |
| Pull requests | `gh` CLI signed in to GitHub |

## Project names

Most cards never mention a project. The person controls the rest in `config.json`:

| Key | Effect |
|---|---|
| `"project_names": "projects_card"` | Default. Real names only on the Projects card. Records, pull requests and summary carry none. |
| `"project_names": "all_cards"` | Real names also on records (project of the longest session), pull requests (top repositories) and summary (top projects). |
| `"project_names": "anonymous"` | No real name anywhere. Projects show as "Project A", "Project B" (localized), keeping the numbers and bars. |
| `"anonymous_projects": ["x"]` | Only these projects turn into a letter, wherever they appear. The others keep their names. |
| `"rename_projects": {"x": "Nice name"}` | Shows another name. Two folders with the same target are added together. |
| `"hide_projects": ["x"]` | Removes the project from every card and from the rankings. |

A hidden or anonymous project is treated the same way when it appears as a repository name. The extra image `projects-no-names` is always the anonymous version of the Projects card, so the person can choose at posting time without a rebuild. Nothing but the display name of a project is ever written into `site/index.html`: an anonymous or hidden project leaves no trace of its real name there.

## Totals only

`"timeline": false` in `config.json` (or `build --timeline off`) is for a person who does not want the recap split along the calendar, usually because one source covers less time than the others and the early months would look small. It changes the look, never the numbers: every total still counts everything that was found.

- Tokens: days ranked from the busiest to the lightest, in place of the line by date.
- Conversations: averages and the record day, in place of the bars by month.
- Active days: one square per day of the period ordered by intensity, in place of the calendar.
- Hours: bars by day of the week, in place of the line by date.
- The Months card is left out, and notes stop mentioning the dates each source covers.
- Reel: prompts by day of the week, active days as one ordered grid, tokens ranked.

The pull request chart stays, because GitHub keeps the whole history. The choice belongs to the person: mention it when the build prints the note about history starting late, and do not switch it on your own.

## Reel

A vertical video (1080x1920, 30 fps, H.264 MP4) with 3D motion built from the same numbers. Offer it after the cards are approved.

1. Ask what goes in, proposing a default. Presets:
   - `numbers` (default, about 34 seconds): intro, tokens, prompts, days, hours, models, tools, prs, words, scale, value, summary. No project names.
   - `full` (about 40 seconds): adds `projects` and `records`. `projects` is the only scene that prints project names, as they appear on the cards (hidden, renamed and anonymous projects are respected).
   - `short` (about 14 seconds): intro, tokens, days, summary.
   - Or an exact list, for example `--scenes intro,prompts,days,hours,words`. A scene without data is skipped and the command says which.
   - Music: silent by default, since most people add a song in the app. `--music drive` or `--music calm` adds an original soundtrack made by the page itself, free to post. You cannot hear it: offer both and let the person choose.
   - Pace: `--pace 1.4` makes all motion 40% slower, for a person who finds the video rushed or wants it nearer one minute (see `references/reel.md`, "Length and pace").
2. Render (about 10 seconds):

```bash
python3 "SKILL_DIR/scripts/recap.py" reel --preset numbers
```

3. Read the poster image the command reports (`reel/claude-recap-reel-<preset>.png`), the same way you look at the sheets. For a closer check, `--frames 2,8,15,25` writes those moments as single images. Then tell the person where the MP4 is, how long it runs and which scenes it has. Say whether it carries music.

The Reel ends with the name of the skill and the prompt that starts it, typed into a message box, so viewers can copy it. It is on by default; `--no-outro` removes it when the person prefers the video without it. Options can also live in `config.json` under `"reel"`.

`CANNOT RENDER HERE` (exit code 3) means this machine has no browser able to encode the video. Open `site/reel.html` in the person's own Chrome or Edge: the page plays the Reel, lets them switch scenes on and off and has a button that generates and downloads the MP4. Offer the same page when the person wants to try combinations themselves. Scenes, options and troubleshooting: `references/reel.md`.

## claude.ai export

Why it matters: Claude Code keeps transcripts for 30 days by default, so older months may be gone. The claude.ai export has every chat since the account was created. With it, the conversation, prompt, calendar, time-of-day and word cards cover the whole period.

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

Then run `recap.py run` again, with no extra flags: `config.json` keeps every earlier choice. Read `review.json` again afterwards, because numbers and word candidates change. Zips are read in place; nothing is extracted. Details and edge cases: `references/export.md`.

## Keep history

Claude Code deletes transcripts after 30 days unless `cleanupPeriodDays` says otherwise, so next year's recap would cover one month. `recap.py snapshot` prevents that. It stores the aggregates of every complete day still on disk (tokens per model, tools, projects, hours, single-word counts; never conversation text) in `data/archive/`, and writes one summary per month, always with the same fields, in `data/months/YYYY-MM.json`. A later `run` adds the stored days to whatever is still on disk, and gets faster, because stored days are not read again.

Offer to schedule it, and install only after a yes:

```bash
python3 "SKILL_DIR/scripts/recap.py" schedule             # shows exactly what would be installed, installs nothing
python3 "SKILL_DIR/scripts/recap.py" schedule --install   # for this user only
```

The job runs `snapshot` every Monday at 10:00: a launchd agent on macOS, one crontab line on Linux, a Task Scheduler task on Windows. `schedule --remove` undoes it. It is weekly because a monthly run would reach the first days of a 31-day month after their transcripts were deleted; the summaries are still one per month. Tell the person that the job only reads their own machine, and that the output folder and this copy of the skill must stay where they are, since the job points to both. Run `snapshot` once right after installing, so the days already on disk are stored today.

A person who wants no scheduled job can run `snapshot` by hand every week or two, or raise `"cleanupPeriodDays"` in `~/.claude/settings.json` (change that file only after a yes, keeping every other key). Independently of all this, each `run` stores daily totals in `data/ledger.json`.

## Problems

| Output | What to do |
|---|---|
| `PROBLEM Card "x" has text outside its area` | A text is too long for that card: a project name (shorten with `rename_projects`) or a string of your own translation (shorten it in `locale.json`). Rebuild and look again. Last resort: `skip_cards`. |
| `PROBLEM Web fonts did not load` | The machine was offline. Images used fallback fonts. Run `build` again when online. |
| `PROBLEM No Chromium-family browser found` | Images need Chrome, Edge, Brave or Chromium. Set `CLAUDE_RECAP_BROWSER` to the executable, or ask the person to install one. The page still works. |
| `NOTE card text is in English` | No shipped translation for the language. Write `locale.json` as described in "Language". |
| `WARNING github: ...` | `gh` could not read the pull requests. Optional fix: `gh auth login`. |
| `left out: prs (... turned off ...)` | `"github": false` is stored in `config.json`. Set it to `true` and run again to include pull requests. |
| `NOTHING TO SHOW` | No data in the period. Get the claude.ai export, or pass `--year` / `--since`. |
| Export links expired | Older than 24 hours. The person requests a new export. |
| Numbers look too low | Check `coverage` in `review.json`. Transcripts from another machine can be added with `--extra-dir`. |

How every number is computed: `references/metrics.md`.
