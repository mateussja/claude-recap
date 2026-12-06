"""Turns raw.json plus config.json into the dataset behind the cards, and writes the page."""
import collections
import json
import os
import re
from datetime import date, timedelta

from . import LINK, __version__
from . import words as W

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOCALES = os.path.join(ROOT, 'assets', 'locales')

DEFAULT_CONFIG = {
    'name': '',                         # first name or handle printed on the cards
    'lang': 'auto',                     # any language code: 'pt-BR', 'en', 'es', 'fr', ... or 'auto'
    'project_names': 'projects_card',   # 'projects_card': real names only on the Projects card
                                        # 'all_cards': also on records, pull requests and summary
                                        # 'anonymous': every project shows as "Project A", "Project B", ...
    'anonymous_projects': [],           # these projects show as "Project A", ... wherever they appear
    'hide_projects': [],                # these projects appear nowhere, not even as a letter
    'rename_projects': {},              # {"folder-name": "Name on the card"}; equal targets are merged
    'words': [],                        # words for the "most frequent" list; empty means automatic
    'paid': None,                       # {"amount": 1200, "currency": "US$", "note": "12 invoices"}
    'skip_cards': [],                   # card ids to leave out
    'timeline': True,                   # false: totals only. No chart along the calendar, no months card, no note on the period a source covers
    'extra_dirs': [],                   # other folders with Claude Code transcripts (.jsonl)
    'export_paths': [],                 # claude.ai export zips, folders or manifest
    'github': True,                     # False skips the pull request lookup
    'reel': {},                         # options of the video, see references/reel.md
}
NAME_POLICIES = ('projects_card', 'all_cards', 'anonymous')

# Names produced by collect.project_name for places that are not projects.
HIDDEN_PROJECTS = {'~', 'tmp', 'Cowork', '?'}

# The story, in order. Extras are single-number posters and alternate versions: same folder, after the story.
BOOK_PAGES, BOOK_WORDS = 300, 80000   # a 300-page book at about 270 words per page
LATE_HISTORY_DAYS = 14           # Claude Code history starting later than this after the period earns a note in the build summary
CARD_ORDER = ['cover', 'tokens', 'conversations', 'prompts', 'projects', 'calendar', 'clock', 'hours', 'models', 'tools',
              'prs', 'months', 'peak', 'records', 'words', 'scale', 'value', 'numbers', 'summary']
EXTRA_ORDER = ['poster-tokens', 'poster-prompts', 'poster-hours', 'poster-prs', 'poster-days', 'poster-streak', 'poster-words', 'projects-anon']
CARD_FILE = {'clock': 'time-of-day', 'hours': 'active-hours', 'prs': 'pull-requests', 'peak': 'peak-day', 'value': 'api-value',
             'numbers': 'more-numbers', 'projects-anon': 'projects-no-names'}
# Cards that can print a project or repository name, for the review.
CARDS_WITH_NAMES = {'projects_card': ['projects'], 'all_cards': ['projects', 'prs', 'records', 'summary'], 'anonymous': []}


def load_config(out_dir):
    path = os.path.join(out_dir, 'config.json')
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    try:
        with open(path, encoding='utf-8') as fh:
            user = json.load(fh)
        if isinstance(user, dict):
            cfg.update({k: v for k, v in user.items() if k in DEFAULT_CONFIG})
    except (OSError, ValueError):
        pass
    if cfg.get('project_names') not in NAME_POLICIES:
        cfg['project_names'] = 'projects_card'
    return cfg


def save_config(out_dir, cfg):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'config.json'), 'w', encoding='utf-8') as fh:
        json.dump({k: cfg.get(k, v) for k, v in DEFAULT_CONFIG.items()}, fh, ensure_ascii=False, indent=2)
        fh.write('\n')


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load_strings(lang, out_dir=None):
    """(strings, source). English first, then the shipped file for the language, then <out>/locale.json written by the agent."""
    def read(path):
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    strings = read(os.path.join(LOCALES, 'en.json'))
    source = 'en'
    shipped = sorted(f[:-5] for f in os.listdir(LOCALES) if f.endswith('.json'))
    low = (lang or 'en').lower()
    pick = next((s for s in shipped if s.lower() == low), None) or next((s for s in shipped if s.lower().split('-')[0] == low.split('-')[0]), None)
    if pick and pick != 'en':
        _merge(strings, read(os.path.join(LOCALES, pick + '.json')))
        source = pick
    elif not pick:
        source = 'en (no built-in translation for %s)' % lang
    if out_dir:
        try:
            custom = read(os.path.join(out_dir, 'locale.json'))
            if isinstance(custom, dict):
                _merge(strings, {k: v for k, v in custom.items() if k != 'reel'})
                source = 'locale.json over ' + source.split(' ')[0]
        except (OSError, ValueError):
            pass
    strings.pop('_about', None)
    return strings, source


