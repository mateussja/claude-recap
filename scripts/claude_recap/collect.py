"""Aggregates Claude usage found on this machine into one JSON file of counts.

Sources: Claude Code transcripts, the claude.ai data export and GitHub pull requests.
The output holds numbers, dates, project names, model ids, tool names and single-word counts.
No prompt, answer or file content is written anywhere.
"""
import calendar
import collections
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import date, datetime, timedelta

from . import archive
from . import words as W

GAP_SECONDS = 300          # pauses longer than this do not count as active time
FAMILIES = ('opus', 'sonnet', 'haiku', 'fable', 'mythos')

# Line prefixes of bulky record types that carry nothing this tool needs.
_SKIP = tuple('{"type":%s"%s' % (sp, t) for sp in ('', ' ') for t in ('api-request', 'attachment', 'file-history', 'queue-operation'))
_WANT = ('"type":"user"', '"type":"assistant"', '"type": "user"', '"type": "assistant"')
# User records that are not something the person typed.
_SYS_START = ('<system-reminder', '<command-', '<local-command', '<task-notification', '<bash-', '<user-prompt-submit-hook',
              'Caveat:', '[Request interrupted', 'This session is being continued')
_TAG = re.compile(r'^<(?!pasted_content)[a-z][\w-]*[ >]')
_REMINDER = re.compile(r'<system-reminder>.*?</system-reminder>', re.S)
_TS = re.compile(r'^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(\.\d+)?\s*(Z|[+-]\d\d:?\d\d)?$')
_CLAUDE_PR = re.compile(r'generated with \[?claude|claude\.(?:com|ai)/(?:claude-)?code|co-authored-by:\s*claude', re.I)
_TEMP = ('/tmp/', '/private/tmp/', '/var/folders/', '/appdata/local/temp/')


def parse_ts(s):
    """ISO 8601 text to epoch seconds, or None."""
    if not isinstance(s, str):
        return None
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    except ValueError:
        m = _TS.match(s)                       # Python before 3.11 rejects some fraction lengths
        if not m:
            return None
        ts = calendar.timegm(tuple(int(x) for x in m.groups()[:6]) + (0, 0, 0)) + float(m.group(7) or 0)
        tz = m.group(8)
        if tz and tz != 'Z':
            off = int(tz[1:3]) * 3600 + int(tz[-2:]) * 60
            ts -= off if tz[0] == '+' else -off
        return ts


def local(ts):
    return datetime.fromtimestamp(ts)


def day_of(ts):
    return local(ts).strftime('%Y-%m-%d')


def family(model):
    m = (model or '').lower()
    for k in FAMILIES:
        if k in m:
            return k
    return 'other'


def project_name(cwd, home):
    """Readable project name from a working directory: its last folder, with worktrees folded into their repo."""
    p = cwd.replace('\\', '/').rstrip('/')
    low = p.lower()
    for mark in ('/.claude/worktrees/', '/.claude-worktrees/', '/.worktrees/'):
        i = low.find(mark)
        if i > 0:
            p, low = p[:i], low[:i]
            break
    if 'local-agent-mode-sessions' in low:
        return 'Cowork'
    if low == home.replace('\\', '/').rstrip('/').lower():
        return '~'
    if low.startswith('/tmp') or any(m in low + '/' for m in _TEMP):
        return 'tmp'
    return p.rsplit('/', 1)[-1] or '~'


def _hourweek():
    return [[0] * 24 for _ in range(7)]


