"""Keeps Claude Code history after the transcripts are gone.

Claude Code deletes transcripts after a retention period (30 days unless configured). A snapshot reads the days
that are complete and still on disk, and stores their aggregates in small files under <out>/data/archive, one file
per stretch of days inside a month. A stretch is written once and never changed. A later recap adds those files to
whatever is still on disk, so models, tools, projects and words stay counted for the whole period.

Each month that has stored days also gets a summary with the same fields in <out>/data/months/YYYY-MM.json.

The files hold what raw.json holds: counts, dates, project folder names, model ids, tool names and single-word
counts. No prompt, answer or file content.
"""
import calendar
import collections
import json
import os
import re
from datetime import date, datetime, timedelta

WORDS_KEPT = 2500           # most frequent words stored per stretch
_NAME = re.compile(r'^(\d{4}-\d\d-\d\d)_(\d{4}-\d\d-\d\d)\.json$')
_STAMP = re.compile(r'"timestamp"\s*:\s*"([^"]+)"')
_SUMS = ('prompts', 'auto_prompts', 'words_user', 'words_claude', 'images_sent', 'assistant_msgs', 'tool_calls', 'active_hours', 'clock_hours')
_USAGE = ('input', 'output', 'cache_read', 'cache_write_5m', 'cache_write_1h', 'msgs')


def archive_dir(out_dir):
    return os.path.join(out_dir, 'data', 'archive')


def months_dir(out_dir):
    return os.path.join(out_dir, 'data', 'months')


def _stamp(d):
    return datetime(d.year, d.month, d.day).timestamp()


def load(out_dir):
    """Stored stretches, oldest first: [{'start': date, 'end': date, 'code': {...}}]. Broken files are ignored."""
    out = []
    try:
        names = sorted(os.listdir(archive_dir(out_dir)))
    except OSError:
        return out
    for n in names:
        m = _NAME.match(n)
        if not m:
            continue
        try:
            with open(os.path.join(archive_dir(out_dir), n), encoding='utf-8') as fh:
                doc = json.load(fh)
            a, b = date.fromisoformat(m.group(1)), date.fromisoformat(m.group(2))
            if isinstance(doc.get('code'), dict) and a <= b:
                out.append({'start': a, 'end': b, 'code': doc['code'], 'saved': doc.get('saved')})
        except (OSError, ValueError, AttributeError):
            continue
    out.sort(key=lambda c: c['start'])
    kept, last = [], None
    for c in out:                                   # stretches never overlap; drop one that does
        if last is None or c['start'] > last:
            kept.append(c)
            last = c['end']
    return kept


def inside(chunks, start, end):
    return [c for c in chunks if start <= c['start'] and c['end'] <= end]


def gaps(chunks, start, end):
    """Day ranges of [start, end] that no stored stretch covers."""
    out, cur = [], start
    for c in chunks:
        if c['start'] > cur:
            out.append((cur, c['start'] - timedelta(days=1)))
        cur = max(cur, c['end'] + timedelta(days=1))
    if cur <= end:
        out.append((cur, end))
    return out


def windows(first, last):
    """Stretches of days from first to last, cut at month ends."""
    out, a = [], first
    while a <= last:
        b = min(last, date(a.year, a.month, calendar.monthrange(a.year, a.month)[1]))
        out.append((a, b))
        a = b + timedelta(days=1)
    return out


def first_record_day(files, parse_ts, day_of):
    """Day of the oldest record on disk, reading only the first lines of each transcript."""
    best = None
    for path in files:
        try:
            with open(path, encoding='utf-8', errors='ignore') as fh:
                for i, line in enumerate(fh):
                    m = _STAMP.search(line[:4000]) or _STAMP.search(line)
                    if m:
                        ts = parse_ts(m.group(1))
                        if ts is not None:
                            d = day_of(ts)
                            best = d if best is None or d < best else best
                            break
                    if i >= 60:
                        break
        except OSError:
            continue
    return date.fromisoformat(best) if best else None


