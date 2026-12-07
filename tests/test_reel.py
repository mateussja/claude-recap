"""Tests for the reel: options, languages, privacy of the page, and (when a browser is present) a real render.

Standard library only. The data is synthetic and follows the keys reel.py reads from data.json.
"""
import argparse
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'scripts'))

from claude_recap import discover, reel  # noqa: E402

BROWSER = discover.find_browser()
PROJECTS = ['zebra-secret-client', 'quokka-internal', 'narwhal-app']


def make_data(lang='en', code=True):
    rnd = random.Random(4)
    days, d = [], date(2026, 3, 1)
    while d <= date(2026, 11, 30):
        active = rnd.random() < 0.7
        p = rnd.randint(1, 40) if active else 0
        days.append({'date': d.isoformat(), 'tokens': rnd.randint(10**6, 10**9) if (active and code) else 0, 'hours': round(rnd.random() * 9, 2) if (active and code) else 0,
                     'prompts': p, 'activity': p, 'active': active, 'prs_opened': rnd.randint(0, 6) if (active and code) else 0})
        d += timedelta(days=1)
    months = {}
    for r in days:
        months.setdefault(r['date'][:7], 0)
        months[r['date'][:7]] += r['prompts']
    hours = [rnd.randint(0, 200) for _ in range(24)]
    tokens = sum(r['tokens'] for r in days)
    k = {'first': days[0]['date'], 'last': days[-1]['date'], 'span_days': len(days), 'active_days': sum(1 for r in days if r['active']),
         'tokens_total': tokens, 'tokens_output': tokens // 300, 'cache_hit_pct': 97.4 if code else 0, 'conversations': 640, 'sessions_code': 500 if code else 0, 'chat_convs': 140,
         'prompts': sum(r['prompts'] for r in days), 'words_user': 210000, 'words_claude': 1900000, 'prs_total': sum(r['prs_opened'] for r in days), 'prs_merged': 300 if code else 0,
         'prs_additions': 420000 if code else 0, 'prs_deletions': 90000 if code else 0, 'hours_active': 512 if code else 0, 'hours_clock': 400 if code else 0, 'hours_days_equiv': 21.3 if code else 0,
         'streak_best': 23, 'streak_current': 4, 'tool_calls': 88000 if code else 0, 'files_edited': 4100 if code else 0, 'models_used': 3 if code else 0, 'top_family': 'opus' if code else '',
         'top_family_pct': 81.0 if code else 0, 'cost_usd': 9400 if code else 0, 'record_tokens': max(r['tokens'] for r in days), 'record_tokens_day': '2026-09-09',
         'record_prompts': max(r['prompts'] for r in days), 'record_prompts_day': '2026-10-10', 'peak_hour': hours.index(max(hours)), 'max_concurrent': 4 if code else 0,
         'books': 23.8, 'book_pages': 300, 'actions_per_hour': 172 if code else 0, 'tokens_per_active_day': tokens // 190, 'prompts_per_active_day': 14.2}
    return {
        'meta': {'lang': lang, 'name': 'Ana', 'label': '2026', 'single_year': True, 'link': 'github.com/mateussja/claude-recap'}, 'k': k, 'days': days,
        'months': [{'month': m, 'prompts': v} for m, v in sorted(months.items())],
        'models': [{'name': 'Opus 5.5', 'family': 'opus', 'tokens': 8 * 10**9}, {'name': 'Sonnet 5.5', 'family': 'sonnet', 'tokens': 15 * 10**8}, {'name': 'Haiku 4.5', 'family': 'haiku', 'tokens': 10**8}] if code else [],
        'projects': [{'name': n, 'tokens': (5 - i) * 10**9, 'sessions': 50 - i} for i, n in enumerate(PROJECTS)] if code else [],
        'tools': [{'key': 'terminal', 'count': 50000}, {'key': 'read', 'count': 20000}, {'key': 'edit', 'count': 12000}, {'key': 'other', 'count': 6000}] if code else [],
        'hours': hours, 'weekdays': [10, 12, 14, 9, 8, 3, 2],
        'words': [{'word': w, 'count': 300 - i * 20} for i, w in enumerate(['really', 'basically', 'polish', 'today', 'please', 'detail'])],
        # keys the page must never receive
        'repos': [{'repo': 'hidden-repo-name', 'prs': 3}], 'all_projects': [{'name': 'another-hidden-project'}],
    }


def make_out(folder, data, config=None, locale=None):
    os.makedirs(os.path.join(folder, 'data'))
    with open(os.path.join(folder, 'data', 'data.json'), 'w', encoding='utf-8') as fh:
        json.dump(data, fh)
    if config is not None:
        with open(os.path.join(folder, 'config.json'), 'w', encoding='utf-8') as fh:
            json.dump(config, fh)
    if locale is not None:
        with open(os.path.join(folder, 'locale.json'), 'w', encoding='utf-8') as fh:
            json.dump(locale, fh)


def cli(*args, **kw):
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, 'scripts'), PYTHONIOENCODING='utf-8')
    return subprocess.run([sys.executable, '-m', 'claude_recap.reel'] + list(args), capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=kw.get('timeout', 600))