def scan_code(files, t0, t1, home, progress=None):
    """Reads Claude Code transcripts and returns aggregates for records between t0 and t1 (epoch seconds)."""
    msgs = {}                                   # message id -> [ts, model, usage tuple, session id]
    sess_ts = collections.defaultdict(list)
    sess_proj = {}
    sess_entry = {}
    prompts = []                                # (ts, words, session id)
    seen_prompt, seen_tool, seen_text = set(), set(), set()
    tools = collections.Counter()
    edited = set()
    wordc = collections.Counter()
    versions = set()
    words_claude = images = longest = auto_prompts = 0

    for fi, path in enumerate(files):
        if progress and fi % 100 == 0:
            progress(fi, len(files))
        fallback, no_cwd = None, set()
        try:
            fh = open(path, encoding='utf-8', errors='ignore')
        except OSError:
            continue
        with fh:
            for line in fh:
                if line.startswith(_SKIP) or not any(w in line for w in _WANT):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                t = d.get('type')
                if t not in ('user', 'assistant'):
                    continue
                ts = parse_ts(d.get('timestamp'))
                sid = d.get('sessionId')
                if ts is None or not sid or ts < t0 or ts >= t1:
                    continue
                sess_ts[sid].append(ts)
                if sid not in sess_proj:
                    cwd = d.get('cwd')
                    if isinstance(cwd, str) and cwd:
                        sess_proj[sid] = project_name(cwd, home)
                    else:
                        no_cwd.add(sid)
                        fallback = fallback or os.path.basename(os.path.dirname(path)).rsplit('-', 1)[-1] or '?'
                if d.get('entrypoint') and sid not in sess_entry:
                    sess_entry[sid] = d['entrypoint']
                if d.get('version'):
                    versions.add(str(d['version']))
                m = d.get('message')
                if not isinstance(m, dict):
                    continue
                if t == 'assistant':
                    mid = m.get('id')
                    if not mid:
                        continue
                    u = m.get('usage') or {}
                    cc = u.get('cache_creation') or {}
                    cw = u.get('cache_creation_input_tokens') or 0
                    cw1 = cc.get('ephemeral_1h_input_tokens') or 0
                    cw5 = cc.get('ephemeral_5m_input_tokens') or 0
                    if cw and not (cw1 or cw5):
                        cw5 = cw
                    tup = (u.get('input_tokens') or 0, u.get('output_tokens') or 0, u.get('cache_read_input_tokens') or 0, cw5, cw1)
                    old = msgs.get(mid)
                    # The same message id repeats once per content block; keep the row with the final usage.
                    if old is None or tup[1] >= old[2][1]:
                        msgs[mid] = [ts if old is None else old[0], m.get('model'), tup, sid]
                    for b in (m.get('content') or []):
                        if not isinstance(b, dict):
                            continue
                        bt = b.get('type')
                        if bt == 'tool_use':
                            tid = b.get('id')
                            if tid in seen_tool:
                                continue
                            seen_tool.add(tid)
                            name = b.get('name') or '?'
                            tools[name] += 1
                            inp = b.get('input')
                            if name in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit') and isinstance(inp, dict) and inp.get('file_path'):
                                edited.add(inp['file_path'])
                        elif bt == 'text':
                            tx = b.get('text') or ''
                            k = hash((mid, len(tx), tx[:80]))
                            if k in seen_text:
                                continue
                            seen_text.add(k)
                            words_claude += len(tx.split())
                else:
                    if d.get('isSidechain') or d.get('isMeta') or d.get('isCompactSummary'):
                        continue
                    uid = d.get('uuid')
                    if uid in seen_prompt:
                        continue
                    c = m.get('content')
                    txt, nimg = None, 0
                    if isinstance(c, str):
                        txt = c
                    elif isinstance(c, list):
                        if any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                            continue
                        txt = ' '.join(b.get('text', '') for b in c if isinstance(b, dict) and b.get('type') == 'text')
                        nimg = sum(1 for b in c if isinstance(b, dict) and b.get('type') == 'image')
                    if not txt:
                        continue
                    txt = _REMINDER.sub(' ', txt).strip()
                    if not txt or txt.startswith(_SYS_START):
                        continue
                    if _TAG.match(txt):
                        auto_prompts += 1
                        continue
                    seen_prompt.add(uid)
                    nw = len(txt.split())
                    prompts.append((ts, nw, sid))
                    images += nimg
                    longest = max(longest, nw)
                    if nw <= W.MAX_PROMPT_WORDS:
                        wordc.update(W.tokens(txt))
        for sid in no_cwd:
            sess_proj.setdefault(sid, fallback)
    if progress:
        progress(len(files), len(files))

    model_tok = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    fam_month = collections.defaultdict(collections.Counter)
    day_tok, day_out = collections.Counter(), collections.Counter()
    proj_tok = collections.Counter()
    proj_week = collections.defaultdict(collections.Counter)
    for _mid, (ts, model, tp, sid) in msgs.items():
        if model == '<synthetic>':
            continue
        a = model_tok[model or '?']
        for i in range(5):
            a[i] += tp[i]
        a[5] += 1
        tot = sum(tp)
        dt = local(ts)
        dd = dt.strftime('%Y-%m-%d')
        day_tok[dd] += tot
        day_out[dd] += tp[1]
        fam_month[dd[:7]][family(model)] += tot
        pj = sess_proj.get(sid, '?')
        proj_tok[pj] += tot
        iso = dt.isocalendar()
        proj_week[pj]['%d-W%02d' % (iso[0], iso[1])] += tot

    day_prompts = collections.Counter()
    hourweek = _hourweek()
    proj_prompts = collections.Counter()
    for ts, _nw, sid in prompts:
        dt = local(ts)
        day_prompts[dt.strftime('%Y-%m-%d')] += 1
        hourweek[dt.weekday()][dt.hour] += 1
        proj_prompts[sess_proj.get(sid, '?')] += 1

    day_active, day_sessions = collections.Counter(), collections.Counter()
    proj_active, proj_sessions = collections.Counter(), collections.Counter()
    segs, rows = [], []
    for sid, lst in sess_ts.items():
        lst.sort()
        act, s0, prev = 0.0, lst[0], lst[0]
        for b in lst[1:]:
            g = b - prev
            if g <= GAP_SECONDS:
                act += g
                day_active[day_of(prev)] += g
            else:
                segs.append((s0, prev))
                s0 = b
            prev = b
        segs.append((s0, prev))
        pj = sess_proj.get(sid, '?')
        proj_active[pj] += act
        proj_sessions[pj] += 1
        day_sessions[day_of(lst[0])] += 1
        rows.append({'date': day_of(lst[0]), 'project': pj, 'active_h': round(act / 3600, 2), 'msgs': len(lst)})

    events = []
    for a, b in segs:
        events.append((a, 1))
        events.append((b + 1, -1))
    events.sort()
    cur = peak = 0
    peak_ts = last = None
    union = 0.0
    for tsv, delta in events:
        if cur > 0 and last is not None:
            union += tsv - last
        cur += delta
        if cur > peak:
            peak, peak_ts = cur, tsv
        last = tsv

    names = set(proj_tok) | set(proj_sessions)
    all_days = sorted(set(day_tok) | set(day_prompts) | set(day_sessions))
    return {
        'files': len(files), 'sessions': len(sess_ts), 'prompts': len(prompts), 'auto_prompts': auto_prompts,
        'words_user': sum(p[1] for p in prompts), 'words_claude': words_claude, 'longest_prompt_words': longest,
        'images_sent': images, 'assistant_msgs': len(msgs), 'tool_calls': sum(tools.values()),
        'tools': tools.most_common(), 'files_edited': len(edited),
        'models': {k: {'input': v[0], 'output': v[1], 'cache_read': v[2], 'cache_write_5m': v[3], 'cache_write_1h': v[4], 'msgs': v[5]}
                   for k, v in model_tok.items()},
        'family_month': {k: dict(v) for k, v in fam_month.items()},
        'projects': sorted(({'name': n, 'tokens': proj_tok.get(n, 0), 'sessions': proj_sessions.get(n, 0), 'prompts': proj_prompts.get(n, 0),
                             'active_h': round(proj_active.get(n, 0) / 3600, 1), 'weeks': dict(proj_week.get(n, {}))} for n in names),
                           key=lambda p: (-p['tokens'], -p['sessions'])),
        'hourweek': hourweek, 'active_hours': sum(day_active.values()) / 3600, 'clock_hours': union / 3600,
        'max_concurrent': peak, 'max_concurrent_at': day_of(peak_ts) if peak_ts else None,
        'top_sessions': sorted(rows, key=lambda r: -r['active_h'])[:5],
        'entrypoints': collections.Counter(sess_entry.values()).most_common(),
        'versions': sorted(versions)[:1] + sorted(versions)[-1:] if versions else [],
        'days': {d: {'t': day_tok.get(d, 0), 'o': day_out.get(d, 0), 'p': day_prompts.get(d, 0), 's': day_sessions.get(d, 0),
                     'h': round(day_active.get(d, 0) / 3600, 2)} for d in all_days},
        'first_tokens_day': min(day_tok) if day_tok else None,
        '_words': wordc, '_sessions': set(sess_ts),
        '_edited': {hashlib.sha1(str(p).encode('utf-8', 'replace')).hexdigest()[:12] for p in edited},   # to count distinct files across scans
    }


