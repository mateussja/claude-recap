"""Builds synthetic Claude data for the tests: transcripts, CLI history, claude.ai exports and pull requests.

Everything is invented. The function returns the totals a correct collector must find.
"""
import json
import os
import random
import zipfile
from datetime import datetime, timedelta, timezone

PT = 'preciso que você deixe isso organizado para a página do painel ficar pronta hoje com todos os detalhes revisados'.split()
EN = 'please make this page polished and ready today with every detail of the dashboard reviewed again'.split()
MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-4-5-20251001', 'claude-opus-4-8']
TOOLS = ['Bash', 'Read', 'Edit', 'Grep', 'WebSearch', 'Agent', 'mcp__github__create_issue', 'TodoWrite']


def iso(dt):
    return datetime.fromtimestamp(dt.timestamp(), timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def make(root, lang='pt', days=120, end=(2026, 12, 6), seed=7, projects=('atlas', 'painel-vendas', 'site', 'api-pagamentos'),
         with_code=True, with_export=True, with_prs=True, legacy_export=False, scale=1, busy=3, code_days=None):
    rnd = random.Random(seed)
    vocab = PT if lang == 'pt' else EN
    last = datetime(*end, 12, 0, 0)
    exp = {'sessions': 0, 'prompts_code': 0, 'tokens': 0, 'tool_calls': 0, 'auto_prompts': 0, 'signature': 0, 'words_user_code': 0,
           'chat_convs': 0, 'prompts_chat': 0, 'design_chats': 0, 'prompts_design': 0, 'prs': 0, 'prs_merged': 0, 'prs_with_claude': 0,
           'code_days': set(), 'chat_days': set(), 'history_prompts': 0}
    sig = 'organizado' if lang == 'pt' else 'polished'
    os.makedirs(root, exist_ok=True)
    cdir = os.path.join(root, 'claude')
    os.makedirs(os.path.join(cdir, 'projects'), exist_ok=True)
    uid = [0]

    def nid(prefix):
        uid[0] += 1
        return '%s-%06d' % (prefix, uid[0])

    def prompt_text():
        n = rnd.randint(4, 14)
        ws = [rnd.choice(vocab) for _ in range(n)]
        return ' '.join(ws)

    if with_code:
        for back in range(code_days or days):         # code_days < days: Claude Code history shorter than the export
            day = last - timedelta(days=back)
            if rnd.random() < 0.22 and back not in (0, 1, 2, 3, 4):
                continue
            for _ in range(rnd.randint(1, busy)):
                proj = rnd.choices(projects, weights=[8, 4, 2, 1, 1, 1, 1, 1][:len(projects)])[0]
                cwd = '/Users/ana/dev/' + proj
                sid = nid('sess')
                slug = cwd.replace('/', '-')
                folder = os.path.join(cdir, 'projects', slug)
                os.makedirs(folder, exist_ok=True)
                t = day.replace(hour=min(21, max(7, int(rnd.gauss(15, 3.2)))), minute=rnd.randint(0, 59), second=0)
                model = rnd.choices(MODELS, weights=[10, 3, 1, 2])[0]
                lines = ['{"type":"api-request","sessionId":"%s","params":{"messages":[{"type":"user","text":"%s"}]}}' % (sid, 'x' * 200)]
                exp['sessions'] += 1
                exp['code_days'].add(day.strftime('%Y-%m-%d'))
                for _turn in range(rnd.randint(2, 6)):
                    txt = prompt_text()
                    exp['prompts_code'] += 1
                    exp['signature'] += txt.split().count(sig)
                    exp['words_user_code'] += len(txt.split())
                    base = {'sessionId': sid, 'cwd': cwd, 'version': '2.1.300', 'entrypoint': 'cli', 'isSidechain': False}
                    lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t), message={'role': 'user', 'content': txt})))
                    t += timedelta(seconds=rnd.randint(10, 60))
                    mid = nid('msg')
                    usage = {'input_tokens': rnd.randint(5, 50), 'output_tokens': rnd.randint(200, 900), 'cache_read_input_tokens': rnd.randint(20000, 90000) * scale,
                             'cache_creation_input_tokens': 3000, 'cache_creation': {'ephemeral_5m_input_tokens': 1000, 'ephemeral_1h_input_tokens': 2000}}
                    partial = dict(usage, output_tokens=3)
                    tool = rnd.choice(TOOLS)
                    tid = nid('tool')
                    # one assistant message arrives as two lines with the same id; the tool block repeats in a third line
                    lines.append(json.dumps(dict(base, type='assistant', uuid=nid('a'), timestamp=iso(t),
                                                 message={'id': mid, 'model': model, 'usage': partial, 'content': [{'type': 'text', 'text': 'fiz o ajuste pedido agora'}]})))
                    blk = {'type': 'tool_use', 'id': tid, 'name': tool, 'input': {'file_path': cwd + '/src/app.py'}}
                    for _rep in range(2):
                        lines.append(json.dumps(dict(base, type='assistant', uuid=nid('a'), timestamp=iso(t), message={'id': mid, 'model': model, 'usage': usage, 'content': [blk]})))
                    exp['tokens'] += sum(usage[k] for k in ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
                    exp['tool_calls'] += 1
                    t += timedelta(seconds=rnd.randint(5, 40))
                    lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t),
                                                 message={'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': tid, 'content': 'ok'}]})))
                    t += timedelta(seconds=rnd.choice([30, 90, 200, 900]))
                # records that must not count as prompts
                lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t), message={'role': 'user', 'content': '<scheduled-task name="daily">run the report</scheduled-task>'})))
                exp['auto_prompts'] += 1
                lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t), message={'role': 'user', 'content': '<task-notification>done</task-notification>'})))
                lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t), isMeta=True, message={'role': 'user', 'content': 'meta text here'})))
                lines.append(json.dumps(dict(base, type='user', uuid=nid('u'), timestamp=iso(t), message={'role': 'user', 'content': '<system-reminder>internal</system-reminder>'})))
                lines.append(json.dumps(dict(base, type='assistant', uuid=nid('a'), timestamp=iso(t), message={'id': nid('msg'), 'model': '<synthetic>', 'usage': {'input_tokens': 0, 'output_tokens': 0}, 'content': []})))
                lines.append('{"type":"attachment","sessionId":"%s","timestamp":"%s"}' % (sid, iso(t)))
                with open(os.path.join(folder, sid + '.jsonl'), 'w', encoding='utf-8') as fh:
                    fh.write('\n'.join(lines) + '\n')
        # one session from the year before: outside the period
        folder = os.path.join(cdir, 'projects', '-Users-ana-dev-antigo')
        os.makedirs(folder, exist_ok=True)
        old = datetime(end[0] - 1, 6, 1, 10, 0, 0)
        with open(os.path.join(folder, 'old.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'type': 'user', 'sessionId': 'old', 'cwd': '/Users/ana/dev/antigo', 'uuid': 'old-u', 'timestamp': iso(old),
                                 'message': {'role': 'user', 'content': 'texto antigo fora do período'}}) + '\n')
        # CLI prompt history: two prompts on a day with no transcript, one slash command, one on a covered day
        gap = datetime(end[0], 1, 3, 15, 0, 0)
        hist = [{'display': 'primeiro pedido do ano', 'timestamp': int(gap.timestamp() * 1000), 'project': '/Users/ana/dev/atlas', 'sessionId': 'hist-1'},
                {'display': 'segundo pedido do ano', 'timestamp': int(gap.timestamp() * 1000) + 60000, 'project': '/Users/ana/dev/atlas', 'sessionId': 'hist-1'},
                {'display': '/clear', 'timestamp': int(gap.timestamp() * 1000) + 90000, 'project': '/Users/ana/dev/atlas', 'sessionId': 'hist-1'},
                {'display': 'já coberto pelo transcript', 'timestamp': int(last.timestamp() * 1000), 'project': '/Users/ana/dev/atlas', 'sessionId': 'hist-2'}]
        with open(os.path.join(cdir, 'history.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(json.dumps(h) for h in hist) + '\n')
        exp['history_prompts'] = 2

    if with_export:
        convs = []
        for i in range(40):
            day = last - timedelta(days=rnd.randint(0, days + 90))
            if day.year != end[0]:
                continue
            t = day.replace(hour=rnd.randint(8, 22), minute=rnd.randint(0, 59))
            msgs = []
            for _ in range(rnd.randint(1, 5)):
                txt = prompt_text()
                msgs.append({'uuid': nid('m'), 'sender': 'human', 'text': txt, 'created_at': iso(t), 'attachments': [], 'files': []})
                exp['prompts_chat'] += 1
                exp['signature'] += txt.split().count(sig)
                t += timedelta(seconds=40)
                msgs.append({'uuid': nid('m'), 'sender': 'assistant', 'text': '', 'content': [{'type': 'text', 'text': 'aqui está a resposta completa'}], 'created_at': iso(t)})
                t += timedelta(seconds=120)
            convs.append({'uuid': nid('conv'), 'name': 'conversa %d' % i, 'created_at': msgs[0]['created_at'], 'chat_messages': msgs})
            exp['chat_convs'] += 1
            exp['chat_days'].add(day.strftime('%Y-%m-%d'))
        convs.append({'uuid': nid('conv'), 'name': 'vazia', 'created_at': iso(last), 'chat_messages': []})
        edir = os.path.join(root, 'export')
        os.makedirs(edir, exist_ok=True)
        design = {'uuid': 'd1', 'messages': [{'role': 'user', 'created_at': iso(last - timedelta(days=3))}, {'role': 'assistant', 'created_at': iso(last - timedelta(days=3))},
                                             {'role': 'user', 'created_at': iso(last - timedelta(days=2))}]}
        if legacy_export:
            with zipfile.ZipFile(os.path.join(edir, 'data-2026-12-06-10-00-00-batch-0000.zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr('conversations.json', json.dumps(convs))
                zf.writestr('users.json', '[]')
                zf.writestr('projects.json', '[]')
        else:
            with zipfile.ZipFile(os.path.join(edir, 'conversations-000.zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr('conversations.json', json.dumps(convs))
            # a second copy of the same download must not double the numbers
            with zipfile.ZipFile(os.path.join(edir, 'conversations-000 (1).zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr('conversations.json', json.dumps(convs[:10]))
            with zipfile.ZipFile(os.path.join(edir, 'design_chats-000.zip'), 'w', zipfile.ZIP_DEFLATED) as zf:
                zf.writestr('design_chats/d1.json', json.dumps(design))
            exp['design_chats'], exp['prompts_design'] = 1, 2
            manifest = {'version': '1.0', 'created_at': iso(datetime.now()), 'total_files': 3, 'data_files': [
                {'category': c, 'part': 0, 'filename': c + '-000.zip', 'export_url': 'https://claude.ai/export/org/download/' + c}
                for c in ('conversations', 'design_chats', 'voice_sessions')]}
            with open(os.path.join(edir, 'manifest-test.json'), 'w', encoding='utf-8') as fh:
                json.dump(manifest, fh)

    if with_prs:
        nodes = []
        for i in range(60):
            day = last - timedelta(days=rnd.randint(0, days))
            merged = rnd.random() < 0.8
            claude = rnd.random() < 0.5
            nodes.append({'createdAt': iso(day.replace(hour=11)), 'mergedAt': iso(day.replace(hour=15)) if merged else None, 'state': 'MERGED' if merged else rnd.choice(['OPEN', 'CLOSED']),
                          'additions': rnd.randint(5, 900), 'deletions': rnd.randint(0, 200), 'body': 'Fix.\n\nGenerated with [Claude Code](https://claude.com/claude-code)' if claude else 'Fix.',
                          'repository': {'nameWithOwner': 'ana/' + rnd.choice(projects), 'isPrivate': i % 2 == 0}})
            exp['prs'] += 1
            exp['prs_merged'] += 1 if merged else 0
            exp['prs_with_claude'] += 1 if claude else 0
        nodes.append({'createdAt': iso(datetime(end[0] - 1, 5, 5, 10)), 'mergedAt': None, 'state': 'CLOSED', 'additions': 1, 'deletions': 1, 'body': '', 'repository': {'nameWithOwner': 'ana/antigo', 'isPrivate': False}})
        with open(os.path.join(root, 'prs.json'), 'w', encoding='utf-8') as fh:
            json.dump(nodes, fh)

    exp['code_days'] = sorted(exp['code_days'])
    exp['chat_days'] = sorted(exp['chat_days'])
    return exp
