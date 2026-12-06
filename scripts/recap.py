#!/usr/bin/env python3
"""claude-recap command line. Standard library only, Python 3.8 or newer.

  recap.py doctor                 what data and tools exist on this machine, and what to do next
  recap.py run                    collect everything, build the page, render the images
  recap.py build                  rebuild page and images after editing config.json (fast, no rescan)
  recap.py fetch-export [FILE]    open the needed download links of a claude.ai export manifest
  recap.py open-link URL          check that an export link is a Claude link, then open it in the browser
  recap.py reel                   render the video (Reel) from the last build
  recap.py snapshot               store the days not stored yet, so history outlives transcript cleanup
  recap.py schedule               show, install or remove the weekly job that runs snapshot
"""
import argparse
import json
import os
import sys
import time
import webbrowser
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from claude_recap import __version__, archive, build, collect, discover, render, schedule  # noqa: E402

DEFAULT_OUT = os.path.join(os.path.expanduser('~'), 'claude-recap')


def say(*a):
    print(*a, flush=True)


def human_size(n):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if n < 1024 or unit == 'GB':
            return ('%.1f %s' % (n, unit)) if unit != 'B' else '%d B' % n
        n /= 1024.0


def export_state(found):
    kinds = {a['kind'] for a in found['archives']} | {f['kind'] for f in found['folders']}
    pending = []
    for m in found['manifests']:
        for f in m['files']:
            if f['category'] in discover.EXPORT_CATEGORIES and not f['downloaded'] and f['category'] not in kinds:
                pending.append((m, f))
    return kinds, pending