def ns(**kw):
    p = argparse.ArgumentParser()
    reel.add_arguments(p)
    a = p.parse_args([])
    for k, v in kw.items():
        setattr(a, k, v)
    return a


class Options(unittest.TestCase):
    def test_default_has_no_project_names_and_ends_with_outro(self):
        o, err = reel.resolve_options(None, ns(), make_data())
        self.assertIsNone(err)
        self.assertEqual(o['preset'], 'numbers')
        self.assertNotIn('projects', o['scenes'])
        self.assertEqual(o['scenes'][-1], 'outro')
        self.assertEqual(o['name'], 'Ana')

    def test_only_full_preset_brings_projects(self):
        for name, scenes in reel.PRESETS.items():
            self.assertEqual('projects' in scenes, name == 'full', name)
            self.assertTrue(all(s in reel.SCENES for s in scenes), name)

    def test_flags_win_over_config(self):
        cfg = {'preset': 'full', 'outro': True, 'seconds_per_scene': 4, 'name': 'From config'}
        o, _ = reel.resolve_options(cfg, ns(), make_data())
        self.assertEqual((o['preset'], o['seconds'], o['name']), ('full', 4.0, 'From config'))
        o, _ = reel.resolve_options(cfg, ns(preset='short', no_outro=True, seconds_per_scene=2.0, name=''), make_data())
        self.assertEqual((o['preset'], o['seconds'], o['name'], o['outro']), ('short', 2.0, '', False))
        self.assertNotIn('outro', o['scenes'])

    def test_scene_list_keeps_playing_order_and_rejects_unknown(self):
        o, _ = reel.resolve_options(None, ns(scenes='summary, tokens,intro'), make_data())
        self.assertEqual(o['scenes'], ['intro', 'tokens', 'summary', 'outro'])
        self.assertEqual(o['preset'], 'custom')
        o, err = reel.resolve_options(None, ns(scenes='intro,nope'), make_data())
        self.assertIsNone(o)
        self.assertIn('nope', err)

    def test_config_scene_list_and_outro_off(self):
        o, _ = reel.resolve_options({'scenes': ['days', 'intro'], 'outro': False}, ns(), make_data())
        self.assertEqual(o['scenes'], ['intro', 'days'])

    def test_short_preset_without_claude_code(self):
        o, _ = reel.resolve_options(None, ns(preset='short'), make_data(code=False))
        self.assertIn('prompts', o['scenes'])
        self.assertNotIn('tokens', o['scenes'])

    def test_pace_comes_from_flag_or_config_and_is_clamped(self):
        self.assertEqual(reel.resolve_options(None, ns(), make_data())[0]['pace'], 1.0)
        self.assertEqual(reel.resolve_options({'pace': 1.4}, ns(), make_data())[0]['pace'], 1.4)
        self.assertEqual(reel.resolve_options({'pace': 1.4}, ns(pace=1.2), make_data())[0]['pace'], 1.2)
        self.assertEqual(reel.resolve_options(None, ns(pace=9), make_data())[0]['pace'], 2.0)
        self.assertEqual(reel.resolve_options({'pace': 'fast'}, ns(), make_data())[0]['pace'], 1.0)

    def test_music_is_off_unless_asked(self):
        self.assertEqual(reel.resolve_options(None, ns(), make_data())[0]['music'], 'none')
        self.assertEqual(reel.resolve_options({'music': 'calm'}, ns(), make_data())[0]['music'], 'calm')
        self.assertEqual(reel.resolve_options({'music': 'calm'}, ns(music='drive'), make_data())[0]['music'], 'drive')
        o, err = reel.resolve_options({'music': 'polka'}, ns(), make_data())
        self.assertIsNone(o)
        self.assertIn('polka', err)

    def test_comparisons_scene_is_in_the_long_presets(self):
        self.assertIn('scale', reel.PRESETS['numbers'])
        self.assertIn('scale', reel.PRESETS['full'])
        self.assertNotIn('scale', reel.PRESETS['short'])

    def test_seconds_are_clamped(self):
        self.assertEqual(reel.resolve_options(None, ns(seconds_per_scene=99), make_data())[0]['seconds'], 6.0)
        self.assertEqual(reel.resolve_options(None, ns(seconds_per_scene=0.2), make_data())[0]['seconds'], 1.6)


