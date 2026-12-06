"""End-to-end and unit tests. Standard library only: `python3 -m unittest discover -s tests -v`.

Every scenario runs the real command line on synthetic data built by make_fixtures.py.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

import make_fixtures  # noqa: E402
from claude_recap import build, collect, discover, render  # noqa: E402

RECAP = os.path.join(ROOT, 'scripts', 'recap.py')
BROWSER = discover.find_browser()


def run_cli(folder, *args, **kw):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(folder, 'claude'), PYTHONIOENCODING='utf-8')
    cmd = [sys.executable, RECAP] + list(args)
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=kw.get('timeout', 600))


class Scenario(unittest.TestCase):
    """Builds one fixture and one recap per class."""
    opts = {}
    extra = []
    render_images = False

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='recap-test-')
        cls.exp = make_fixtures.make(cls.dir, **cls.opts)
        cls.out = os.path.join(cls.dir, 'out')
        args = ['run', '--out', cls.out, '--no-export-scan', '--today', '2026-12-06'] + cls.extra
        if os.path.isdir(os.path.join(cls.dir, 'export')):
            args += ['--export', os.path.join(cls.dir, 'export')]
        if os.path.isfile(os.path.join(cls.dir, 'prs.json')):
            args += ['--prs-file', os.path.join(cls.dir, 'prs.json')]
        else:
            args += ['--no-github']
        if not (cls.render_images and BROWSER):
            args += ['--no-render']
        cls.proc = run_cli(cls.dir, *args)
        cls.data = cls.review = None
        try:
            with open(os.path.join(cls.out, 'data', 'data.json'), encoding='utf-8') as fh:
                cls.data = json.load(fh)
            with open(os.path.join(cls.out, 'data', 'review.json'), encoding='utf-8') as fh:
                cls.review = json.load(fh)
        except OSError:
            pass

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)


class FullPortuguese(Scenario):
    opts = {'lang': 'pt'}
    extra = ['--name', 'Ana']
    render_images = True

    def test_exit_code_and_cards(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertEqual(self.data['cards'], build.CARD_ORDER)
        self.assertEqual(self.data['extras'], build.EXTRA_ORDER)

    def test_language_and_name(self):
        self.assertEqual(self.data['meta']['lang'], 'pt-BR')
        self.assertEqual(self.data['meta']['name'], 'Ana')

    def test_tokens_are_deduplicated(self):
        # every assistant message is written three times with the same id; only the final usage counts
        self.assertEqual(self.data['k']['tokens_total'], self.exp['tokens'])

    def test_tool_calls_are_deduplicated(self):
        self.assertEqual(self.data['k']['tool_calls'], self.exp['tool_calls'])

    def test_prompts_exclude_injected_text(self):
        k = self.data['k']
        self.assertEqual(k['prompts_code'], self.exp['prompts_code'] + self.exp['history_prompts'])
        self.assertEqual(k['prompts_auto'], self.exp['auto_prompts'])
        self.assertEqual(k['history_prompts'], 2)

    def test_sessions_and_conversations(self):
        k = self.data['k']
        self.assertEqual(k['sessions_code'], self.exp['sessions'] + 1)      # +1 session known only from the CLI history
        self.assertEqual(k['chat_convs'], self.exp['chat_convs'])           # the duplicated zip adds nothing
        self.assertEqual(k['prompts_chat'], self.exp['prompts_chat'])
        self.assertEqual((k['design_chats'], k['prompts_design']), (1, 2))

    def test_pull_requests(self):
        k = self.data['k']
        self.assertEqual((k['prs_total'], k['prs_merged'], k['prs_with_claude']), (self.exp['prs'], self.exp['prs_merged'], self.exp['prs_with_claude']))

    def test_period_filter(self):
        names = [p['folder'] for p in self.data['all_projects']]
        self.assertNotIn('antigo', names)
        self.assertTrue(all(d['date'].startswith('2026-') for d in self.data['days']))

    def test_word_counts(self):
        with open(os.path.join(self.out, 'data', 'raw.json'), encoding='utf-8') as fh:
            counts = dict(json.load(fh)['word_counts'])
        self.assertEqual(counts['caprichado'], self.exp['signature'])
        self.assertNotIn('que', [w for w, _c in self.review['word_candidates']])

    def test_no_conversation_text_in_outputs(self):
        for rel in ('data/raw.json', 'data/data.json', 'data/review.json', 'site/index.html'):
            with open(os.path.join(self.out, rel), encoding='utf-8') as fh:
                text = fh.read()
            self.assertNotIn('fiz o ajuste pedido', text, rel)
            self.assertNotIn('aqui está a resposta', text, rel)
            self.assertNotIn('primeiro pedido do ano', text, rel)

    def test_page_is_self_describing(self):
        with open(os.path.join(self.out, 'site', 'index.html'), encoding='utf-8') as fh:
            page = fh.read()
        self.assertNotIn('/*__DATA__*/null', page)
        self.assertIn('github.com/mateussja/claude-recap', page)
        self.assertNotIn('cdnjs', page)

    def test_config_drives_rebuild(self):
        cfg = build.load_config(self.out)
        cfg.update(hide_projects=['atlas'], rename_projects={'painel-vendas': 'Painel'}, words=['caprichado', 'painel', 'detalhes', 'hoje', 'página'],
                   paid={'amount': 1200, 'currency': 'R$', 'note': 'em 12 faturas'}, skip_cards=['value', 'poster-prs'])
        build.save_config(self.out, cfg)
        p = run_cli(self.dir, 'build', '--out', self.out, '--no-render')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.out, 'data', 'data.json'), encoding='utf-8') as fh:
            d = json.load(fh)
        shown = [x['name'] for x in d['projects']]
        self.assertNotIn('atlas', shown)
        self.assertIn('Painel', shown)
        self.assertNotIn('value', d['cards'])
        self.assertNotIn('poster-prs', d['extras'])
        self.assertTrue(d['k']['words_curated'])
        self.assertEqual(sorted(w['word'] for w in d['words']), ['caprichado', 'detalhes', 'hoje', 'painel', 'página'])
        self.assertEqual([w['count'] for w in d['words']], sorted((w['count'] for w in d['words']), reverse=True))
        with open(os.path.join(self.out, 'site', 'index.html'), encoding='utf-8') as fh:
            self.assertNotIn('"atlas"', fh.read())

    @unittest.skipUnless(BROWSER, 'no Chromium-family browser on this machine')
    def test_images(self):
        files = sorted(os.listdir(os.path.join(self.out, 'stories')))
        self.assertEqual(len(files), len(build.CARD_ORDER) + len(build.EXTRA_ORDER))
        for f in files:
            self.assertEqual(tuple(render._png_size(os.path.join(self.out, 'stories', f))), (1080, 1920), f)
        self.assertEqual([p for p in self.review['problems'] if p.startswith('Card')], [])
        self.assertTrue(self.review['files']['contact_sheets'])


class CodeOnlyEnglish(Scenario):
    opts = {'lang': 'en', 'with_export': False, 'with_prs': False, 'days': 45, 'seed': 5, 'projects': ('internal-tools-monorepo-platform', 'x')}
    render_images = True

    def test_cards(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertEqual(self.data['meta']['lang'], 'en')
        self.assertNotIn('prs', self.data['cards'])
        self.assertIn('turned off', self.data['skipped']['prs'])
        for c in ('tokens', 'projects', 'models', 'tools', 'value'):
            self.assertIn(c, self.data['cards'])

    @unittest.skipUnless(BROWSER, 'no Chromium-family browser on this machine')
    def test_long_names_fit(self):
        self.assertEqual([p for p in self.review['problems'] if p.startswith('Card')], [])


class ChatOnlyLegacyExport(Scenario):
    opts = {'lang': 'en', 'with_code': False, 'with_prs': False, 'legacy_export': True, 'seed': 3}
    render_images = True

    def test_cards(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertEqual(self.data['cards'], ['cover', 'conversations', 'prompts', 'calendar', 'clock', 'months', 'peak', 'records', 'words', 'summary'])
        self.assertEqual(self.data['extras'], ['poster-prompts', 'poster-days', 'poster-streak'])
        self.assertEqual(self.data['k']['chat_convs'], self.exp['chat_convs'])
        self.assertEqual(self.data['k']['tokens_total'], 0)

    @unittest.skipUnless(BROWSER, 'no Chromium-family browser on this machine')
    def test_layout(self):
        self.assertEqual([p for p in self.review['problems'] if p.startswith('Card')], [])


class OneDay(Scenario):
    opts = {'lang': 'en', 'with_export': False, 'with_prs': False, 'days': 1, 'seed': 9, 'projects': ('solo',)}

    def test_builds_with_almost_nothing(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn('cover', self.data['cards'])
        self.assertIn('summary', self.data['cards'])


class Empty(Scenario):
    opts = {'with_code': False, 'with_export': False, 'with_prs': False}

    def test_reports_nothing_to_show(self):
        self.assertEqual(self.proc.returncode, 2)
        self.assertIn('NOTHING TO SHOW', self.proc.stdout)


class NamesAndLanguages(Scenario):
    opts = {'lang': 'pt', 'days': 60, 'seed': 13}

    def rebuild(self, **changes):
        cfg = build.load_config(self.out)
        cfg.update(changes)
        build.save_config(self.out, cfg)
        p = run_cli(self.dir, 'build', '--out', self.out, '--no-render')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.out, 'site', 'index.html'), encoding='utf-8') as fh:
            page = fh.read()
        with open(os.path.join(self.out, 'data', 'review.json'), encoding='utf-8') as fh:
            return page, json.load(fh), p.stdout

    def test_default_keeps_names_on_the_projects_card_only(self):
        page, rv, _ = self.rebuild(project_names='projects_card', anonymous_projects=[], lang='pt-BR')
        self.assertEqual(rv['cards_that_print_real_project_names'], ['projects'])
        self.assertEqual(rv['repos_printed'], [])
        self.assertIn('"name":"atlas"', page)
        self.assertNotIn('"repo":', page)
        self.assertIn('"longest_session_project":null', page)

    def test_anonymous_policy_removes_every_real_name_from_the_page(self):
        page, rv, _ = self.rebuild(project_names='anonymous', lang='pt-BR')
        self.assertEqual(rv['real_project_names_printed'], [])
        for name in ('atlas', 'painel-vendas', 'api-pagamentos'):
            self.assertNotIn(name, page)
        self.assertIn('Projeto A', page)
        self.assertNotIn('projects-anon', rv['extra_cards'])

    def test_single_project_can_be_anonymous(self):
        page, rv, _ = self.rebuild(project_names='all_cards', anonymous_projects=['atlas'], lang='pt-BR')
        self.assertNotIn('"atlas"', page)
        self.assertIn('painel-vendas', page)
        self.assertNotIn('atlas', rv['repos_printed'])
        self.assertIn('summary', rv['cards_that_print_real_project_names'])

    def test_shipped_and_custom_languages(self):
        page, rv, _ = self.rebuild(project_names='projects_card', anonymous_projects=[], lang='es')
        self.assertEqual(rv['language_strings'], 'es')
        self.assertIn('Mi año con Claude', page)
        page, rv, out = self.rebuild(lang='fr')
        self.assertIn('no built-in translation', rv['language_strings'])
        self.assertIn('NOTE card text is in English', out)
        with open(os.path.join(self.out, 'locale.json'), 'w', encoding='utf-8') as fh:
            json.dump({'brand': 'Mon année avec Claude', 'nd': {'one': '{n} jour', 'other': '{n} jours'}, 'reel': {'x': 'y'}}, fh)
        page, rv, out = self.rebuild(lang='fr')
        self.assertIn('Mon année avec Claude', page)
        self.assertTrue(rv['language_strings'].startswith('locale.json'))
        os.remove(os.path.join(self.out, 'locale.json'))

    def test_locale_files_have_the_same_keys(self):
        def keys(d, p=''):
            out = set()
            for k, v in d.items():
                if isinstance(v, dict) and not set(v) <= {'zero', 'one', 'two', 'few', 'many', 'other'}:
                    out |= keys(v, p + k + '.')
                else:
                    out.add(p + k)
            return out
        base = None
        for name in sorted(os.listdir(build.LOCALES)):
            with open(os.path.join(build.LOCALES, name), encoding='utf-8') as fh:
                ks = keys(json.load(fh)) - {'_about'}
            base = base or ks
            self.assertEqual(ks, base, name)
        with open(os.path.join(ROOT, 'assets', 'template.html'), encoding='utf-8') as fh:
            tpl = fh.read()
        import re
        used = set(re.findall(r"T\('([A-Za-z.]+)'", tpl))
        self.assertEqual(sorted(k for k in used if not k.endswith('.') and k not in base), [])


class TotalsOnly(Scenario):
    """Claude Code history shorter than the claude.ai export: charts along the calendar are the person's choice."""
    opts = {'lang': 'pt', 'days': 120, 'code_days': 40, 'seed': 21}

    def build(self, *args):
        p = run_cli(self.dir, 'build', '--out', self.out, *(list(args) + ([] if BROWSER else ['--no-render'])))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.out, 'data', 'data.json'), encoding='utf-8') as fh:
            data = json.load(fh)
        with open(os.path.join(self.out, 'site', 'index.html'), encoding='utf-8') as fh:
            return p.stdout, data, fh.read()

    def test_default_keeps_the_charts_and_says_history_starts_late(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stdout + self.proc.stderr)
        self.assertIn('months', self.data['cards'])
        self.assertTrue(self.data['meta']['timeline'])
        self.assertGreater(self.data['meta']['history_late_days'], 30)
        self.assertIn('NOTE Claude Code history starts', self.proc.stdout)

    def test_off_shows_totals_only_and_on_brings_the_charts_back(self):
        out, d, page = self.build('--timeline', 'off')
        self.assertFalse(d['meta']['timeline'])
        self.assertNotIn('months', d['cards'])
        self.assertIn('months', d['skipped'])
        self.assertIn('calendar charts: off', out)
        self.assertNotIn('NOTE Claude Code history', out)
        self.assertNotIn('PROBLEM Card', out)
        self.assertRegex(page, r'"timeline":\s*false')
        self.assertIs(build.load_config(self.out)['timeline'], False)
        p = run_cli(self.dir, 'reel', '--out', self.out, '--no-render')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.out, 'site', 'reel.html'), encoding='utf-8') as fh:
            self.assertRegex(fh.read(), r'"timeline":\s*false')
        out, d, page = self.build('--timeline', 'on')
        self.assertIn('months', d['cards'])
        self.assertRegex(page, r'"timeline":\s*true')
        self.assertIs(build.load_config(self.out)['timeline'], True)
        self.assertNotIn('PROBLEM Card', out)


