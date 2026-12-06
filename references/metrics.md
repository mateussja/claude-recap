# How each number is computed

All times use the local time zone of the computer. A "day" is a local calendar day.

## Sources

| Source | Where | What it gives |
|---|---|---|
| Claude Code transcripts | `~/.claude/projects/**/*.jsonl` (or `$CLAUDE_CONFIG_DIR/projects`), plus `--extra-dir` | Tokens, sessions, prompts, tools, models, projects, active time |
| Claude Code prompt history | `~/.claude/history.jsonl` | Prompts on days whose transcripts no longer exist |
| claude.ai export | `conversations.json`, `design_chats/*.json` | Chats, prompts, words |
| GitHub | `gh api graphql`, pull requests of the signed-in user | Pull requests opened and merged, lines, repositories |
| Daily ledger | `<out>/data/ledger.json` | Highest daily totals seen in earlier runs |
| History archive | `<out>/data/archive/` | Days stored by `recap.py snapshot` before their transcripts were deleted |

The transcript format is internal to Claude Code and may change between versions. Fields that are missing count as zero.

## Definitions

**Tokens.** Sum of input, output, cache read and cache write tokens of every assistant message. A message appears on several lines of a transcript (one per content block) with the same id; it is counted once, with its final usage. Subagent messages count.

**Read from cache.** Cache read tokens divided by all input-side tokens (input, cache read, cache write).

**Conversations.** Claude Code sessions (distinct session ids) plus claude.ai conversations and Claude Design chats with at least one message from the person in the period.

**Prompts.** Messages the person typed. Tool results, system reminders, hook output, command wrappers, compaction summaries and messages injected by automations (scheduled tasks, notifications from other sessions) are left out.

**Words.** Whitespace-separated words of prompts (sent) and of Claude's text answers (written). The word ranking uses prompts of up to 250 words, so pasted documents do not dominate, and drops articles, prepositions, pronouns and auxiliary verbs in Portuguese, English and Spanish.

**Active hours.** Inside each session, the time between consecutive records when that gap is 5 minutes or less. Longer gaps are pauses and do not count. Sessions running in parallel add up, which is why a single day can exceed 24 hours.

**Clock hours.** Time during which at least one session was active, with overlaps counted once.

**Sessions at the same time.** The highest number of sessions with overlapping active segments.

**Active day.** A day with at least one prompt, session, token, conversation or pull request opened. **Streak** is a run of consecutive active days. The current streak ignores today when today has no activity yet.

**Projects.** The last folder of the working directory of each session. Git worktrees under `.claude/worktrees` fold into their repository. Sessions started in the home folder or in temporary folders are not projects and never appear on cards.

**Actions.** Tool calls made by Claude, counted once per call id and grouped by kind (terminal, reading and search, file edits, browser and screen, session upkeep, web, connectors and others).

**Pull requests.** Pull requests the GitHub user opened in the period, in any repository. "Signed by Claude Code" counts those whose description carries the Claude Code signature or co-author line.

**API list-price value.** Tokens of each model multiplied by the public API price per million tokens in `assets/pricing.json` (cache reads at the cache price, cache writes at 1.25x input for 5 minutes and 2x for 1 hour). It is an estimate of what the same usage would cost on the API at list price, not an amount anyone paid. A model version missing from the table uses the newest price of its family; a model of an unknown family is left out and reported as `unpriced_tokens` in `review.json`.

**Busiest month and peak day.** The month and the day with the most tokens processed. Without Claude Code tokens (export only), the month and the day with the most prompts.

**Orders of magnitude.** Plain divisions of the totals: words written by Claude divided by 80,000 (a 300-page book at about 270 words per page), active hours divided by 24, tokens and prompts divided by active days, tool calls divided by active hours, words written by Claude divided by words sent.

**Posters.** Each poster repeats one total from the story. No extra computation.

## History: archive, month summaries and ledger

Claude Code deletes transcripts older than `cleanupPeriodDays` (30 by default). Three files keep what was already counted.

**Archive** (`data/archive/START_END.json`). `recap.py snapshot` reads the complete days not stored yet (through yesterday) and writes one file per stretch of days, cut at month ends. A file is never rewritten. It holds the same aggregates a run produces for those days: tokens per model, tools, projects, hours, sessions, daily totals, the 2,500 most frequent single words, and short hashes of edited file paths (to count distinct files). A `run` uses the stretches that fall entirely inside the period and reads from disk only the days no stretch covers. Sessions and edited files are counted once across stretches; a session that crosses midnight between two stretches counts once in the total and once in each of the two days.

**Month summaries** (`data/months/YYYY-MM.json`). One per month with stored days, always the same fields: tokens, output tokens, sessions, prompts, active days, active and clock hours, tool calls, files edited, words, busiest day, models, top tools and top projects. `covered.whole_month` says whether every day of the month is stored. They describe Claude Code only; claude.ai chats and pull requests are read in full on every run.

**Ledger** (`data/ledger.json`). Each run and each snapshot store the daily totals (tokens, prompts, sessions, active hours), and a run uses, for every day, the highest value between the ledger and what it computed. It protects daily totals when a day was counted by a run but never stored by a snapshot; breakdowns by model, project and tool for such a day come only from what is still on disk.