class WeekdayAverage(unittest.TestCase):
    def test_average_is_per_active_day_of_each_weekday(self):
        days = [{'date': '2026-11-02', 'prompts': 10, 'active': True},     # Monday
                {'date': '2026-11-09', 'prompts': 20, 'active': True},     # Monday
                {'date': '2026-11-16', 'prompts': 0, 'active': False},     # Monday with no activity: not in the average
                {'date': '2026-11-03', 'prompts': 0, 'active': True},      # Tuesday with activity and no prompt: in the average
                {'date': '2026-11-10', 'prompts': 9, 'active': True},
                {'date': 'not a date', 'prompts': 99, 'active': True}]
        self.assertEqual(reel.weekday_avg(days), [15.0, 4.5, 0, 0, 0, 0, 0])
        self.assertEqual(reel.weekday_avg([]), [])
        self.assertEqual(reel.weekday_avg(None), [])

    def test_page_data_carries_it_and_it_adds_up(self):
        data = make_data()
        avg = reel.slim(data, ['prompts'])['weekday_avg']
        self.assertEqual(len(avg), 7)
        active = [0] * 7
        for r in data['days']:
            if r['active']:
                active[date.fromisoformat(r['date']).weekday()] += 1
        self.assertAlmostEqual(sum(a * n for a, n in zip(avg, active)), data['k']['prompts'], delta=0.05 * sum(active))


class Locales(unittest.TestCase):
    def keys(self, d, prefix=''):
        out = set()
        for k, v in d.items():
            out |= self.keys(v, prefix + k + '.') if isinstance(v, dict) else {prefix + k}
        return out

    def test_every_language_has_every_string(self):
        with open(os.path.join(ROOT, 'assets', 'reel-locales.json'), encoding='utf-8') as fh:
            table = json.load(fh)
        ref = self.keys(table['en'])
        for lang, loc in table.items():
            self.assertEqual(self.keys(loc), ref, lang)
            self.assertEqual(len(loc['months']), 12, lang)

    def test_fallback_order(self):
        self.assertEqual(reel.load_locale('pt-BR')['outro']['made'], 'feito com a skill')
        self.assertEqual(reel.load_locale('pt-PT')['outro']['made'], 'feito com a skill')
        self.assertEqual(reel.load_locale('es-MX')['outro']['made'], 'hecho con la skill')
        self.assertEqual(reel.load_locale('ja')['outro']['made'], 'made with the skill')

    def test_overlay_from_output_folder(self):
        d = tempfile.mkdtemp(prefix='reel-test-')
        try:
            with open(os.path.join(d, 'locale.json'), 'w', encoding='utf-8') as fh:
                json.dump({'reel': {'outro': {'made': 'fait avec la skill'}, 'tokens': {'label': 'Tokens traités'}}, 'cards': {'x': 1}}, fh)
            loc = reel.load_locale('fr', d)
            self.assertEqual(loc['outro']['made'], 'fait avec la skill')
            self.assertEqual(loc['tokens']['label'], 'Tokens traités')
            self.assertEqual(loc['outro']['where'], 'Works in Claude Code')        # untouched strings fall back to English
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Page(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='reel-test-')
        self.out = os.path.join(self.dir, 'out')

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def page(self):
        with open(os.path.join(self.out, 'site', 'reel.html'), encoding='utf-8') as fh:
            return fh.read()

    def test_numbers_preset_carries_no_names(self):
        make_out(self.out, make_data('pt-BR'))
        p = cli('--out', self.out, '--no-render')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('no project names', p.stdout)
        html = self.page()
        for marker in ('/*__DATA__*/null', '/*__OPTS__*/null', '/*__L__*/null', '__LANG__', '__TITLE__'):
            self.assertNotIn(marker, html)
        for secret in PROJECTS + ['hidden-repo-name', 'another-hidden-project']:
            self.assertNotIn(secret, html)
        self.assertIn('github.com/mateussja/claude-recap', html)
        self.assertIn('feito com a skill', html)
        self.assertIn('<html lang="pt-BR">', html)

    def test_full_preset_carries_project_names_and_says_so(self):
        make_out(self.out, make_data())
        p = cli('--out', self.out, '--no-render', '--preset', 'full')
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn('WITH project names', p.stdout)
        html = self.page()
        self.assertIn(PROJECTS[0], html)
        self.assertNotIn('hidden-repo-name', html)

    def test_config_file_is_read(self):
        make_out(self.out, make_data(), config={'name': 'Ana', 'reel': {'preset': 'short', 'outro': False}})
        p = cli('--out', self.out, '--no-render')
        self.assertIn('preset short', p.stdout)
        self.assertNotIn('outro', p.stdout.split('scenes asked:')[1].splitlines()[0])

    def test_missing_data_and_bad_scene(self):
        os.makedirs(self.out)
        self.assertEqual(cli('--out', self.out).returncode, 2)
        make_out(os.path.join(self.dir, 'b'), make_data())
        self.assertEqual(cli('--out', os.path.join(self.dir, 'b'), '--scenes', 'intro,bogus', '--no-render').returncode, 2)