class Ledger(unittest.TestCase):
    def test_days_survive_transcript_cleanup(self):
        d = tempfile.mkdtemp(prefix='recap-test-')
        try:
            make_fixtures.make(d, lang='en', with_export=False, with_prs=False, days=30, seed=11)
            out = os.path.join(d, 'out')
            args = ['run', '--out', out, '--no-export-scan', '--no-github', '--no-render', '--today', '2026-12-06']
            self.assertEqual(run_cli(d, *args).returncode, 0)
            with open(os.path.join(out, 'data', 'data.json'), encoding='utf-8') as fh:
                before = json.load(fh)['k']
            shutil.rmtree(os.path.join(d, 'claude', 'projects'))
            os.makedirs(os.path.join(d, 'claude', 'projects'))
            self.assertEqual(run_cli(d, *args).returncode, 0)
            with open(os.path.join(out, 'data', 'data.json'), encoding='utf-8') as fh:
                after = json.load(fh)['k']
            for key in ('tokens_total', 'sessions_code', 'prompts_code', 'active_days'):
                self.assertEqual(after[key], before[key], key)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Doctor(unittest.TestCase):
    def test_reports_sources_as_json(self):
        d = tempfile.mkdtemp(prefix='recap-test-')
        try:
            make_fixtures.make(d, days=10)
            p = run_cli(d, 'doctor', '--json', '--no-export-scan', '--export', os.path.join(d, 'export'), '--out', os.path.join(d, 'out'))
            self.assertEqual(p.returncode, 0, p.stderr)
            rep = json.loads(p.stdout)
            self.assertGreater(rep['claude_code']['files'], 0)
            self.assertEqual(rep['export']['found'], ['conversations', 'design_chats'])
            self.assertTrue(rep['next_steps'])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_fetch_export_only_opens_needed_claude_links(self):
        d = tempfile.mkdtemp(prefix='recap-test-')
        try:
            man = {'version': '1.0', 'created_at': '2099-01-01T00:00:00+00:00', 'data_files': [
                {'category': 'conversations', 'filename': 'conversations-000.zip', 'export_url': 'https://claude.ai/export/x/download/a'},
                {'category': 'voice_sessions', 'filename': 'voice_sessions-000.zip', 'export_url': 'https://claude.ai/export/x/download/b'}]}
            path = os.path.join(d, 'manifest-x.json')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(man, fh)
            p = run_cli(d, 'fetch-export', path, '--dry-run')
            self.assertEqual(p.returncode, 0, p.stdout)
            self.assertIn('conversations-000.zip', p.stdout)
            self.assertNotIn('voice_sessions', p.stdout)
            man['data_files'][0]['export_url'] = 'https://claude.ai.evil.example/export/x'
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(man, fh)
            self.assertEqual(run_cli(d, 'fetch-export', path, '--dry-run').returncode, 2)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Units(unittest.TestCase):
    def test_model_names(self):
        cases = {'claude-opus-5-5': ('Opus 5.5', 'opus'), 'claude-haiku-4-5-20251001': ('Haiku 4.5', 'haiku'), 'claude-3-5-sonnet-20241022': ('Sonnet 3.5', 'sonnet'),
                 'claude-3-opus-20240229': ('Opus 3', 'opus'), 'claude-sonnet-4-20250514': ('Sonnet 4', 'sonnet'), 'claude-fable-5-2': ('Fable 5.2', 'fable'),
                 'us.anthropic.claude-opus-4-1-20250805-v1:0': ('Opus 4.1', 'opus'), 'claude-opus-4-1@20250805': ('Opus 4.1', 'opus'),
                 'claude-sonnet-4-5[1m]': ('Sonnet 4.5', 'sonnet'), 'gpt-9': ('gpt-9', 'other')}
        for mid, (name, fam) in cases.items():
            got = build.model_display(mid)
            self.assertEqual((got[0], got[1]), (name, fam), mid)

    def test_prices(self):
        pricing = build.load_pricing()
        self.assertEqual(build.price_for('opus', '5.5', pricing), (4, 20, 0.2, True))
        self.assertFalse(build.price_for('opus', '9.9', pricing)[3])          # unknown version: newest price, marked as estimate
        self.assertIsNone(build.price_for('other', '', pricing))

    def test_project_names(self):
        home = '/Users/ana'
        cases = {'/Users/ana/dev/atlas': 'atlas', '/Users/ana/dev/atlas/.claude/worktrees/fix-login': 'atlas', '/Users/ana': '~',
                 '/private/tmp/scratch': 'tmp', 'C:\\Users\\ana\\dev\\Loja Online': 'Loja Online',
                 '/Users/ana/Library/Application Support/Claude/local-agent-mode-sessions/abc/def': 'Cowork'}
        for cwd, name in cases.items():
            self.assertEqual(collect.project_name(cwd, home), name, cwd)

    def test_export_links(self):
        ok = ['https://claude.ai/export/a/download/b', 'https://email.claude.com/c/xyz', 'https://www.anthropic.com/x']
        bad = ['http://claude.ai/export', 'https://claude.ai.evil.com/x', 'https://evil.com/claude.ai', 'file:///etc/passwd', '', None]
        for u in ok:
            self.assertTrue(discover.export_link_ok(u), u)
        for u in bad:
            self.assertFalse(discover.export_link_ok(u), u)

    def test_streaming_json_array(self):
        items = [{'uuid': i, 'text': 'x' * (i * 37 % 5000), 'nested': [{'a': '],['}, i]} for i in range(400)]
        text = json.dumps(items, indent=1)

        class Slow(io.StringIO):
            def read(self, n=-1):
                return super().read(min(n, 777) if n and n > 0 else 777)
        self.assertEqual(list(collect.iter_json_array(Slow(text))), items)
        self.assertEqual(list(collect.iter_json_array(io.StringIO('[]'))), [])

    def test_timestamps(self):
        a = collect.parse_ts('2026-12-06T15:11:56.954Z')
        self.assertAlmostEqual(a, collect.parse_ts('2026-12-06T15:11:56.954000+00:00'))
        self.assertAlmostEqual(collect.parse_ts('2026-12-06T15:11:56.9Z'), a - 0.054, places=2)
        self.assertAlmostEqual(collect.parse_ts('2026-12-06T17:11:56.9+02:00'), a - 0.054, places=2)
        self.assertIsNone(collect.parse_ts('not a date'))

    def test_default_period(self):
        from datetime import date
        self.assertEqual(collect.period(today=date(2026, 12, 6)), (date(2026, 1, 1), date(2026, 12, 6)))
        self.assertEqual(collect.period(today=date(2027, 1, 10)), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(collect.period(since='2025-06-01', today=date(2026, 3, 1)), (date(2025, 6, 1), date(2026, 3, 1)))


if __name__ == '__main__':
    unittest.main(verbosity=2)
