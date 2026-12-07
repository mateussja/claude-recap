# Reel

A vertical video of the recap for Instagram Reels, TikTok or Shorts: 1080 × 1920, 30 frames per second, H.264 MP4, silent unless you ask for the built-in music. Each scene shows one number with a 3D chart, in the same colors and typefaces as the cards. The page that draws it also works as a player where the person previews, picks scenes and generates the file.

Run it after `recap.py run` has built the data.

```bash
python3 "SKILL_DIR/scripts/recap.py" reel
```

A 30-second reel takes about 10 seconds to render on a recent laptop. The command prints where the files are:

| Path | What it is |
|---|---|
| `reel/claude-recap-reel-<preset>.mp4` | The video |
| `reel/claude-recap-reel-<preset>.png` | One frame of it, for a quick look |
| `site/reel.html` | Player and options page, opens in any browser |

## Choosing what goes in

Ask the person what they want to show before generating. Three presets cover most cases:

| Preset | Scenes | Length |
|---|---|---|
| `numbers` (default) | intro, tokens, prompts, days, hours, models, tools, prs, words, scale, value, summary | about 34 s |
| `full` | everything in `numbers` plus projects and records | about 40 s |
| `short` | intro, tokens, days, summary | about 14 s |

Project names appear only in the `projects` scene, and only `full` or an explicit scene list includes it. Every other scene is numbers. The names shown there are the ones on the cards, after `hide_projects` and `rename_projects`. Repository names never appear in the reel.

Options, as flags or in `config.json` (flags win):

| Flag | `config.json` → `reel` | Meaning |
|---|---|---|
| `--preset numbers\|full\|short` | `"preset"` | One of the presets above |
| `--scenes intro,tokens,days` | `"scenes": [...]` | Exact scenes, instead of a preset. They always play in the fixed order below |
| `--no-outro` | `"outro": false` | Leaves out the ending |
| `--seconds-per-scene 2.8` | `"seconds_per_scene"` | Base length of a scene, 1.6 to 6 |
| `--pace 1.4` | `"pace"` | Speed of the motion, 0.7 to 2. At 1.4 the numbers count, the charts grow and the camera moves 40% slower, and each scene lasts that much longer. Use it when the person finds the video too fast |
| `--name "Ana"` | `"name"` | Name on the opening scene. `""` for none. Default: the name on the cards |
| `--no-render` | | Only writes `site/reel.html` |
| `--frames 2,9.5,30` | | Writes those moments as PNG in `reel/frames/` instead of a video |

```json
{
  "reel": {"preset": "numbers", "outro": true, "seconds_per_scene": 2.8, "pace": 1}
}
```

## Scenes

Order is fixed. A scene whose data does not exist is skipped, and the command says which ones were left out.

| Id | Shows | Needs |
|---|---|---|
| `intro` | Year, period, active days, a 3D spark | Any source |
| `tokens` | Tokens processed, daily bars, cache share, output tokens, models | Claude Code |
| `prompts` | Prompts sent, one bar per month with its total on top, conversations | Any source |
| `days` | Active days as a relief calendar, streaks | Any source |
| `hours` | Active hours and a 24-hour ring of prompts; with only the claude.ai export, the peak hour | Any source |
| `models` | Most used model family, one sphere per model by share, and a legend with the name and share of each (top seven plus the rest when there are more than eight) | Claude Code |
| `projects` | Top five projects by tokens, **with names** | Claude Code |
| `tools` | Actions Claude ran, by kind | Claude Code |
| `prs` | Pull requests opened and merged, lines added | `gh` |
| `words` | Words sent and written, the words chosen for the cards | Any source |
| `scale` | What Claude wrote: the words as a shelf of 300-page books, then lines of code in pull requests and files edited | Claude Code |
| `value` | API list-price value | Claude Code |
| `records` | Best day in tokens and prompts, longest streak, parallel sessions | Any source |
| `summary` | Six headline numbers on one screen | Any source |
| `outro` | Ending: 3D spark, "claude-recap" and the prompt that starts the skill, typed into a message box | |

## Length and pace

Two dials change how long the video runs. `--seconds-per-scene` only changes how long each scene stays on screen after its motion ends. `--pace` slows or speeds the motion itself. For a calm video of 45 to 60 seconds, start with `--pace 1.4 --seconds-per-scene 3.5` and about ten scenes. A person who says the video feels rushed wants `--pace`, not more seconds.

## Totals only