def model_display(mid):
    """('Opus 4.5', 'opus', '4.5') from a model id in any of the id styles Claude Code logs."""
    m = (mid or '').lower()
    m = re.sub(r'^.*anthropic\.', '', m)                 # Bedrock prefix
    m = re.sub(r'[-@]20\d{6}.*$', '', m)                 # date suffix
    m = re.sub(r'(-v\d+(:\d+)?|\[.*\])$', '', m)         # Bedrock version, context-window tag
    parts = [p for p in re.split(r'[-_.@]', m) if p]
    fam = next((p for p in parts if p in ('opus', 'sonnet', 'haiku', 'fable', 'mythos')), None)
    if not fam:
        return (mid or '?'), 'other', ''
    i = parts.index(fam)
    after = []
    for p in parts[i + 1:]:
        if re.fullmatch(r'\d{1,2}', p):
            after.append(p)
        else:
            break
    before = [p for p in parts[:i] if re.fullmatch(r'\d{1,2}', p)]
    ver = '.'.join(after or before)
    return (fam.capitalize() + (' ' + ver if ver else '')), fam, ver


def load_pricing():
    with open(os.path.join(ROOT, 'assets', 'pricing.json'), encoding='utf-8') as fh:
        return json.load(fh)


def price_for(fam, ver, pricing):
    """(input, output, cache read, exact) in US$ per million tokens, or None when the family is unknown."""
    table = pricing['models'].get(fam)
    if not table:
        return None
    if ver in table:
        return tuple(table[ver]) + (True,)

    def key(v):
        return tuple(int(x) for x in v.split('.'))
    newest = max(table, key=key)
    return tuple(table[newest]) + (False,)


def tool_group(n):
    if n.startswith(('mcp__claude-in-chrome', 'mcp__Claude_Browser', 'mcp__Claude_Code_iOS', 'mcp__playwright', 'mcp__puppeteer')) or 'computer-use' in n:
        return 'browser'
    if n in ('WebFetch', 'WebSearch'):
        return 'web'
    if n in ('Bash', 'PowerShell', 'BashOutput', 'KillShell', 'KillBash') or n.startswith('mcp__terminal'):
        return 'terminal'
    if n in ('Edit', 'MultiEdit', 'NotebookEdit', 'Write'):
        return 'edit'
    if n in ('Read', 'Grep', 'Glob', 'LS', 'NotebookRead'):
        return 'read'
    if n in ('Agent', 'Task', 'Workflow', 'SendMessage'):
        return 'agents'
    if n.startswith(('mcp__ccd_', 'mcp__scheduled')) or n in ('TaskUpdate', 'TaskCreate', 'TaskList', 'TaskGet', 'TodoWrite', 'TodoRead', 'ToolSearch',
                                                              'AskUserQuestion', 'SendUserFile', 'ExitPlanMode', 'EnterPlanMode', 'Skill', 'Artifact', 'ArtifactData'):
        return 'session'
    if n.startswith('mcp__'):
        return 'connectors'
    return 'other'


def pick_lang(cfg, raw, system=None):
    """Language code of the cards: the configured one, else the language of the prompts, else the system language."""
    lang = str(cfg.get('lang') or 'auto').strip()
    if lang and lang.lower() != 'auto':
        return lang
    guess = {'pt': 'pt-BR', 'en': 'en', 'es': 'es'}.get(raw.get('language'))
    return guess or system or 'en'