def add_prompt_history(code, dirs, t0, t1):
    """Fills days that have no transcript with the CLI prompt history (history.jsonl), which outlives transcript cleanup."""
    added = 0
    seen_sessions = set()
    for d in dirs:
        p = os.path.join(d, 'history.jsonl')
        try:
            fh = open(p, encoding='utf-8', errors='ignore')
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    r = json.loads(line)
                    ts = float(r['timestamp']) / 1000.0
                    txt = r.get('display') or ''
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if ts < t0 or ts >= t1 or not txt.strip() or txt.lstrip().startswith('/'):
                    continue
                dt = local(ts)
                dd = dt.strftime('%Y-%m-%d')
                row = code['days'].get(dd)
                if row and row.get('p', 0) > 0 and not row.get('hist'):
                    continue                      # the transcripts already cover this day
                row = code['days'].setdefault(dd, {'t': 0, 'o': 0, 'p': 0, 's': 0, 'h': 0})
                row['hist'] = True
                row['p'] += 1
                nw = len(txt.split())
                code['prompts'] += 1
                code['words_user'] += nw
                code['longest_prompt_words'] = max(code['longest_prompt_words'], nw)
                code['hourweek'][dt.weekday()][dt.hour] += 1
                if nw <= W.MAX_PROMPT_WORDS:
                    code['_words'].update(W.tokens(txt))
                sid = r.get('sessionId')
                if sid and sid not in code['_sessions'] and sid not in seen_sessions:
                    seen_sessions.add(sid)
                    row['s'] += 1
                    code['sessions'] += 1
                added += 1
    for row in code['days'].values():
        row.pop('hist', None)
    code['history_prompts'] = added
    return added