def cmd_doctor(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    cfg = build.load_config(out)
    dirs = discover.claude_dirs()
    files = discover.transcript_files(dirs, list(cfg['extra_dirs']) + list(a.extra_dir or []))
    size = 0
    mt = []
    for f in files:
        try:
            st = os.stat(f)
            size += st.st_size
            mt.append(st.st_mtime)
        except OSError:
            pass
    found = discover.find_exports(list(cfg['export_paths']) + list(a.export or []), scan_downloads=not a.no_export_scan)
    kinds, pending = export_state(found)
    login = None if (a.no_github or not cfg['github']) else discover.gh_login()
    browser = discover.find_browser()
    cleanup = discover.cleanup_days(dirs)
    syslang = discover.system_language()
    stored, job = archive.load(out), schedule.installed()
    start, end = collect.period(a.year, a.since, a.until)
    rep = {
        'version': __version__, 'python': sys.version.split()[0], 'platform': sys.platform, 'out': out, 'system_language': syslang,
        'period': {'start': start.isoformat(), 'end': end.isoformat()},
        'claude_code': {'dirs': dirs, 'files': len(files), 'bytes': size,
                        'oldest_file': datetime.fromtimestamp(min(mt)).date().isoformat() if mt else None,
                        'newest_file': datetime.fromtimestamp(max(mt)).date().isoformat() if mt else None,
                        'cleanupPeriodDays': cleanup},
        'history': {'stored_through': stored[-1]['end'].isoformat() if stored else None, 'stored_from': stored[0]['start'].isoformat() if stored else None,
                    'weekly_snapshot_job': job},
        'export': {'found': sorted(kinds), 'archives': [x['path'] for x in found['archives']], 'folders': [x['path'] for x in found['folders']],
                   'manifests': [{'path': m['path'], 'expired': m['expired'], 'age_hours': m['age_hours'],
                                  'pending': [f['category'] for mm, f in pending if mm is m]} for m in found['manifests']]},
        'github': {'login': login, 'skipped': bool(a.no_github or not cfg['github'])}, 'browser': browser,
        'previous_run': os.path.isfile(os.path.join(out, 'data', 'raw.json')),
    }
    steps = []
    if not files and 'conversations' not in kinds:
        steps.append('No data source yet. Ask the person to request the claude.ai export (see references/export.md).')
    keep = (cleanup or 30) if isinstance(cleanup, (int, float)) else 30
    if files and keep < 366 and not job:
        steps.append('Claude Code deletes transcripts older than %d days and no weekly snapshot is set up, so next year\'s recap would cover little. Offer `recap.py schedule --install` (see SKILL.md, "Keep history").' % keep)
    if 'conversations' not in kinds:
        live = [m for m, _f in pending if not m['expired']]
        if live:
            steps.append('An export manifest is waiting with valid links: run `recap.py fetch-export` (opens 1-2 downloads in the browser).')
        elif found['manifests']:
            steps.append('The export manifest found has expired links. Ask the person to request a new export.')
        else:
            steps.append('No claude.ai export found. Optional but recommended: it adds chat history for the whole period (see references/export.md).')
    if not login and not rep['github']['skipped']:
        steps.append('GitHub pull requests will be skipped (gh CLI missing or not signed in). Optional: `gh auth login`.')
    if not browser:
        steps.append('No Chrome, Edge, Brave or Chromium found: the page is built but PNG images are not. Set CLAUDE_RECAP_BROWSER or install one.')
    steps.append('Run `recap.py run` to build the recap with what is available now.')
    rep['next_steps'] = steps
    if a.json:
        say(json.dumps(rep, indent=1, ensure_ascii=False))
        return 0
    cc = rep['claude_code']
    say('claude-recap %s  |  Python %s  |  %s' % (__version__, rep['python'], sys.platform))
    say('Period              %s to %s' % (start, end))
    if files:
        say('Claude Code         FOUND  %d transcript files, %s (files last modified between %s and %s; the run reports the real first day)' % (len(files), human_size(size), cc['oldest_file'], cc['newest_file']))
        say('  cleanupPeriodDays %s' % ('NOT SET (default: transcripts older than 30 days are deleted)' if cleanup is None else cleanup))
        say('  history archive   %s' % ('stored from %s through %s' % (stored[0]['start'], stored[-1]['end']) if stored else 'empty (`recap.py snapshot` fills it)'))
        say('  weekly snapshot   %s' % ('installed' if job else 'not installed' if job is False else 'unknown (no crontab here)'))
    else:
        say('Claude Code         NOT FOUND  (looked in %s)' % (', '.join(dirs) or '~/.claude/projects'))
    if kinds:
        say('claude.ai export    FOUND  ' + ', '.join(sorted(kinds)))
        for x in found['archives'] + found['folders']:
            say('  ' + x['path'])
    elif found['manifests']:
        m = found['manifests'][0]
        say('claude.ai export    MANIFEST ONLY  %s (%s)' % (m['path'], 'links expired' if m['expired'] else 'links still valid'))
    else:
        say('claude.ai export    NOT FOUND')
    say('GitHub (gh)         ' + ('SKIPPED' if rep['github']['skipped'] else 'READY  ' + login if login else 'NOT AVAILABLE'))
    say('System language     %s' % (syslang or 'unknown'))
    say('Browser for images  ' + (browser or 'NOT FOUND'))
    say('Output folder       %s%s' % (out, '  (has a previous run)' if rep['previous_run'] else ''))
    say('')
    say('Next steps:')
    for i, s in enumerate(steps, 1):
        say(' %d. %s' % (i, s))
    return 0


TIMELINE_HELP = ('charts along the calendar (tokens per day, conversations per month, activity calendar, hours per day, months card): '
                 'on (default) or off, which shows totals only')


def do_build(out, raw, cfg, no_render, today=None):
    lang = build.pick_lang(cfg, raw, discover.system_language())
    strings, source = build.load_strings(lang, out)
    try:
        data = build.compute(raw, cfg, today, strings, lang)
    except ValueError as e:
        say('NOTHING TO SHOW: %s' % e)
        say('Check `recap.py doctor`. A claude.ai export or Claude Code transcripts in the period are needed.')
        return 2
    index = build.write_page(out, data, strings)
    rv = build.review(data, raw, source)
    files = build.card_files(data)
    problems, sheets = [], []
    browser = None if no_render else discover.find_browser()
    if browser:
        pr = render.probe(browser, index)
        if pr is None:
            problems.append('The browser did not answer the layout check; images may be missing.')
        else:
            if not pr.get('fonts'):
                problems.append('Web fonts did not load (offline?). Images use fallback fonts; run again when online.')
            for cid in pr.get('overflow') or []:
                problems.append('Card "%s" has text outside its area. Shorten the text involved (a project name with rename_projects, a translated string in locale.json), or leave the card out with skip_cards.' % cid)
        _written, errs = render.render(browser, index, files, os.path.join(out, 'stories'), log=None)
        problems += errs
        sheets = render.contact_sheets(browser, index, files, os.path.join(out, 'data', 'sheets'))
    elif not no_render:
        problems.append('No Chromium-family browser found: PNG images were not rendered. The page still works: ' + index)
    rv['problems'] = problems
    rv['files'] = {'page': index, 'images': os.path.join(out, 'stories') if browser else None, 'config': os.path.join(out, 'config.json'), 'contact_sheets': sheets}
    with open(os.path.join(out, 'data', 'review.json'), 'w', encoding='utf-8') as fh:
        json.dump(rv, fh, ensure_ascii=False, indent=1)

    k = data['k']
    say('')
    say('RECAP BUILT  %s to %s  |  language %s (card text: %s)  |  name on cards: %s' % (k['first'], k['last'], lang, source, data['meta']['name'] or '(none)'))
    say('  tokens %s | conversations %s (Claude Code %s, claude.ai %s, Design %s) | prompts %s' % (
        format(k['tokens_total'], ','), k['conversations'], k['sessions_code'], k['chat_convs'], k['design_chats'], k['prompts']))
    say('  active days %s of %s | best streak %s | active hours %s | PRs %s (%s merged) | list-price value US$ %s' % (
        k['active_days'], k['span_days'], k['streak_best'], k['hours_active'], k['prs_total'], k['prs_merged'], format(k['cost_usd'], ',')))
    say('  story (%d cards): %s' % (len(data['cards']), ', '.join(data['cards'])))
    say('  extras (%d): %s' % (len(data['extras']), ', '.join(data['extras']) or '(none)'))
    for cid, reason in data['skipped'].items():
        say('  left out: %s (%s)' % (cid, reason))
    say('  project names: policy "%s". Real names printed: %s%s' % (
        data['meta']['names'], ', '.join(rv['real_project_names_printed']) or '(none)',
        ' (only on: %s)' % ', '.join(rv['cards_that_print_real_project_names']) if rv['real_project_names_printed'] else ''))
    if rv['repos_printed']:
        say('  repository names printed: ' + ', '.join(rv['repos_printed']))
    m, late = data['meta'], data['meta']['history_late_days']
    if not m['timeline']:
        say('  calendar charts: off ("timeline": false). Totals only: no chart along the calendar, no months card. `--timeline on` brings them back.')
    elif late > build.LATE_HISTORY_DAYS:
        say('  NOTE Claude Code history starts %s, %d days after the period does (%s): charts along the calendar look thin before that date. '
            'Tell the person and let them choose; `build --timeline off` makes totals-only cards.' % (k['tokens_first'] or k['code_first'], late, k['first']))
    say('  words on card%s: %s' % (' (automatic, curate them)' if not k['words_curated'] else '', ', '.join(w['word'] for w in data['words']) or '(none)'))
    if source.startswith('en (no built-in'):
        say('  NOTE card text is in English: no translation shipped for "%s". Translate assets/locales/en.json into <out>/locale.json and run build (see SKILL.md, "Language").' % lang)
    for w in data['warnings']:
        say('  WARNING ' + w)
    for p in problems:
        say('  PROBLEM ' + p)
    say('')
    say('Page    ' + index)
    if browser:
        say('Images  ' + os.path.join(out, 'stories') + '  (%d PNG, 1080x1920: story first, extras after)' % len(files))
    if sheets:
        say('Sheets  ' + ', '.join(sheets) + '  (all cards side by side: look at them before showing the result)')
    say('Review  ' + os.path.join(out, 'data', 'review.json') + '  (names and words to confirm with the person before sharing)')
    say('Config  ' + os.path.join(out, 'config.json') + '  (edit, then run `recap.py build`)')
    return 1 if any(p.startswith('Card') for p in problems) else 0


def _set_timeline(cfg, value):
    if value:
        cfg['timeline'] = value == 'on'


def cmd_run(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    cfg = build.load_config(out)
    if a.name is not None:
        cfg['name'] = a.name
    if a.lang:
        cfg['lang'] = a.lang
    if a.names:
        cfg['project_names'] = a.names
    _set_timeline(cfg, a.timeline)
    for p in a.extra_dir or []:
        if p not in cfg['extra_dirs']:
            cfg['extra_dirs'].append(p)
    for p in a.export or []:
        if p not in cfg['export_paths']:
            cfg['export_paths'].append(p)
    if a.no_github:
        cfg['github'] = False
    build.save_config(out, cfg)
    today = date.fromisoformat(a.today) if a.today else None
    start, end = collect.period(a.year, a.since, a.until, today)
    dirs = discover.claude_dirs()
    files = discover.transcript_files(dirs, cfg['extra_dirs'])
    found = discover.find_exports(cfg['export_paths'], scan_downloads=not a.no_export_scan)
    say('claude-recap %s: collecting %s to %s' % (__version__, start, end))
    say('  Claude Code: %d transcript files' % len(files))
    t = time.time()
    raw = collect.collect(out, files, dirs, found, start, end, use_github=bool(cfg['github']) and not a.prs_file, prs_file=a.prs_file, log=say)
    say('  collected in %.0f s' % (time.time() - t))
    return do_build(out, raw, cfg, a.no_render, today or end)


def cmd_build(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    try:
        with open(os.path.join(out, 'data', 'raw.json'), encoding='utf-8') as fh:
            raw = json.load(fh)
    except OSError:
        say('No data yet in %s. Run `recap.py run` first.' % out)
        return 2
    cfg = build.load_config(out)
    if a.timeline:
        _set_timeline(cfg, a.timeline)
        build.save_config(out, cfg)
    return do_build(out, raw, cfg, a.no_render, date.fromisoformat(raw['period']['end']))


def cmd_snapshot(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    cfg = build.load_config(out)
    dirs = discover.claude_dirs()
    files = discover.transcript_files(dirs, cfg['extra_dirs'])
    today = date.fromisoformat(a.today) if a.today else date.today()
    say('claude-recap snapshot, %s: %d transcript files' % (datetime.now().isoformat(timespec='seconds'), len(files)))
    before = archive.load(out)
    written, months = archive.snapshot(out, files, os.path.expanduser('~'), today, log=say)
    stored = archive.load(out)
    if not written:
        say('Nothing new to store. ' + ('History is stored through %s.' % stored[-1]['end'] if stored else 'No Claude Code transcripts found.'))
        return 0
    days = {}
    for c in stored:
        if c['start'] >= written[0]['start']:
            days.update(c['code'].get('days') or {})
    collect.merge_ledger(os.path.join(out, 'data', 'ledger.json'), days, written[0]['start'].isoformat(), written[-1]['end'].isoformat())
    for w in written:
        say('  stored %s to %s: %s tokens, %d sessions, %d prompts' % (w['start'], w['end'], format(w['tokens'], ','), w['sessions'], w['prompts']))
    for m in months:
        say('  month %s%s: %s tokens | %d sessions | %d prompts | %s active hours | %d active days' % (
            m['month'], '' if m['covered']['whole_month'] else ' (%s to %s)' % (m['covered']['from'], m['covered']['to']),
            format(m['tokens'], ','), m['sessions'], m['prompts'], m['active_hours'], m['active_days']))
    keep = discover.cleanup_days(dirs)
    keep = keep if isinstance(keep, (int, float)) and keep > 0 else 30
    if not before and (today - written[0]['start']).days > keep:
        say('  NOTE days older than %d days may be incomplete: Claude Code had already deleted part of their transcripts. From now on every day is stored while complete.' % keep)
    say('Archive %s  (one file per stretch of days, never rewritten)' % archive.archive_dir(out))
    say('Months  %s  (one summary per month, same fields every month)' % archive.months_dir(out))
    return 0


def cmd_schedule(a):
    out = os.path.abspath(os.path.expanduser(a.out))
    if a.install:
        ok, msg = schedule.install(out)
        say(('INSTALLED: ' if ok else 'NOT INSTALLED: ') + msg)
        if ok:
            say('It runs `recap.py snapshot --out %s` every Monday at %02d:00 and writes to %s.' % (out, schedule.HOUR, schedule.log_path(out)))
            say('Remove it with `recap.py schedule --remove`.')
        return 0 if ok else 3
    if a.remove:
        ok, msg = schedule.remove()
        say(('REMOVED: ' if ok else 'NOT REMOVED: ') + msg)
        return 0 if ok else 3
    state = schedule.installed()
    when, definition = schedule.describe(out)
    say('Weekly snapshot job: %s' % ('installed' if state else 'not installed' if state is False else 'unknown (no crontab here)'))
    say('`recap.py schedule --install` would run `recap.py snapshot` ' + when)
    say('')
    say(definition.rstrip())
    return 0


def cmd_fetch(a):
    found = discover.find_exports([a.manifest] if a.manifest else [], scan_downloads=not a.manifest)
    if not found['manifests']:
        say('No export manifest found. Expected a file named manifest-*.json in the Downloads folder.')
        return 2
    m = sorted(found['manifests'], key=lambda x: x['age_hours'] if x['age_hours'] is not None else 1e9)[0]
    if m['expired']:
        say('The links in %s expired (older than 24 hours). Request a new export in claude.ai > Settings > Privacy.' % m['path'])
        return 2
    todo = [f for f in m['files'] if f['category'] in discover.EXPORT_CATEGORIES and not f['downloaded']]
    if not todo:
        say('Nothing to download: the needed export files are already next to the manifest.')
        return 0
    for f in todo:
        if not discover.export_link_ok(f['url']):
            say('Refusing a link that is not a Claude address: %s' % f['category'])
            return 2
    for f in todo:
        say('Opening in the default browser: %s (%s)' % (f['filename'], f['category']))
        if not a.dry_run:
            webbrowser.open(f['url'])
            time.sleep(1.5)
    if a.dry_run:
        return 0
    say('Waiting for the downloads (the browser must be signed in to claude.ai)...')
    end = time.time() + a.wait
    while time.time() < end:
        if all(os.path.isfile(f['path']) for f in todo):
            say('Export files downloaded: ' + ', '.join(f['filename'] for f in todo))
            return 0
        time.sleep(2)
    missing = [f['filename'] for f in todo if not os.path.isfile(f['path'])]
    say('Still missing after %d s: %s' % (a.wait, ', '.join(missing)))
    say('If the browser showed a sign-in page, the person signs in and you run this again. If it saved elsewhere, pass the folder with --export on `run`.')
    return 1


def cmd_open(a):
    if not discover.export_link_ok(a.url):
        say('Refused: not an https link to claude.ai, claude.com or anthropic.com.')
        return 2
    say('Opening in the default browser.')
    webbrowser.open(a.url)
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog='recap.py', description='A year in review of your Claude usage, built on this machine.')
    ap.add_argument('--version', action='version', version=__version__)
    sub = ap.add_subparsers(dest='cmd')

    def common(p):
        p.add_argument('--out', default=DEFAULT_OUT, help='output folder (default: ~/claude-recap)')
        p.add_argument('--year', type=int, help='calendar year (default: this year; last year during January)')
        p.add_argument('--since', help='start date YYYY-MM-DD, instead of --year')
        p.add_argument('--until', help='end date YYYY-MM-DD')
        p.add_argument('--export', action='append', help='claude.ai export: zip, folder or manifest (repeatable)')
        p.add_argument('--no-export-scan', action='store_true', help='do not look for an export in the Downloads folder')
        p.add_argument('--extra-dir', action='append', help='another folder with Claude Code .jsonl transcripts (repeatable)')

    p = sub.add_parser('doctor', help='show data sources, tools and next steps')
    common(p)
    p.add_argument('--json', action='store_true')
    p.add_argument('--no-github', action='store_true', help='do not call gh')
    p = sub.add_parser('run', help='collect, build and render')
    common(p)
    p.add_argument('--name', help='name printed on the cards')
    p.add_argument('--lang', help="language of the cards: a code such as pt-BR, en, es, fr, de, ja; 'auto' guesses")
    p.add_argument('--names', choices=list(build.NAME_POLICIES), help='where real project names may appear (default: projects_card)')
    p.add_argument('--no-github', action='store_true')
    p.add_argument('--timeline', choices=['on', 'off'], help=TIMELINE_HELP)
    p.add_argument('--no-render', action='store_true', help='build the page only, no PNG images')
    p.add_argument('--prs-file', help=argparse.SUPPRESS)
    p.add_argument('--today', help=argparse.SUPPRESS)
    p = sub.add_parser('build', help='rebuild after editing config.json')
    p.add_argument('--out', default=DEFAULT_OUT)
    p.add_argument('--timeline', choices=['on', 'off'], help=TIMELINE_HELP)
    p.add_argument('--no-render', action='store_true')
    p = sub.add_parser('fetch-export', help='open the needed links of an export manifest')
    p.add_argument('manifest', nargs='?')
    p.add_argument('--wait', type=int, default=120)
    p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('open-link', help='validate and open an export link from the e-mail')
    p.add_argument('url')
    p = sub.add_parser('snapshot', help='store complete days not stored yet (history that outlives transcript cleanup)')
    p.add_argument('--out', default=DEFAULT_OUT)
    p.add_argument('--today', help=argparse.SUPPRESS)
    p = sub.add_parser('schedule', help='show, install or remove the weekly job that runs snapshot')
    p.add_argument('--out', default=DEFAULT_OUT)
    g = p.add_mutually_exclusive_group()
    g.add_argument('--install', action='store_true', help='install the weekly job for this user')
    g.add_argument('--remove', action='store_true', help='remove the weekly job')
    p = sub.add_parser('reel', help='render the video (Reel) from the last build', conflict_handler='resolve')
    p.add_argument('--out', default=DEFAULT_OUT)
    try:
        from claude_recap import reel as reel_mod
        reel_mod.add_arguments(p)
    except ImportError:
        reel_mod = None
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    if a.cmd == 'reel':
        if reel_mod is None:
            say('The reel module is missing from this copy of claude-recap.')
            return 2
        a.out = os.path.abspath(os.path.expanduser(a.out))
        return reel_mod.run(a)
    return {'doctor': cmd_doctor, 'run': cmd_run, 'build': cmd_build, 'fetch-export': cmd_fetch, 'open-link': cmd_open,
            'snapshot': cmd_snapshot, 'schedule': cmd_schedule}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
