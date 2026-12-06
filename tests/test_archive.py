"""Tests for the history archive: snapshots, month summaries, merging and the weekly job definition."""
import glob
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import make_fixtures  # noqa: E402
from claude_recap import archive, collect, discover, schedule  # noqa: E402

RECAP = os.path.join(ROOT, 'scripts', 'recap.py')
TODAY = '2026-12-06'


def run_cli(folder, *args):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(folder, 'claude'), PYTHONIOENCODING='utf-8')
    return subprocess.run([sys.executable, RECAP] + list(args), capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=600)


def stamp(y, m, d):
    from datetime import datetime
    return datetime(y, m, d).timestamp()


class Ranges(unittest.TestCase):
    def test_windows_are_cut_at_month_ends(self):
        w = archive.windows(date(2026, 10, 20), date(2026, 12, 5))
        self.assertEqual(w, [(date(2026, 10, 20), date(2026, 10, 31)), (date(2026, 11, 1), date(2026, 11, 30)), (date(2026, 12, 1), date(2026, 12, 5))])
        self.assertEqual(archive.windows(date(2026, 12, 6), date(2026, 12, 5)), [])

    def test_gaps_and_stretches_inside_a_period(self):
        chunks = [{'start': date(2026, 3, 10), 'end': date(2026, 3, 31)}, {'start': date(2026, 4, 1), 'end': date(2026, 4, 30)}, {'start': date(2026, 6, 1), 'end': date(2026, 6, 10)}]
        self.assertEqual(archive.gaps(chunks, date(2026, 1, 1), date(2026, 6, 30)),
                         [(date(2026, 1, 1), date(2026, 3, 9)), (date(2026, 5, 1), date(2026, 5, 31)), (date(2026, 6, 11), date(2026, 6, 30))])
        self.assertEqual(len(archive.inside(chunks, date(2026, 3, 15), date(2026, 6, 30))), 2)      # the March stretch starts before the period
        self.assertEqual(archive.gaps([], date(2026, 1, 1), date(2026, 1, 2)), [(date(2026, 1, 1), date(2026, 1, 2))])