def iter_json_array(fh):
    """Yields the items of a top-level JSON array from a text stream without loading the whole file."""
    dec = json.JSONDecoder()
    buf, pos, started, size = '', 0, False, 1 << 20
    while True:
        while pos < len(buf) and buf[pos] in ' \t\r\n,':
            pos += 1
        if pos >= len(buf):
            buf, pos = fh.read(size), 0
            if not buf:
                return
            continue
        if not started:
            if buf[pos] != '[':
                raise ValueError('expected a JSON array')
            started, pos = True, pos + 1
            continue
        if buf[pos] == ']':
            return
        try:
            obj, end = dec.raw_decode(buf, pos)
        except ValueError:
            more = fh.read(size)
            if not more:
                raise
            buf, pos, size = buf[pos:] + more, 0, min(size * 2, 1 << 26)
            continue
        pos, size = end, 1 << 20
        yield obj


def _text_of(msg):
    tx = msg.get('text')
    if isinstance(tx, str) and tx:
        return tx
    parts = []
    for b in (msg.get('content') or []):
        if isinstance(b, dict) and b.get('type') == 'text' and isinstance(b.get('text'), str):
            parts.append(b['text'])
    return ' '.join(parts)


def scan_export(found, t0, t1, wordc):
    """Reads conversations and Claude Design chats from a claude.ai export. Zips are read in place, nothing is extracted."""
    out = {'convs': 0, 'prompts': 0, 'words_user': 0, 'words_claude': 0, 'files_sent': 0, 'longest_prompt_words': 0,
           'days': {}, 'hourweek': _hourweek(), 'design_chats': 0, 'design_prompts': 0, 'sources': 0}
    days = collections.defaultdict(lambda: {'p': 0, 'c': 0, 'd': 0})
    seen = set()

    def one_conversation(c):
        if not isinstance(c, dict):
            return
        cid = c.get('uuid') or id(c)
        if cid in seen:
            return
        seen.add(cid)
        first = None
        for m in (c.get('chat_messages') or []):
            if not isinstance(m, dict):
                continue
            ts = parse_ts(m.get('created_at')) or parse_ts(c.get('created_at'))
            if ts is None or ts < t0 or ts >= t1:
                continue
            tx = _text_of(m)
            nw = len(tx.split())
            if m.get('sender') == 'human':
                dt = local(ts)
                dd = dt.strftime('%Y-%m-%d')
                first = first or dd
                days[dd]['p'] += 1
                out['hourweek'][dt.weekday()][dt.hour] += 1
                out['prompts'] += 1
                out['words_user'] += nw
                out['longest_prompt_words'] = max(out['longest_prompt_words'], nw)
                out['files_sent'] += len(m.get('attachments') or []) + len(m.get('files') or [])
                if nw <= W.MAX_PROMPT_WORDS:
                    wordc.update(W.tokens(tx))
            else:
                out['words_claude'] += nw
        if first:
            out['convs'] += 1
            days[first]['c'] += 1

    def one_design(name, d):
        key = 'design:' + os.path.basename(name)
        if key in seen or not isinstance(d, dict):
            return
        seen.add(key)
        n = 0
        for m in (d.get('messages') or []):
            if not isinstance(m, dict) or m.get('role') not in ('user', 'human'):
                continue
            ts = parse_ts(m.get('created_at'))
            if ts is None or ts < t0 or ts >= t1:
                continue
            n += 1
            days[day_of(ts)]['d'] += 1
        if n:
            out['design_chats'] += 1
            out['design_prompts'] += n

    for a in sorted(found.get('archives', []), key=lambda x: -x.get('mtime', 0)):
        try:
            with zipfile.ZipFile(a['path']) as zf:
                for n in zf.namelist():
                    base = os.path.basename(n)
                    if base == 'conversations.json':
                        with zf.open(n) as raw:
                            for c in iter_json_array(io.TextIOWrapper(raw, encoding='utf-8', errors='replace')):
                                one_conversation(c)
                        out['sources'] += 1
                    elif n.startswith('design_chats/') and n.endswith('.json'):
                        with zf.open(n) as raw:
                            one_design(n, json.loads(raw.read().decode('utf-8', 'replace')))
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            out.setdefault('errors', []).append('%s: %s' % (os.path.basename(a['path']), e))
    for f in found.get('folders', []):
        try:
            if f['kind'] == 'conversations':
                with open(f['path'], encoding='utf-8', errors='replace') as fh:
                    for c in iter_json_array(fh):
                        one_conversation(c)
                out['sources'] += 1
            else:
                for n in sorted(os.listdir(f['path'])):
                    if n.endswith('.json'):
                        with open(os.path.join(f['path'], n), encoding='utf-8', errors='replace') as fh:
                            one_design(n, json.load(fh))
        except (OSError, ValueError) as e:
            out.setdefault('errors', []).append('%s: %s' % (os.path.basename(f['path']), e))
    out['days'] = dict(days)
    return out