def _letters(i):
    s = ''
    i += 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def compute(raw, cfg, today=None, strings=None, lang='en'):
    """Builds the full dataset. Raises ValueError when no source has data in the period."""
    today = today or date.today()
    strings = strings or load_strings(lang)[0]
    start, end = date.fromisoformat(raw['period']['start']), date.fromisoformat(raw['period']['end'])
    code, chat, gh = raw.get('code') or {}, raw.get('chat') or {}, raw.get('github') or {}
    LD, CD, GD = code.get('days') or {}, chat.get('days') or {}, gh.get('days') or {}
    seen = [d for d, r in LD.items() if r.get('t') or r.get('p') or r.get('s')] + list(CD) + list(GD)
    seen = [d for d in seen if start.isoformat() <= d <= end.isoformat()]
    if not seen:
        raise ValueError('No Claude activity found between %s and %s.' % (start, end))
    first, last = date.fromisoformat(min(seen)), end

    days = []
    d = first
    while d <= last:
        k = d.isoformat()
        l, c, g = LD.get(k, {}), CD.get(k, {}), GD.get(k, {})
        row = {'date': k, 'tokens': l.get('t', 0), 'out': l.get('o', 0), 'code_prompts': l.get('p', 0), 'sessions': l.get('s', 0),
               'hours': l.get('h', 0), 'chat_prompts': c.get('p', 0), 'chat_convs': c.get('c', 0), 'design_prompts': c.get('d', 0),
               'prs_opened': g.get('o', 0), 'prs_merged': g.get('m', 0)}
        row['prompts'] = row['code_prompts'] + row['chat_prompts'] + row['design_prompts']
        row['convs'] = row['sessions'] + row['chat_convs']
        row['activity'] = row['prompts'] + row['prs_opened']
        row['active'] = bool(row['activity'] or row['tokens'] or row['convs'])
        days.append(row)
        d += timedelta(days=1)

    active_days = sum(1 for r in days if r['active'])
    best = run = 0
    best_end = days[0]['date']
    for r in days:
        run = run + 1 if r['active'] else 0
        if run > best:
            best, best_end = run, r['date']
    tail = days[:-1] if (not days[-1]['active'] and last == today and len(days) > 1) else days
    cur_streak = 0
    for r in reversed(tail):
        if not r['active']:
            break
        cur_streak += 1
    best_start = (date.fromisoformat(best_end) - timedelta(days=max(best, 1) - 1)).isoformat()

    # models and list-price value
    pricing = load_pricing()
    agg = {}
    T = collections.Counter()
    unpriced = estimated = 0
    for mid, v in (code.get('models') or {}).items():
        tot = v['input'] + v['output'] + v['cache_read'] + v['cache_write_5m'] + v['cache_write_1h']
        if not tot:
            continue
        name, fam, ver = model_display(mid)
        for k in ('input', 'output', 'cache_read', 'cache_write_5m', 'cache_write_1h'):
            T[k] += v[k]
        a = agg.setdefault(name, {'name': name, 'family': fam, 'tokens': 0, 'output': 0, 'msgs': 0, 'cost_usd': 0.0, 'priced': False})
        a['tokens'] += tot
        a['output'] += v['output']
        a['msgs'] += v['msgs']
        pr = price_for(fam, ver, pricing)
        if pr is None:
            unpriced += tot
            continue
        pi, po, pc, exact = pr
        parts = (v['input'] * pi + v['cache_write_5m'] * pi * 1.25 + v['cache_write_1h'] * pi * 2, v['output'] * po, v['cache_read'] * pc)
        a['cost_usd'] += sum(parts) / 1e6
        a['priced'] = True
        if not exact:
            estimated += tot
        T['cost_in'] += parts[0] / 1e6
        T['cost_out'] += parts[1] / 1e6
        T['cost_read'] += parts[2] / 1e6
    models = sorted(agg.values(), key=lambda m: -m['tokens'])
    for m in models:
        m['cost_usd'] = round(m['cost_usd'], 2)
    fam_tok = collections.Counter()
    for m in models:
        fam_tok[m['family']] += m['tokens']
    cost = sum(m['cost_usd'] for m in models)
    tokens_local = T['input'] + T['output'] + T['cache_read'] + T['cache_write_5m'] + T['cache_write_1h']
    tokens_total = sum(r['tokens'] for r in days)
    cache_base = T['cache_read'] + T['input'] + T['cache_write_5m'] + T['cache_write_1h']

    # projects: hide, rename and merge, then decide which ones show a real name
    policy = cfg.get('project_names') if cfg.get('project_names') in NAME_POLICIES else 'projects_card'
    hide = HIDDEN_PROJECTS | set(cfg.get('hide_projects') or [])
    rename = cfg.get('rename_projects') or {}
    anon_cfg = set(cfg.get('anonymous_projects') or [])
    merged = {}
    weeks = sorted({w for p in (code.get('projects') or []) for w in p.get('weeks', {})})
    all_projects = []
    for p in (code.get('projects') or []):
        name = rename.get(p['name'], p['name'])
        hidden = p['name'] in hide or name in hide
        all_projects.append({'folder': p['name'], 'shown_as': name, 'tokens': p['tokens'], 'sessions': p['sessions'], 'hidden': hidden})
        if hidden:
            continue
        m = merged.setdefault(name, {'real': name, 'tokens': 0, 'sessions': 0, 'prompts': 0, 'active_h': 0.0, 'weeks': collections.Counter(),
                                     'anon': policy == 'anonymous'})
        if p['name'] in anon_cfg or name in anon_cfg:
            m['anon'] = True
        for k in ('tokens', 'sessions', 'prompts', 'active_h'):
            m[k] += p.get(k, 0)
        m['weeks'].update(p.get('weeks', {}))
    projects = sorted(merged.values(), key=lambda p: (-p['tokens'], -p['sessions']))
    alias_fmt = strings.get('projectAlias', 'Project {x}')
    display = {}
    for i, p in enumerate(projects):
        p['alias'] = alias_fmt.replace('{x}', _letters(i))
        p['name'] = p['alias'] if p['anon'] else p['real']
        display[p['real']] = p
        p['spark'] = [p['weeks'].get(w, 0) for w in weeks]
        p['active_h'] = round(p['active_h'], 1)
        del p['weeks']
    for row in all_projects:
        p = display.get(row['shown_as'])
        row['on_cards_as'] = None if row['hidden'] or not p else p['name']

    # tools
    traw = dict((n or '?', c) for n, c in (code.get('tools') or []))
    tg = collections.Counter()
    for n, c in traw.items():
        tg[tool_group(n)] += c
    tools = [{'key': k, 'count': v} for k, v in tg.most_common()]
    tool_calls = sum(traw.values())

    # hours of the day
    hw = [[0] * 24 for _ in range(7)]
    for src in (code.get('hourweek'), chat.get('hourweek')):
        if src:
            for a in range(7):
                for b in range(24):
                    hw[a][b] += src[a][b]
    hour = [sum(hw[a][h] for a in range(7)) for h in range(24)]
    wd = [sum(hw[a]) for a in range(7)]
    tot_p = sum(hour)

    def pct(n):
        return round(n / tot_p * 100) if tot_p else 0

    # months
    MM = collections.OrderedDict()
    for r in days:
        m = MM.setdefault(r['date'][:7], {'month': r['date'][:7], 'tokens': 0, 'prompts': 0, 'convs': 0, 'prs_opened': 0, 'active_days': 0})
        for k in ('tokens', 'prompts', 'convs', 'prs_opened'):
            m[k] += r[k]
        m['active_days'] += 1 if r['active'] else 0

    # words
    counts = dict((w, c) for w, c in (raw.get('word_counts') or []))
    picked = [str(w).lower() for w in (cfg.get('words') or []) if str(w).strip()]
    curated = bool(picked)
    if curated:
        wlist = [{'word': w, 'count': counts.get(w, 0)} for w in picked if counts.get(w, 0) > 0]
    else:
        wlist = [{'word': w, 'count': c} for w, c in W.candidates(collections.Counter(counts), 9)]
    wlist.sort(key=lambda x: -x['count'])

    def rec(key):
        return max(days, key=lambda r: r[key])

    rt, rp, rpr, rh, rc = rec('tokens'), rec('prompts'), rec('prs_opened'), rec('hours'), rec('convs')
    rm = max(MM.values(), key=lambda m: m['prompts'])
    ts = (code.get('top_sessions') or [{}])[0]
    ts_p = display.get(rename.get(ts.get('project'), ts.get('project')))
    code_days = [r['date'] for r in days if r['tokens'] or r['code_prompts'] or r['sessions']]
    token_days = [r['date'] for r in days if r['tokens']]
    chat_days = [r['date'] for r in days if r['chat_prompts'] or r['chat_convs'] or r['design_prompts']]
    pr_days = [r['date'] for r in days if r['prs_opened']]
    sessions_code = sum(r['sessions'] for r in days)
    prompts_code = sum(r['code_prompts'] for r in days)
    prompts_total = sum(r['prompts'] for r in days)
    hours_active = sum(r['hours'] for r in days)
    words_user = code.get('words_user', 0) + chat.get('words_user', 0)
    words_claude = code.get('words_claude', 0) + chat.get('words_claude', 0)
    prs_total = gh.get('total', 0)
    top_fam = fam_tok.most_common(1)[0] if fam_tok else ('', 0)
    single_year = first.year == last.year
    paid = cfg.get('paid') if isinstance(cfg.get('paid'), dict) and cfg['paid'].get('amount') else None
    by = 'tokens' if tokens_total else 'prompts'
    pk = rec(by)
    month_total = sum(m[by] for m in MM.values())
    tm = max(MM.values(), key=lambda m: m[by])

    K = {
        'first': first.isoformat(), 'last': last.isoformat(), 'span_days': len(days), 'active_days': active_days,
        'code_first': code_days[0] if code_days else None, 'tokens_first': token_days[0] if token_days else None,
        'chat_first': chat_days[0] if chat_days else None, 'prs_first': pr_days[0] if pr_days else None,
        'tokens_total': tokens_total, 'tokens_output': sum(r['out'] for r in days), 'tokens_cache_read': T['cache_read'],
        'cache_hit_pct': round(T['cache_read'] / cache_base * 100, 1) if cache_base else 0,
        'cost_usd': round(cost), 'cost_in': round(T['cost_in']), 'cost_out': round(T['cost_out']), 'cost_read': round(T['cost_read']),
        'unpriced_tokens': unpriced, 'estimated_price_tokens': estimated, 'pricing_as_of': pricing.get('as_of'),
        'conversations': sessions_code + chat.get('convs', 0) + chat.get('design_chats', 0), 'sessions_code': sessions_code,
        'chat_convs': chat.get('convs', 0), 'design_chats': chat.get('design_chats', 0),
        'prompts': prompts_total, 'prompts_code': prompts_code, 'prompts_chat': chat.get('prompts', 0), 'prompts_design': chat.get('design_prompts', 0),
        'prompts_auto': code.get('auto_prompts', 0),
        'words_user': words_user, 'words_claude': words_claude, 'words_per_prompt': round(words_user / prompts_total) if prompts_total else 0,
        'longest_prompt_words': max(code.get('longest_prompt_words', 0), chat.get('longest_prompt_words', 0)),
        'images_sent': code.get('images_sent', 0), 'files_sent_chat': chat.get('files_sent', 0),
        'prs_total': prs_total, 'prs_merged': gh.get('merged', 0), 'prs_open': gh.get('open', 0), 'prs_with_claude': gh.get('with_claude', 0),
        'merge_rate_pct': round(gh.get('merged', 0) / prs_total * 100) if prs_total else 0,
        'prs_additions': gh.get('additions', 0), 'prs_deletions': gh.get('deletions', 0), 'repos': len(gh.get('repos') or []),
        'hours_active': round(hours_active), 'hours_clock': round(code.get('clock_hours', 0)), 'hours_days_equiv': round(hours_active / 24, 1),
        'max_concurrent': code.get('max_concurrent', 0), 'max_concurrent_at': code.get('max_concurrent_at'),
        'tool_calls': tool_calls, 'files_edited': code.get('files_edited', 0), 'assistant_msgs': code.get('assistant_msgs', 0),
        'subagents': traw.get('Agent', 0) + traw.get('Task', 0), 'web_searches': traw.get('WebSearch', 0),
        'models_used': len(models), 'top_model': models[0]['name'] if models else None,
        'top_family': top_fam[0], 'top_family_pct': round(top_fam[1] / sum(fam_tok.values()) * 100, 1) if fam_tok else 0,
        'streak_best': best, 'streak_best_start': best_start, 'streak_best_end': best_end, 'streak_current': cur_streak,
        'record_tokens': rt['tokens'], 'record_tokens_day': rt['date'], 'record_prompts': rp['prompts'], 'record_prompts_day': rp['date'],
        'record_prs': rpr['prs_opened'], 'record_prs_day': rpr['date'], 'record_hours': rh['hours'], 'record_hours_day': rh['date'],
        'record_convs': rc['convs'], 'record_convs_day': rc['date'], 'record_month_prompts': rm['prompts'], 'record_month': rm['month'],
        'longest_session_h': ts.get('active_h', 0), 'longest_session_day': ts.get('date'),
        'longest_session_project': ts_p['name'] if (ts_p and policy == 'all_cards' and not ts_p['anon']) else None,
        'peak_hour': hour.index(max(hour)) if tot_p else 0, 'peak_weekday': wd.index(max(wd)) if tot_p else 0,
        'pct_morning': pct(sum(hour[6:12])), 'pct_afternoon': pct(sum(hour[12:18])), 'pct_evening': pct(sum(hour[18:24])), 'pct_night': pct(sum(hour[0:6])),
        'weekend_pct': pct(wd[5] + wd[6]), 'prompts_with_hour': tot_p,
        'projects_count': len(projects), 'top_project_pct': round(projects[0]['tokens'] / tokens_local * 100) if projects and tokens_local else 0,
        'words_curated': curated, 'paid': paid, 'ledger_days': (code.get('ledger_kept') or {}).get('days', 0),
        'history_prompts': code.get('history_prompts', 0),
        'peak_day': {'by': by, 'date': pk['date'], 'weekday': date.fromisoformat(pk['date']).weekday(), 'tokens': pk['tokens'], 'prompts': pk['prompts'],
                     'convs': pk['convs'], 'hours': pk['hours'], 'prs': pk['prs_opened']},
        'top_month': {'by': by, 'month': tm['month'], 'value': tm[by], 'pct': round(tm[by] / month_total * 100) if month_total else 0},
        'books': round(words_claude / BOOK_WORDS, 1), 'book_pages': BOOK_PAGES, 'tokens_per_active_day': round(tokens_total / active_days) if active_days else 0,
        'prompts_per_active_day': round(prompts_total / active_days, 1) if active_days else 0,
        'actions_per_hour': round(tool_calls / hours_active) if hours_active >= 1 else 0,
        'words_ratio': round(words_claude / words_user, 1) if words_user else 0,
    }

    n_records = sum(1 for ok in (K['longest_session_h'] >= 0.1, best >= 2, K['record_tokens'] > 0, K['record_prs'] > 0,
                                 K['record_prompts'] > 0, K['max_concurrent'] >= 2, K['longest_prompt_words'] > 0,
                                 K['record_convs'] >= 2, K['record_month_prompts'] > 0 and len(MM) >= 2) if ok)
    n_scale = sum(1 for ok in (K['books'] >= 1, K['hours_days_equiv'] >= 1, K['tokens_per_active_day'] > 0, K['actions_per_hour'] > 0,
                               K['prompts_per_active_day'] >= 1, K['words_ratio'] >= 1.5) if ok)
    n_numbers = sum(1 for ok in (True, words_user > 0, words_claude > 0, tool_calls > 0, K['files_edited'] > 0, K['prs_additions'] > 0,
                                 len(models) > 0, K['max_concurrent'] >= 2, prs_total > 0, K['cache_hit_pct'] > 0) if ok)
    named = [p for p in projects if p['tokens']]
    why = {}

    def want(cid, ok, reason):
        if not ok:
            why[cid] = reason
        return ok

    gh_off = 'left out because GitHub is turned off ("github": false in config.json)' if not cfg.get('github', True) else 'needs GitHub pull requests (gh CLI signed in)'
    checks = {
        'cover': True,
        'tokens': want('tokens', len(token_days) >= 2, 'needs Claude Code transcripts with at least 2 days of tokens'),
        'conversations': want('conversations', K['conversations'] > 0, 'no conversations found'),
        'prompts': want('prompts', prompts_total >= 10, 'needs at least 10 prompts'),
        'projects': want('projects', len(named) >= 2, 'needs at least 2 visible Claude Code projects'),
        'calendar': True,
        'clock': want('clock', tot_p >= 10, 'needs at least 10 prompts with a time'),
        'hours': want('hours', hours_active >= 1, 'needs at least 1 active hour in Claude Code'),
        'models': want('models', bool(models), 'needs Claude Code transcripts'),
        'tools': want('tools', tool_calls >= 50, 'needs at least 50 tool calls'),
        'prs': want('prs', prs_total >= 2, gh_off),
        'months': want('months', len(MM) >= 3 and tm[by] > 0, 'needs at least 3 months of data'),
        'peak': want('peak', len(days) >= 7 and pk[by] > 0, 'needs at least a week of data'),
        'records': want('records', n_records >= 3, 'not enough records'),
        'words': want('words', words_user > 0 and words_claude > 0, 'no words counted'),
        'scale': want('scale', n_scale >= 3, 'not enough totals to compare'),
        'value': want('value', cost >= 1, 'needs priced Claude Code tokens'),
        'numbers': want('numbers', n_numbers >= 6, 'not enough numbers beyond the summary'),
        'summary': True,
        'poster-tokens': tokens_total > 0, 'poster-prompts': prompts_total >= 10, 'poster-hours': hours_active >= 1, 'poster-prs': prs_total >= 2,
        'poster-days': True, 'poster-streak': best >= 3, 'poster-words': words_claude >= 1000,
        'projects-anon': len(named) >= 2 and any(not p['anon'] for p in named[:6]),
    }
    skip = set(cfg.get('skip_cards') or [])
    for cid in skip & set(CARD_ORDER + EXTRA_ORDER):
        why[cid] = 'left out by skip_cards in config.json'
    # Charts along the calendar are the person's choice. When Claude Code history starts well after the period does,
    # the early months look thin next to the later ones; the build says so and "timeline": false swaps those charts for totals.
    code_start = K.get('tokens_first') or K.get('code_first')
    late_days = (date.fromisoformat(code_start) - first).days if code_start else 0
    timeline = cfg.get('timeline') not in (False, 'off')
    if not timeline and checks['months'] and 'months' not in skip:
        why['months'] = 'calendar charts are off ("timeline": false in config.json)'
        skip = skip | {'months'}
    cards = [c for c in CARD_ORDER if checks[c] and c not in skip]
    extras = [c for c in EXTRA_ORDER if checks[c] and c not in skip]
    if 'projects' not in cards and 'projects-anon' in extras:
        extras.remove('projects-anon')

    label = str(first.year) if single_year else '%d–%s' % (first.year, str(last.year)[2:])
    repos = []
    if policy == 'all_cards':
        for r in (gh.get('repos') or []):
            name = rename.get(r['repo'], r['repo'])
            p = display.get(name)
            if r['repo'] in hide or name in hide or (p and p['anon']) or r['repo'] in anon_cfg:
                continue
            repos.append({'repo': name, 'prs': r['prs']})
    return {
        'meta': {'lang': lang, 'name': str(cfg.get('name') or '').strip(), 'label': label, 'single_year': single_year, 'names': policy, 'timeline': timeline,
                 'history_late_days': late_days,
                 'link': LINK, 'version': __version__, 'generated': raw.get('generated'), 'utc_offset_min': raw.get('utc_offset_min')},
        'cards': cards, 'extras': extras, 'skipped': why, 'k': K, 'days': days, 'months': list(MM.values()), 'models': models,
        'families': [{'family': k, 'tokens': v} for k, v in fam_tok.most_common()],
        'projects': projects[:12], 'all_projects': all_projects, 'weeks': weeks, 'tools': tools,
        'tools_top': [{'tool': k, 'count': v} for k, v in sorted(traw.items(), key=lambda kv: -kv[1])[:12]],
        'hours': hour, 'weekdays': wd, 'hourweek': hw, 'words': wlist[:9], 'repos': repos[:8],
        'repos_all': gh.get('repos') or [], 'warnings': list(raw.get('warnings') or []),
    }