When the recap was built with `"timeline": false` (see "Totals only" in `SKILL.md`), the Reel follows it: the prompts scene shows one bar per day of the week with the prompts of an average active day on top (prompts on that weekday divided by its days with activity), the days scene shows one grid ordered by intensity and the tokens scene ranks the days from the busiest to the lightest. Nothing is drawn along the calendar.

## The ending

By default the video closes with about seven seconds: the claude-recap mark, the name of the skill, then a message box where the prompt that starts it is typed (`Build my Claude recap with github.com/mateussja/claude-recap`, in the language of the video) and sent. People who watch it can copy that line into their own Claude. Keep it unless the person asks otherwise; it is their video, and `--no-outro` or `"outro": false` removes it without any other change.

## Music

The file is silent by default, and most people add a song in the Instagram or TikTok editor, which also helps reach. When the person wants the video to come with sound, `--music drive` (upbeat, 104 beats per minute) or `--music calm` (84 beats per minute) adds a soundtrack. The page builds it itself from oscillators and noise, so it is original and free to post anywhere. It follows the video: the beat starts on the first cut, a soft sweep leads into every scene, keys click while the prompt is typed and a chime marks the send.

| Flag | `config.json` → `reel` | Meaning |
|---|---|---|
| `--music drive\|calm\|none` | `"music"` | Built-in soundtrack. With music the file name ends in `-drive` or `-calm`, so versions sit side by side |

You cannot hear the result. Say so, offer both styles, and let the person choose by ear. Sound is encoded by the browser (AAC); where the browser cannot, `ffmpeg` adds it when installed, and otherwise the track is written as a `.wav` next to the video.

## Language

On-screen text follows the language of the recap (`meta.lang` in `data/data.json`). Portuguese, English and Spanish ship in `assets/reel-locales.json`. For any other language, translate the strings and put them under the key `"reel"` of `locale.json` in the output folder, using the `"en"` block of `assets/reel-locales.json` as the template. Anything you leave out stays in English. Keep `{placeholders}` as they are; a `|` separates singular from plural.

```json
{"reel": {"brand": "Mon année avec Claude", "tokens": {"label": "Tokens traités"}, "outro": {"made": "fait avec la skill", "ask": "Demandez à votre Claude", "prompt": "Crée mon récap Claude avec {link}", "where": "Fonctionne dans Claude Code"}}}
```

Numbers and month names: set `months`, `dateOrder` (`"dm"` or `"md"`), `hour12` and the `units` block for the language.

## Look before you deliver

Read `reel/claude-recap-reel-<preset>.png`. For a closer check, `--frames 2,6,12,20,30` writes single frames you can read one by one. Text is fitted to its area by measuring, and important content stays out of the top 250 px and bottom 320 px that the Instagram interface covers. If something still looks wrong, shorten the name or drop the scene.

Then tell the person where the MP4 is, how long it runs, which scenes it has and whether it carries music.

## The page

`site/reel.html` is a normal page. Opened in Chrome or Edge it plays the reel in a loop and has a panel with the mode, a checkbox per scene, the scene length and a "generate video" button, which encodes in that browser and downloads the MP4. Offer it when the person wants to try combinations themselves. Scenes without data do not appear in the panel; the `projects` checkbox exists only when the page was written with `--preset full` or `--scenes ... projects`.

## Problems

| Output | What to do |
|---|---|
| `No recap data` | Run `recap.py run` first |
| `CANNOT RENDER HERE` (exit code 3) | No browser, or the browser here cannot encode H.264 and `ffmpeg` is not installed. Open `site/reel.html` in the person's own Chrome or Edge and use the button on the page |
| `PROBLEM web fonts did not load` | The machine was offline. Run again when online |
| `PROBLEM WebGL was not available` | The 3D layers are missing. Generate from the page in a normal browser window |
| `Unknown scene` | Use the ids in the table above |
| `left out for lack of data` | That source is missing; see "What each card needs" in `SKILL.md` |
| File over the size a platform accepts | Use `--preset short` or fewer scenes |

## How it works

`reel.py` writes the page with the numbers it needs (project names only when the projects scene is on), serves it on `127.0.0.1` with a one-time token, opens it in a headless Chrome, Edge, Brave or Chromium, and receives the finished file back on the same local address. The page draws every frame on a canvas (WebGL for the 3D parts) and encodes with the browser's own H.264 encoder. When that encoder is missing and `ffmpeg` is installed, frames are piped to `ffmpeg` instead. Nothing is uploaded anywhere.