def pack(code):
    """A scan result as plain JSON."""
    c = dict(code)
    w = code.get('_words') or {}
    c['_words'] = w.most_common(WORDS_KEPT) if hasattr(w, 'most_common') else list(w)[:WORDS_KEPT]
    c['_sessions'] = sorted(code.get('_sessions') or [])
    c['_edited'] = sorted(code.get('_edited') or [])
    return c


def merge(parts):
    """Adds up scan results of day ranges that do not overlap."""
    out = dict.fromkeys(_SUMS, 0)
    out.update(longest_prompt_words=0, max_concurrent=0, max_concurrent_at=None, files=0)
    tools, entry, words = collections.Counter(), collections.Counter(), collections.Counter()
    models, fam, proj, days = {}, {}, {}, {}
    hourweek = [[0] * 24 for _ in range(7)]
    top, versions, sessions, edited, first = [], set(), set(), set(), None
    for c in parts:
        for k in _SUMS:
            out[k] += c.get(k) or 0
        out['files'] += c.get('files') or 0
        out['longest_prompt_words'] = max(out['longest_prompt_words'], c.get('longest_prompt_words') or 0)
        if (c.get('max_concurrent') or 0) > out['max_concurrent']:
            out['max_concurrent'], out['max_concurrent_at'] = c['max_concurrent'], c.get('max_concurrent_at')
        for name, n in c.get('tools') or []:
            tools[name] += n
        for name, n in c.get('entrypoints') or []:
            entry[name] += n
        for m, u in (c.get('models') or {}).items():
            dst = models.setdefault(m, dict.fromkeys(_USAGE, 0))
            for k in _USAGE:
                dst[k] += u.get(k) or 0
        for month, f in (c.get('family_month') or {}).items():
            dst = fam.setdefault(month, {})
            for k, v in f.items():
                dst[k] = dst.get(k, 0) + v
        for p in c.get('projects') or []:
            dst = proj.setdefault(p['name'], {'name': p['name'], 'tokens': 0, 'sessions': 0, 'prompts': 0, 'active_h': 0.0, 'weeks': {}})
            for k in ('tokens', 'sessions', 'prompts', 'active_h'):
                dst[k] += p.get(k) or 0
            for w, v in (p.get('weeks') or {}).items():
                dst['weeks'][w] = dst['weeks'].get(w, 0) + v
        for a, row in enumerate(c.get('hourweek') or []):
            for h, v in enumerate(row):
                hourweek[a][h] += v
        top += c.get('top_sessions') or []
        versions.update(c.get('versions') or [])
        for d, row in (c.get('days') or {}).items():
            cur = days.get(d)
            days[d] = dict(row) if cur is None else {k: max(cur.get(k, 0), row.get(k, 0)) for k in set(cur) | set(row)}
        f = c.get('first_tokens_day')
        first = f if f and (first is None or f < first) else first
        w = c.get('_words') or {}
        words.update(w if hasattr(w, 'most_common') else {k: v for k, v in w})
        sessions.update(c.get('_sessions') or [])
        edited.update(c.get('_edited') or [])
    for p in proj.values():
        p['active_h'] = round(p['active_h'], 1)
    vs = sorted(versions)
    out.update({
        'sessions': len(sessions), 'tools': tools.most_common(), 'files_edited': len(edited), 'models': models, 'family_month': fam,
        'projects': sorted(proj.values(), key=lambda p: (-p['tokens'], -p['sessions'])), 'hourweek': hourweek,
        'top_sessions': sorted(top, key=lambda r: -r.get('active_h', 0))[:5], 'entrypoints': entry.most_common(),
        'versions': vs[:1] + vs[-1:] if vs else [], 'days': dict(sorted(days.items())), 'first_tokens_day': first,
        '_words': words, '_sessions': sessions, '_edited': edited,
    })
    return out