def slim(data):
    """Only what the page draws. This is the part that ends up inside index.html: a real name is there only when a card prints it."""
    return {
        'meta': data['meta'], 'cards': data['cards'], 'extras': data['extras'], 'k': data['k'],
        'days': [{k: r[k] for k in ('date', 'tokens', 'hours', 'prompts', 'activity', 'prs_opened', 'active')} for r in data['days']],
        'months': [{k: m[k] for k in ('month', 'prompts', 'tokens', 'convs')} for m in data['months']],
        'models': [{k: m[k] for k in ('name', 'family', 'tokens', 'cost_usd')} for m in data['models']],
        'projects': [{k: p[k] for k in ('name', 'alias', 'anon', 'tokens', 'sessions', 'prompts', 'active_h')} for p in data['projects'][:6]],
        'tools': data['tools'], 'hours': data['hours'], 'weekdays': data['weekdays'], 'words': data['words'], 'repos': data['repos'],
    }


def card_files(data):
    ids = data['cards'] + data['extras']
    return ['%02d-%s.png' % (i + 1, CARD_FILE.get(c, c)) for i, c in enumerate(ids)]


def write_page(out_dir, data, strings):
    with open(os.path.join(ROOT, 'assets', 'template.html'), encoding='utf-8') as fh:
        tpl = fh.read()
    title = strings.get('eyebrow', '{label}').replace('{label}', data['meta']['label']) + ' · Claude'
    page = dict(slim(data), files=card_files(data), t=strings, reel=os.path.isfile(os.path.join(out_dir, 'site', 'reel.html')))
    blob = json.dumps(page, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    html = tpl.replace('/*__DATA__*/null', blob).replace('__LANG__', data['meta']['lang']).replace('__TITLE__', title.replace('<', ''))
    site = os.path.join(out_dir, 'site')
    os.makedirs(os.path.join(site, 'cards'), exist_ok=True)
    path = os.path.join(site, 'index.html')
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(html)
    with open(os.path.join(out_dir, 'data', 'data.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False)
    return path


def review(data, raw, strings_source):
    """What a person should look at before sharing: names that will be printed and what was left out."""
    k = data['k']
    counts = collections.Counter(dict((w, c) for w, c in (raw.get('word_counts') or [])))
    policy = data['meta']['names']
    real = [p['name'] for p in data['projects'][:6] if not p['anon'] and p['tokens']]
    return {
        'period': {'first': k['first'], 'last': k['last'], 'label': data['meta']['label']},
        'language': data['meta']['lang'], 'language_strings': strings_source, 'name_on_cards': data['meta']['name'],
        'cards': data['cards'], 'extra_cards': data['extras'], 'cards_left_out': data['skipped'],
        'coverage': {'first_day_with_any_claude_code_record': k['code_first'], 'first_day_with_transcripts_and_tokens': k['tokens_first'],
                     'first_day_of_claude_ai_export': k['chat_first'], 'first_pull_request': k['prs_first'],
                     'days_kept_by_ledger': k['ledger_days'], 'prompts_from_cli_history': k['history_prompts']},
        'numbers': {x: k[x] for x in ('tokens_total', 'conversations', 'sessions_code', 'chat_convs', 'design_chats', 'prompts', 'words_user',
                                      'words_claude', 'prs_total', 'prs_merged', 'hours_active', 'active_days', 'span_days', 'streak_best',
                                      'tool_calls', 'models_used', 'cost_usd', 'unpriced_tokens')},
        'project_names_policy': policy,
        'cards_that_print_real_project_names': [c for c in CARDS_WITH_NAMES[policy] if c in data['cards']] if real else [],
        'real_project_names_printed': real,
        'projects_as_printed': [p['name'] for p in data['projects'][:6] if p['tokens']],
        'projects_all': data['all_projects'][:25],
        'repos_printed': [r['repo'] for r in data['repos'][:3]],
        'repos_all': data['repos_all'][:12],
        'words_on_card': data['words'], 'words_curated': k['words_curated'],
        'word_candidates': W.candidates(counts, 80),
        'warnings': data['warnings'],
    }