class Merge(unittest.TestCase):
    def test_two_halves_add_up_to_the_whole(self):
        folder = tempfile.mkdtemp(prefix='recap-merge-')
        try:
            make_fixtures.make(folder, lang='en', days=50, seed=5, with_export=False, with_prs=False)
            files = discover.transcript_files([os.path.join(folder, 'claude')], [])
            home = os.path.expanduser('~')
            whole = collect.scan_code(files, stamp(2026, 10, 1), stamp(2026, 12, 7), home)
            a = collect.scan_code(files, stamp(2026, 10, 1), stamp(2026, 11, 10), home)
            b = collect.scan_code(files, stamp(2026, 11, 10), stamp(2026, 12, 7), home)
            both = archive.merge([json.loads(json.dumps(archive.pack(a))), b])       # one half through the stored form
            for k in ('sessions', 'prompts', 'auto_prompts', 'words_user', 'words_claude', 'assistant_msgs', 'tool_calls', 'files_edited',
                      'longest_prompt_words', 'images_sent', 'models', 'days', 'hourweek', 'first_tokens_day', 'max_concurrent'):
                self.assertEqual(both[k], whole[k], k)
            self.assertEqual(dict(both['tools']), dict(whole['tools']))
            self.assertEqual({p['name']: (p['tokens'], p['prompts']) for p in both['projects']}, {p['name']: (p['tokens'], p['prompts']) for p in whole['projects']})
            self.assertAlmostEqual(both['active_hours'], whole['active_hours'], places=6)
            self.assertEqual(dict(both['_words']), dict(whole['_words']))
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class SnapshotKeepsHistory(unittest.TestCase):
    """Everything counted before the transcripts are deleted is still counted after."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix='recap-archive-')
        make_fixtures.make(cls.dir, lang='pt', days=60, seed=9, with_export=False, with_prs=False)
        cls.before, cls.after = os.path.join(cls.dir, 'before'), os.path.join(cls.dir, 'after')
        cls.base = run_cli(cls.dir, 'run', '--out', cls.before, '--no-export-scan', '--no-github', '--no-render', '--today', TODAY)
        cls.snap = run_cli(cls.dir, 'snapshot', '--out', cls.after, '--today', TODAY)
        cls.again = run_cli(cls.dir, 'snapshot', '--out', cls.after, '--today', TODAY)
        cls.doctor = run_cli(cls.dir, 'doctor', '--out', cls.after, '--no-export-scan', '--no-github', '--json')
        # Claude Code cleans up: every transcript whose first record is older than today goes away
        cls.deleted = 0
        for path in glob.glob(os.path.join(cls.dir, 'claude', 'projects', '*', '*.jsonl')):
            with open(path, encoding='utf-8') as fh:
                head = fh.read(4000)
            m = re.search(r'"timestamp"\s*:\s*"(\d{4}-\d\d-\d\d)', head)
            if m and m.group(1) < '2026-12-05':               # UTC date in the file; keeps today's local sessions
                os.remove(path)
                cls.deleted += 1
        cls.late = run_cli(cls.dir, 'run', '--out', cls.after, '--no-export-scan', '--no-github', '--no-render', '--today', TODAY)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def data(self, out):
        with open(os.path.join(out, 'data', 'data.json'), encoding='utf-8') as fh:
            return json.load(fh)

    def test_snapshot_writes_stretches_and_month_summaries(self):
        self.assertEqual(self.snap.returncode, 0, self.snap.stdout + self.snap.stderr)
        names = sorted(os.listdir(archive.archive_dir(self.after)))
        self.assertEqual(names[-1], '2026-12-01_2026-12-05.json')
        self.assertEqual(names[-2], '2026-11-01_2026-11-30.json')
        for n in names:
            self.assertRegex(n, r'^\d{4}-\d\d-\d\d_\d{4}-\d\d-\d\d\.json$')
        months = sorted(os.listdir(archive.months_dir(self.after)))
        self.assertEqual(months[-2:], ['2026-11.json', '2026-12.json'])
        with open(os.path.join(archive.months_dir(self.after), '2026-11.json'), encoding='utf-8') as fh:
            nov = json.load(fh)
        with open(os.path.join(archive.months_dir(self.after), '2026-12.json'), encoding='utf-8') as fh:
            dec = json.load(fh)
        self.assertEqual(sorted(nov), sorted(dec))                       # same fields every month
        self.assertTrue(nov['covered']['whole_month'])
        self.assertFalse(dec['covered']['whole_month'])
        self.assertGreater(nov['tokens'], 0)
        self.assertGreater(nov['sessions'], 0)
        self.assertTrue(nov['models'] and nov['tools'] and nov['projects'])

    def test_second_snapshot_has_nothing_to_do(self):
        self.assertEqual(self.again.returncode, 0, self.again.stdout + self.again.stderr)
        self.assertIn('Nothing new to store', self.again.stdout)
        self.assertIn('2026-12-05', self.again.stdout)

    def test_doctor_reports_the_archive(self):
        rep = json.loads(self.doctor.stdout)
        self.assertEqual(rep['history']['stored_through'], '2026-12-05')

    def test_no_text_of_conversations_in_the_archive(self):
        blob = ''
        for folder in (archive.archive_dir(self.after), archive.months_dir(self.after)):
            for n in os.listdir(folder):
                with open(os.path.join(folder, n), encoding='utf-8') as fh:
                    blob += fh.read()
        self.assertNotIn('/Users/ana', blob)                             # no file path, only hashes
        self.assertNotIn(' organizado ', blob)                            # no sentence, only single words with counts

    def test_recap_after_cleanup_matches_recap_before(self):
        self.assertGreater(self.deleted, 20)
        self.assertEqual(self.late.returncode, 0, self.late.stdout + self.late.stderr)
        self.assertIn('come from stored snapshots', self.late.stdout)
        a, b = self.data(self.before), self.data(self.after)
        for k in ('tokens_total', 'tokens_output', 'prompts', 'sessions_code', 'tool_calls', 'files_edited', 'words_user', 'words_claude',
                  'active_days', 'streak_best', 'models_used', 'cost_usd', 'record_tokens', 'record_tokens_day', 'max_concurrent'):
            self.assertEqual(b['k'][k], a['k'][k], k)
        self.assertAlmostEqual(b['k']['hours_active'], a['k']['hours_active'], delta=1)
        self.assertEqual({m['name']: m['tokens'] for m in b['models']}, {m['name']: m['tokens'] for m in a['models']})
        self.assertEqual({t['key']: t['count'] for t in b['tools']}, {t['key']: t['count'] for t in a['tools']})
        self.assertEqual({p['name']: p['tokens'] for p in b['projects']}, {p['name']: p['tokens'] for p in a['projects']})
        self.assertEqual(b['hours'], a['hours'])
        self.assertEqual([d['tokens'] for d in b['days']], [d['tokens'] for d in a['days']])
        self.assertEqual(b['cards'], a['cards'])


class WeeklyJob(unittest.TestCase):
    OUT = os.path.join(os.path.expanduser('~'), "re cap's out")

    def test_launchd_definition(self):
        doc = plistlib.loads(schedule.plist_bytes(self.OUT))
        self.assertEqual(doc['Label'], schedule.LABEL)
        self.assertEqual(doc['ProgramArguments'][1:], [schedule.RECAP, 'snapshot', '--out', self.OUT])
        self.assertEqual(doc['StartCalendarInterval'], {'Weekday': 1, 'Hour': 10, 'Minute': 0})
        self.assertEqual(doc['StandardOutPath'], schedule.log_path(self.OUT))

    def test_cron_line_quotes_paths(self):
        line = schedule.cron_line(self.OUT)
        self.assertTrue(line.startswith('0 10 * * 1 '))
        self.assertIn("'snapshot' '--out'", line)
        self.assertIn("re cap'\\''s out", line)
        self.assertTrue(line.endswith(schedule.TAG))

    def test_windows_task(self):
        args = schedule.schtasks_create(self.OUT)
        self.assertEqual(args[:4], ['schtasks', '/Create', '/F', '/SC'])
        self.assertIn('WEEKLY', args)
        self.assertIn('snapshot', args[-1])

    def test_schedule_command_only_describes_by_default(self):
        folder = tempfile.mkdtemp(prefix='recap-sched-')
        try:
            p = run_cli(folder, 'schedule', '--out', os.path.join(folder, 'out'))
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn('Weekly snapshot job:', p.stdout)
            self.assertIn('snapshot', p.stdout)
            self.assertFalse(os.path.exists(os.path.join(folder, 'out')))          # describing installs and writes nothing
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