_PR_QUERY = """query($n:Int!,$after:String){viewer{login pullRequests(first:$n,after:$after,orderBy:{field:CREATED_AT,direction:DESC}){
pageInfo{hasNextPage endCursor} nodes{createdAt mergedAt state additions deletions body repository{nameWithOwner isPrivate}}}}}"""


def fetch_prs(t0):
    """Pull requests the authenticated gh user opened since t0, newest first. Returns (login, nodes) or raises RuntimeError."""
    nodes, after, login, size = [], None, None, 50
    while True:
        cmd = ['gh', 'api', 'graphql', '-f', 'query=' + _PR_QUERY, '-F', 'n=%d' % size]
        if after:
            cmd += ['-f', 'after=' + after]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=90, encoding='utf-8', errors='replace')
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError('gh failed: %s' % e)
        if r.returncode != 0:
            if size > 10:
                size = 10                           # large PR bodies can time out; retry with smaller pages
                continue
            raise RuntimeError((r.stderr or r.stdout or 'gh error').strip()[:300])
        try:
            v = json.loads(r.stdout)['data']['viewer']
        except (ValueError, KeyError, TypeError):
            raise RuntimeError('unexpected answer from gh')
        login = v.get('login')
        page = v['pullRequests']
        batch = page.get('nodes') or []
        nodes += batch
        oldest = parse_ts(batch[-1]['createdAt']) if batch else None
        if not page['pageInfo']['hasNextPage'] or oldest is None or oldest < t0:
            return login, nodes
        after = page['pageInfo']['endCursor']


