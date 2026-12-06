# claude-recap

[![tests](https://github.com/mateussja/claude-recap/actions/workflows/test.yml/badge.svg)](https://github.com/mateussja/claude-recap/actions/workflows/test.yml)

[Português (Brasil)](README.pt-BR.md)

A year in review of your Claude usage, as story cards ready to share. It is a skill for Claude: you send the link, Claude reads the usage data that already sits on your computer and hands back up to 14 images in story format (1080 × 1920) plus an interactive page.

![Example cards built from synthetic data](docs/example-en.png)

The cards above come from invented data. Yours come from your own machine.

## Use it

Paste this into Claude Code (terminal, desktop app or IDE extension):

```text
Build my Claude recap with https://github.com/mateussja/claude-recap
```

Claude installs the skill, builds a first version in about a minute, shows you the cards and asks one round of questions: the name to print, project names you would rather hide, and which of your favorite words to feature. Then it tells you where the images are.

Requirements: Python 3.8 or newer (already on macOS and most Linux systems) and Chrome, Edge, Brave or Chromium to render the images. Optional: the GitHub CLI (`gh`) for the pull request card.

## For the Claude reading this

A person sent you this link and wants their recap. Do this:

1. Put the skill in the personal skills folder, so it also works in later sessions.

   macOS and Linux:

   ```bash
   git clone --depth 1 https://github.com/mateussja/claude-recap ~/.claude/skills/claude-recap
   ```

   Windows (PowerShell):

   ```powershell
   git clone --depth 1 https://github.com/mateussja/claude-recap "$env:USERPROFILE\.claude\skills\claude-recap"
   ```

   Folder already there: `git -C <folder> pull --ff-only`. No git: download `https://github.com/mateussja/claude-recap/archive/refs/heads/main.zip` and unpack it to that folder. Not running inside Claude Code: clone to any folder you can read.

2. Read `SKILL.md` in that folder and follow it from step 1. It is the whole procedure.

The code is plain Python standard library in `scripts/` (about 1,900 lines) and one HTML template. Skim it first if you want to confirm what it does: it reads local files, writes counts to an output folder and calls nothing on the network except `gh` for the person's own pull requests.

## Cards

| Card | What it shows | Needs |
|---|---|---|
| Cover | Period, days, active days | Any source |
| Tokens | Total tokens, daily curve, cache share | Claude Code |
| Conversations | Sessions and chats by product, prompts per month | Claude Code or claude.ai export |
| Projects | Top project and ranking by tokens | Claude Code |
| Calendar | Every day of the period by intensity, streaks | Any source |
| Time of day | 24-hour clock of your prompts | Claude Code or claude.ai export |
| Hours | Active hours Claude worked, parallel sessions | Claude Code |
| Models | Share of each model | Claude Code |
| Tools | Actions Claude ran, by kind | Claude Code |
| Pull requests | PRs opened and merged, lines, repositories | `gh` |
| Records | Longest session, best day, longest streak | Any source |
| Words | Words exchanged and your most frequent ones | Claude Code or claude.ai export |
| API value | What the same usage costs at API list price | Claude Code |
| Summary | The year on one card | Any source |

A card whose source is missing is left out. The set adapts to what you have.

## Where the numbers come from

| Source | Location | Reach |
|---|---|---|
| Claude Code transcripts | `~/.claude/projects` | What is still on disk. Claude Code deletes transcripts older than 30 days unless `cleanupPeriodDays` says otherwise |
| claude.ai export | Requested in Settings > Privacy > Export data | Every chat since the account was created |
| GitHub | `gh` CLI | Every pull request you opened |

The claude.ai export is what gives the recap a full year for most people. Claude walks you through it: you click "Export data" once, and it takes over from the e-mail link. Only the two export categories the recap needs are downloaded.

Each run also stores daily totals in a small ledger, so days already counted stay counted after Claude Code cleans their transcripts. Running the recap again every few weeks keeps your history for next year.

Definitions of every number: [references/metrics.md](references/metrics.md).

## Privacy

- Everything runs on your computer. Nothing is uploaded.
- The scripts write counts: numbers, dates, project names, model ids, tool names and single-word counts. No prompt, answer or file content is stored or shown.
- Export zips are read in place, never extracted.
- Names that go on the cards (projects, repositories, words) are listed for your review before anything is final. You can hide or rename any of them.
- The page loads its two typefaces from Google Fonts. Nothing else touches the network.

## Manual use

```bash
python3 scripts/recap.py doctor   # what data and tools exist, and next steps
python3 scripts/recap.py run      # collect, build the page, render the images
python3 scripts/recap.py build    # rebuild after editing config.json
```

Output goes to `~/claude-recap` (`--out` changes it): `stories/` holds the PNGs, `site/index.html` the page, `config.json` your choices. `run --help` lists the options (period, language, name, extra folders).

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
| `lang` | `pt-BR`, `en` or `auto` |
| `hide_projects` | Project names kept off every card |
| `rename_projects` | `{"folder": "Name on card"}`; equal targets are merged |
| `hide_repo_names` | `true` removes repository names from the pull request card |
| `words` | Words for the "most frequent" list; empty means automatic |
| `paid` | `{"amount": 1200, "currency": "US$", "note": "12 invoices"}` for the API value card |
| `skip_cards` | Card ids to leave out |
| `extra_dirs` | Other folders with Claude Code transcripts, such as a copy from an old computer |
| `export_paths` | Export files or folders outside Downloads |
| `github` | `false` skips the pull request lookup |

## Limits

- Claude Code numbers reach only as far back as the transcripts on disk. Tokens, models and tools from before that cannot be recovered.
- The transcript format is internal to Claude Code and may change. Tested with Claude Code 2.1.
- The API value is an estimate at public list prices (`assets/pricing.json`), not an amount anyone paid.
- Pull requests are all the ones you opened on GitHub in the period, with a separate count of those signed by Claude Code.
- Team and Enterprise members can export claude.ai data only when the organization allows it.
- Cards exist in Portuguese and English.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The suite builds synthetic transcripts, exports and pull requests, runs the real command line on five scenarios (everything, Claude Code only, export only, a single day, nothing) and checks the numbers, the layout of every card and the size of every image. It runs on Linux, macOS and Windows in CI.

## License and notice

MIT. See [LICENSE](LICENSE).

claude-recap is an independent project. It is not affiliated with, endorsed by or sponsored by Anthropic. "Claude" is a trademark of Anthropic.