class Mp4(unittest.TestCase):
    def test_rejects_files_that_are_not_video(self):
        d = tempfile.mkdtemp(prefix='reel-test-')
        try:
            p = os.path.join(d, 'x.mp4')
            with open(p, 'wb') as fh:
                fh.write(struct.pack('>I4s', 16, b'ftyp') + b'isom\x00\x00\x02\x00')
            with self.assertRaises(ValueError):
                reel.inspect_mp4(p)
        finally:
            shutil.rmtree(d, ignore_errors=True)


@unittest.skipUnless(BROWSER, 'no Chromium-family browser on this machine')
class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='reel-test-')
        cls.out = os.path.join(cls.dir, 'out')
        make_out(cls.out, make_data())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def test_single_frame(self):
        p = cli('--out', self.out, '--scenes', 'intro,tokens', '--frames', '1.2')
        if p.returncode == reel.EXIT_CANNOT_RENDER:
            self.skipTest('the browser here cannot run the page headless: ' + p.stdout[-200:])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        frame = os.path.join(self.out, 'reel', 'frames', 'frame-01.png')
        with open(frame, 'rb') as fh:
            head = fh.read(24)
        self.assertEqual(struct.unpack('>II', head[16:24]), (1080, 1920))

    def test_video(self):
        p = cli('--out', self.out, '--scenes', 'intro', '--no-outro', '--seconds-per-scene', '1.6')
        if p.returncode == reel.EXIT_CANNOT_RENDER:
            self.skipTest('no H.264 encoder reachable here: ' + p.stdout[-200:])
        self.assertIn('REEL BUILT', p.stdout, p.stdout + p.stderr)
        info = reel.inspect_mp4(os.path.join(self.out, 'reel', 'claude-recap-reel-custom.mp4'))
        self.assertEqual((info['codec'], info['width'], info['height']), ('avc1', 1080, 1920))
        self.assertAlmostEqual(info['duration'], 1.52, delta=0.2)
        self.assertGreaterEqual(info['samples'], 40)
        self.assertTrue(os.path.isfile(os.path.join(self.out, 'reel', 'claude-recap-reel-custom.png')))
        self.assertIsNone(info['audio'])

    def test_video_with_music_and_the_typed_ending(self):
        p = cli('--out', self.out, '--scenes', 'intro,tokens', '--seconds-per-scene', '1.6', '--music', 'drive')
        if p.returncode == reel.EXIT_CANNOT_RENDER:
            self.skipTest('no H.264 encoder reachable here: ' + p.stdout[-200:])
        self.assertIn('REEL BUILT', p.stdout, p.stdout + p.stderr)
        self.assertNotIn('PROBLEM', p.stdout)
        path = os.path.join(self.out, 'reel', 'claude-recap-reel-custom-drive.mp4')
        info = reel.inspect_mp4(path)
        self.assertEqual((info['codec'], info['width'], info['height']), ('avc1', 1080, 1920))
        self.assertGreater(info['duration'], 8)                       # two scenes and the ending with the prompt
        if info['audio'] is None:                                     # no AAC encoder in this browser and no ffmpeg: the track sits beside the video
            self.assertTrue(os.path.isfile(os.path.join(self.out, 'reel', 'claude-recap-reel-custom-drive-music.wav')), p.stdout)
        else:
            self.assertEqual(info['audio'], 'mp4a')


if __name__ == '__main__':
    unittest.main(verbosity=2)
