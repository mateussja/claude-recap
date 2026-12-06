# claude-recap

[![tests](https://github.com/mateussja/claude-recap/actions/workflows/test.yml/badge.svg)](https://github.com/mateussja/claude-recap/actions/workflows/test.yml)

[Português (Brasil)](README.pt-BR.md)

A year in review of your Claude usage, ready to share. It is a skill for Claude: you send the link, Claude reads the usage data that already sits on your computer and hands back story cards (1080 × 1920), posters with one number each, an interactive page and, if you want, a Reel video. In your language.

![Example cards built from synthetic data](docs/example-en.png)

The cards above come from invented data. Yours come from your own machine.

## Use it

Paste this into Claude Code (terminal, desktop app or IDE extension), in the language you want the recap in:

```text
Build my Claude recap with https://github.com/mateussja/claude-recap
```

Claude installs the skill, builds a first version in about a minute, shows you the cards and asks one round of questions: the name to print, what to do with project names, and which of your favorite words to feature. Then it tells you where the images are and offers the Reel.

Requirements: Python 3.8 or newer (already on macOS and most Linux systems) and Chrome, Edge, Brave or Chromium to render images and video. Optional: the GitHub CLI (`gh`) for the pull request card.

## For the Claude reading this

A person sent you this link and wants their recap. Do this:

1. Put the skill in the personal skills folder, so it also works in later sessions. The person asked for the skill, so this needs no extra question.

   macOS and Linux:

   ```bash
   git clone --depth 1 https://github.com/mateussja/claude-recap ~/.claude/skills/claude-recap
   ```

   Windows (PowerShell):

   ```powershell
   git clone --depth 1 https://github.com/mateussja/claude-recap "$env:USERPROFILE\.claude\skills\claude-recap"
   ```

   Folder already there: `git -C <folder> pull --ff-only`. No git: download `https://github.com/mateussja/claude-recap/archive/refs/heads/main.zip` and unpack it to that folder. Not running inside Claude Code: clone to any folder you can read.

2. Read `SKILL.md` in that folder and follow it from the top. It is the whole procedure, including which language to use.

The code is plain Python standard library in `scripts/` and two HTML templates in `assets/`. Skim it first if you want to confirm what it does: it reads local files, writes counts to an output folder and calls nothing on the network except `gh` for the person's own pull requests.

## What you get

**A story of up to 19 cards**, in order:

| Card | What it shows | Needs |
|---|---|---|
| Cover | Period, days, active days | Any source |
| Tokens | Total tokens, daily curve, cache share | Claude Code |
| Conversations | Sessions and chats by product, per month | Claude Code or claude.ai export |
| Prompts | Prompts sent, by day of the week | Claude Code or claude.ai export |
| Projects | Top project and ranking by tokens | Claude Code |
| Calendar | Every day of the period by intensity, streaks | Any source |
| Time of day | 24-hour clock of your prompts | Claude Code or claude.ai export |
| Hours | Active hours Claude worked, parallel sessions | Claude Code |
| Models | Share of each model | Claude Code |
| Tools | Actions Claude ran, by kind | Claude Code |
| Pull requests | PRs opened and merged, lines, repositories | `gh` |
| Months | Busiest month and the ranking of months | Any source |
| Peak day | Your most intense day and its numbers | Any source |
| Records | Longest session, best day, longest streak | Any source |
| Words | Words exchanged and your most frequent ones | Claude Code or claude.ai export |
| Orders of magnitude | Totals turned into books, days, averages | Claude Code |
| API value | What the same usage costs at API list price | Claude Code |
| More numbers | Eight more totals on one card | Claude Code |
| Summary | The year on one card | Any source |

**Extras**: posters with a single big number (tokens, prompts, hours, pull requests, active days, streak, words written by Claude) and a version of the Projects card with letters in place of names. Post one alone or pick the version that suits the audience.

**A Reel**: a vertical video (about 30 seconds, MP4) with 3D motion, built from the same numbers. You choose which scenes go in or take a preset. The default preset shows numbers only, with no project names. Options: [references/reel.md](references/reel.md).

![Frames of an example Reel built from synthetic data](docs/reel-en.png)

**An interactive page** with autoplay, a grid of every image and a save button.

A card whose source is missing is left out. The set adapts to what you have.

## Project names stay under your control

Most cards never mention a project. By default real names appear on the Projects card only, and that card also comes in a version without names. From there you decide: names on more cards, every project as "Project A, B, C", only some projects anonymous, a project renamed, or a project removed from everything. See `project_names`, `anonymous_projects`, `rename_projects` and `hide_projects` below.

## Languages

Cards, posters and Reel follow the language you use with Claude. Portuguese, English and Spanish ship with the skill. For any other language, Claude translates the text file into your output folder and builds with it; numbers, months and weekdays are localized automatically.

## Where the numbers come from

| Source | Location | Reach |
|---|---|---|
| Claude Code transcripts | `~/.claude/projects` | What is still on disk. Claude Code deletes transcripts older than 30 days unless `cleanupPeriodDays` says otherwise |
| claude.ai export | Requested in Settings > Privacy > Export data | Every chat since the account was created |
| GitHub | `gh` CLI | Every pull request you opened |

The claude.ai export is what gives the recap a full year for most people. Claude walks you through it: you click "Export data" once, and it takes over from the e-mail link. Only the two export categories the recap needs are downloaded.

**Keeping history for next year.** `recap.py snapshot` stores the totals of every complete day before Claude Code deletes its transcripts, and writes one summary per month with the same fields every month. Claude offers to schedule it weekly (`recap.py schedule --install`: launchd on macOS, cron on Linux, Task Scheduler on Windows) and installs it only if you say yes. The stored files hold counts, never conversation text.

Definitions of every number: [references/metrics.md](references/metrics.md).

## Privacy

- Everything runs on your computer. Nothing is uploaded.
- The scripts write counts: numbers, dates, project names, model ids, tool names and single-word counts. No prompt, answer or file content is stored or shown.
- Export zips are read in place, never extracted.
- Names and words that go on the cards are listed for your review before anything is final. A project you make anonymous or hide leaves no trace of its real name in the page.
- The page loads its two typefaces from Google Fonts. Nothing else touches the network.

## Manual use

```bash
python3 scripts/recap.py doctor   # what data and tools exist, and next steps
python3 scripts/recap.py run      # collect, build the page, render the images
python3 scripts/recap.py build    # rebuild after editing config.json
python3 scripts/recap.py reel     # render the video
python3 scripts/recap.py snapshot # store the days not stored yet, with one summary per month
python3 scripts/recap.py schedule # show, install or remove the weekly job that runs snapshot
```

Output goes to `~/claude-recap` (`--out` changes it): `stories/` holds the PNGs, `reel/` the video, `site/index.html` the page, `config.json` your choices. Each command lists its options with `--help`.

Claude Code plugin install, as an alternative to cloning:

```text
/plugin marketplace add mateussja/claude-recap
/plugin install recap@mateussja-recap
```

## Configuration

`config.json` in the output folder:

| Key | Meaning |
|---|---|
| `name` | Name printed on the cards |
| `lang` | Language code (`pt-BR`, `en`, `es`, `fr`, ...) or `auto` |
| `project_names` | `projects_card` (default), `all_cards` or `anonymous` |
| `anonymous_projects` | Projects shown as "Project A", "Project B" wherever they appear |
| `hide_projects` | Projects kept off every card |
| `rename_projects` | `{"folder": "Name on card"}`; equal targets are merged |
| `words` | Words for the "most frequent" list; empty means automatic |
| `paid` | `{"amount": 1200, "currency": "US$", "note": "12 invoices"}` for the API value card |
| `skip_cards` | Card ids to leave out |
| `timeline` | `true` (default) or `false`: totals only, with no chart along the calendar, no Months card and no note on the dates each source covers. Useful when part of the history is gone and the early months would look small |
| `extra_dirs` | Other folders with Claude Code transcripts, such as a copy from an old computer |
| `export_paths` | Export files or folders outside Downloads |
| `github` | `false` skips the pull request lookup |
| `reel` | Options of the video: [references/reel.md](references/reel.md) |

## Limits

- Claude Code numbers reach only as far back as the transcripts on disk. Tokens, models and tools from before that cannot be recovered.
- The transcript format is internal to Claude Code and may change. Tested with Claude Code 2.1.
- The API value is an estimate at public list prices (`assets/pricing.json`), not an amount anyone paid.
- Pull requests are all the ones you opened on GitHub in the period, with a separate count of those signed by Claude Code.
- Team and Enterprise members can export claude.ai data only when the organization allows it.
- The word ranking needs a language that separates words with spaces.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The suite builds synthetic transcripts, exports and pull requests, runs the real command line on several scenarios (everything, Claude Code only, export only, a single day, nothing, each naming policy, shipped and custom languages) and checks the numbers, the layout of every card and the size of every image. It runs on Linux, macOS and Windows in CI.

## License and notice

MIT. See [LICENSE](LICENSE).

claude-recap is an independent project. It is not affiliated with, endorsed by or sponsored by Anthropic. "Claude" is a trademark of Anthropic.