def month_summary(month, chunks):
    """One month in a fixed shape, from the stretches stored for it."""
    y, m = int(month[:4]), int(month[5:7])
    c = merge([x['code'] for x in chunks])
    days = c['days']
    covered = sum((x['end'] - x['start']).days + 1 for x in chunks)
    busiest = max(days.items(), key=lambda kv: kv[1].get('t', 0)) if days else None
    return {
        'schema': 1, 'month': month, 'source': 'Claude Code transcripts',
        'covered': {'from': chunks[0]['start'].isoformat(), 'to': chunks[-1]['end'].isoformat(), 'days': covered,
                    'whole_month': covered == calendar.monthrange(y, m)[1]},
        'tokens': sum(d.get('t', 0) for d in days.values()), 'output_tokens': sum(d.get('o', 0) for d in days.values()),
        'sessions': c['sessions'], 'prompts': c['prompts'], 'active_days': sum(1 for d in days.values() if d.get('t') or d.get('p') or d.get('s')),
        'active_hours': round(c['active_hours'], 1), 'clock_hours': round(c['clock_hours'], 1), 'max_concurrent': c['max_concurrent'],
        'tool_calls': c['tool_calls'], 'files_edited': c['files_edited'], 'words_user': c['words_user'], 'words_claude': c['words_claude'],
        'busiest_day': {'date': busiest[0], 'tokens': busiest[1].get('t', 0)} if busiest and busiest[1].get('t') else None,
        'models': sorted(({'model': k, 'tokens': u['input'] + u['output'] + u['cache_read'] + u['cache_write_5m'] + u['cache_write_1h'], 'output': u['output']}
                          for k, u in c['models'].items()), key=lambda r: -r['tokens']),
        'tools': [list(t) for t in c['tools'][:10]],
        'projects': [{k: p[k] for k in ('name', 'tokens', 'sessions', 'prompts', 'active_h')} for p in c['projects'][:10]],
    }


def write_months(out_dir, months=None):
    """Writes the summary of every month that has stored days (or only the months given). Returns the summaries."""
    by = collections.OrderedDict()
    for c in load(out_dir):
        by.setdefault(c['start'].strftime('%Y-%m'), []).append(c)
    os.makedirs(months_dir(out_dir), exist_ok=True)
    out = []
    for month, chunks in by.items():
        if months is not None and month not in months:
            continue
        s = month_summary(month, chunks)
        with open(os.path.join(months_dir(out_dir), month + '.json'), 'w', encoding='utf-8') as fh:
            json.dump(s, fh, ensure_ascii=False, indent=1)
        out.append(s)
    return out


def snapshot(out_dir, files, home, today=None, log=None):
    """Stores every complete day not stored yet. Returns (stretches written, month summaries rewritten)."""
    from . import collect                        # late import: collect uses this module too
    log = log or (lambda *_a: None)
    today = today or date.today()
    last_day = today - timedelta(days=1)         # today is still in progress
    chunks = load(out_dir)
    if chunks:
        start = chunks[-1]['end'] + timedelta(days=1)
    else:
        start = first_record_day(files, collect.parse_ts, collect.day_of)
        if start is None:
            return [], []
    if start > last_day:
        return [], []
    os.makedirs(archive_dir(out_dir), exist_ok=True)
    written = []
    for a, b in windows(start, last_day):
        t0, t1 = _stamp(a), _stamp(b + timedelta(days=1))
        recent = []
        for f in files:
            try:
                if os.path.getmtime(f) >= t0:
                    recent.append(f)
            except OSError:
                continue
        log('  reading %s to %s (%d files)' % (a, b, len(recent)))
        code = collect.scan_code(recent, t0, t1, home)
        doc = {'schema': 1, 'start': a.isoformat(), 'end': b.isoformat(), 'saved': datetime.now().isoformat(timespec='seconds'), 'code': pack(code)}
        path = os.path.join(archive_dir(out_dir), '%s_%s.json' % (a.isoformat(), b.isoformat()))
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump(doc, fh, ensure_ascii=False)
        os.replace(tmp, path)
        written.append({'start': a, 'end': b, 'tokens': sum(d.get('t', 0) for d in code['days'].values()), 'sessions': code['sessions'], 'prompts': code['prompts']})
    return written, write_months(out_dir, {w['start'].strftime('%Y-%m') for w in written})