def scan_prs(nodes, t0, t1, login=None):
    days = collections.defaultdict(lambda: {'o': 0, 'm': 0})
    repos = collections.Counter()
    out = {'login': login, 'total': 0, 'merged': 0, 'open': 0, 'additions': 0, 'deletions': 0, 'with_claude': 0, 'private_repos': 0}
    private = set()
    for p in nodes:
        ts = parse_ts(p.get('createdAt'))
        if ts is None or ts < t0 or ts >= t1:
            continue
        out['total'] += 1
        days[day_of(ts)]['o'] += 1
        tm = parse_ts(p.get('mergedAt'))
        if tm is not None:
            out['merged'] += 1
            if t0 <= tm < t1:
                days[day_of(tm)]['m'] += 1
        elif p.get('state') == 'OPEN':
            out['open'] += 1
        out['additions'] += p.get('additions') or 0
        out['deletions'] += p.get('deletions') or 0
        if _CLAUDE_PR.search(p.get('body') or ''):
            out['with_claude'] += 1
        repo = (p.get('repository') or {})
        name = (repo.get('nameWithOwner') or '?').split('/')[-1]
        repos[name] += 1
        if repo.get('isPrivate'):
            private.add(name)
    out['repos'] = [{'repo': k, 'prs': v, 'private': k in private} for k, v in repos.most_common()]
    out['days'] = dict(days)
    return out


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def merge_ledger(path, days, start, end):
    """Keeps the highest value ever seen for each day, so days whose transcripts were cleaned up stay counted.

    `days` is updated in place. Returns what the ledger added on top of the transcripts found now.
    """
    try:
        with open(path, encoding='utf-8') as fh:
            ledger = json.load(fh).get('days', {})
    except (OSError, ValueError, AttributeError):
        ledger = {}
    kept = {'t': 0, 'p': 0, 's': 0, 'h': 0.0, 'days': 0}
    for d, old in ledger.items():
        if not (start <= d <= end) or not isinstance(old, dict):
            continue
        cur = days.setdefault(d, {'t': 0, 'o': 0, 'p': 0, 's': 0, 'h': 0})
        touched = False
        for k in ('t', 'o', 'p', 's', 'h'):
            if old.get(k, 0) > cur.get(k, 0):
                if k in kept:
                    kept[k] += old[k] - cur.get(k, 0)
                cur[k] = old[k]
                touched = True
        kept['days'] += 1 if touched else 0
    for d, cur in days.items():
        ledger[d] = {k: cur.get(k, 0) for k in ('t', 'o', 'p', 's', 'h')}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump({'note': 'Highest daily totals seen by claude-recap. Keeps history after Claude Code cleans old transcripts.',
                   'days': dict(sorted(ledger.items()))}, fh, ensure_ascii=False)
    kept['h'] = round(kept['h'], 2)
    return kept


def period(year=None, since=None, until=None, today=None):
    """(start date, end date inclusive). Default: the current calendar year, or last year during January."""
    today = today or date.today()
    if since or until:
        s = date.fromisoformat(since) if since else date(2000, 1, 1)
        u = date.fromisoformat(until) if until else today
        return s, min(u, today)
    if year is None:
        year = today.year - 1 if today.month == 1 else today.year
    return date(year, 1, 1), min(date(year, 12, 31), today)


def collect(out_dir, files, claude_dirs, exports, start, end, use_github=True, prs_file=None, log=None):
    """Runs every source and writes <out_dir>/data/raw.json. Returns the raw dict."""
    log = log or (lambda *_a: None)
    t0 = datetime(start.year, start.month, start.day).timestamp()
    t1 = (datetime(end.year, end.month, end.day) + timedelta(days=1)).timestamp()
    warnings = []
    home = os.path.expanduser('~')

    def progress(i, n):
        log('  transcripts: %d / %d files' % (i, n))

    stored = archive.inside(archive.load(out_dir), start, end)
    if stored:
        # Days already stored by `recap.py snapshot` come from the archive; only the remaining day ranges are read from disk.
        oldest = archive.first_record_day(files, parse_ts, day_of)
        parts = [c['code'] for c in stored]
        for a, b in archive.gaps(stored, start, end):
            if oldest is None or b < oldest:
                continue                                          # nothing that old is left on disk
            g0, g1 = datetime(a.year, a.month, a.day).timestamp(), (datetime(b.year, b.month, b.day) + timedelta(days=1)).timestamp()
            recent = [f for f in files if _mtime(f) >= g0]
            parts.append(scan_code(recent, g0, g1, home, progress if recent else None))
        code = archive.merge(parts)
        code['files'] = len(files)
        code['archive'] = {'stretches': len(stored), 'days': sum((c['end'] - c['start']).days + 1 for c in stored),
                           'first': stored[0]['start'].isoformat(), 'last': stored[-1]['end'].isoformat()}
        log('  archive: %d days from %s to %s come from stored snapshots' % (code['archive']['days'], code['archive']['first'], code['archive']['last']))
    else:
        code = scan_code(files, t0, t1, home, progress if files else None)
    add_prompt_history(code, claude_dirs, t0, t1)
    wordc = code.pop('_words')
    code.pop('_sessions')
    code.pop('_edited', None)

    code['ledger_kept'] = merge_ledger(os.path.join(out_dir, 'data', 'ledger.json'), code['days'], start.isoformat(), end.isoformat())

    chat = None
    if exports and (exports.get('archives') or exports.get('folders')):
        log('  claude.ai export: reading')
        chat = scan_export(exports, t0, t1, wordc)
        for e in chat.pop('errors', []):
            warnings.append('export: ' + e)

    github = None
    if prs_file:
        with open(prs_file, encoding='utf-8') as fh:
            github = scan_prs(json.load(fh), t0, t1, 'fixture')
    elif use_github and shutil.which('gh'):
        try:
            log('  GitHub: reading pull requests with gh')
            login, nodes = fetch_prs(t0)
            github = scan_prs(nodes, t0, t1, login)
        except RuntimeError as e:
            warnings.append('github: ' + str(e))

    raw = {
        'schema': 1, 'generated': datetime.now().isoformat(timespec='seconds'),
        'period': {'start': start.isoformat(), 'end': end.isoformat()},
        'utc_offset_min': int((time.localtime().tm_gmtoff or 0) // 60),
        'code': code if (code['sessions'] or code['days']) else None, 'chat': chat, 'github': github,
        'word_counts': wordc.most_common(4000), 'language': W.guess_language(wordc), 'warnings': warnings,
    }
    os.makedirs(os.path.join(out_dir, 'data'), exist_ok=True)
    with open(os.path.join(out_dir, 'data', 'raw.json'), 'w', encoding='utf-8') as fh:
        json.dump(raw, fh, ensure_ascii=False)
    return raw
