"""Installs, removes or shows the weekly job that runs `recap.py snapshot`.

macOS: a launchd agent of the user. Linux: a line in the user's crontab. Windows: a task in Task Scheduler.
Nothing runs with elevated rights and nothing is installed without the person asking for it.

Weekly, because Claude Code keeps transcripts for 30 days unless configured: a job that ran once a month would
reach the first days of a 31-day month after they were deleted.
"""
import os
import plistlib
import shutil
import subprocess
import sys

LABEL = 'com.claude-recap.snapshot'
TASK = 'claude-recap snapshot'
TAG = '# claude-recap snapshot'
WEEKDAY, HOUR = 1, 10                       # Monday, 10:00 local time
RECAP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'recap.py')


def python_path():
    """An interpreter path that survives upgrades when there is one (the `python3` on PATH), else the running one."""
    if os.name != 'nt':
        found = shutil.which('python3')
        if found:
            return found
    return sys.executable


def job_command(out_dir):
    return [python_path(), RECAP, 'snapshot', '--out', out_dir]


def log_path(out_dir):
    return os.path.join(out_dir, 'data', 'snapshot.log')


def plist_path():
    return os.path.join(os.path.expanduser('~'), 'Library', 'LaunchAgents', LABEL + '.plist')


def plist_bytes(out_dir):
    return plistlib.dumps({
        'Label': LABEL, 'ProgramArguments': job_command(out_dir),
        'StartCalendarInterval': {'Weekday': WEEKDAY, 'Hour': HOUR, 'Minute': 0},
        'StandardOutPath': log_path(out_dir), 'StandardErrorPath': log_path(out_dir), 'ProcessType': 'Background',
    })


def _sh(s):
    return "'" + str(s).replace("'", "'\\''") + "'"


def cron_line(out_dir):
    return '0 %d * * %d %s >> %s 2>&1 %s' % (HOUR, WEEKDAY, ' '.join(_sh(x) for x in job_command(out_dir)), _sh(log_path(out_dir)), TAG)


def schtasks_create(out_dir):
    run = ' '.join('"%s"' % x for x in job_command(out_dir))
    return ['schtasks', '/Create', '/F', '/SC', 'WEEKLY', '/D', 'MON', '/ST', '%02d:00' % HOUR, '/TN', TASK, '/TR', run]


def _run(cmd, text_in=None):
    try:
        p = subprocess.run(cmd, input=text_in, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        return p.returncode, (p.stdout or '') + (p.stderr or '')
    except (OSError, subprocess.SubprocessError) as e:
        return 127, str(e)


def _target():
    return 'gui/%d' % os.getuid()


def _crontab_without_job():
    code, out = _run(['crontab', '-l'])
    lines = out.splitlines() if code == 0 else []
    return [ln for ln in lines if TAG not in ln]


def install(out_dir):
    """Returns (ok, what was done or why not)."""
    os.makedirs(os.path.join(out_dir, 'data'), exist_ok=True)
    if sys.platform == 'darwin':
        path = plist_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _run(['launchctl', 'bootout', _target() + '/' + LABEL])
        with open(path, 'wb') as fh:
            fh.write(plist_bytes(out_dir))
        code, msg = _run(['launchctl', 'bootstrap', _target(), path])
        if code != 0:
            code, msg = _run(['launchctl', 'load', '-w', path])
        return (code == 0, 'launchd agent %s, file %s' % (LABEL, path) if code == 0 else 'launchctl refused the agent: ' + msg.strip()[:300])
    if os.name == 'nt':
        code, msg = _run(schtasks_create(out_dir))
        return (code == 0, 'Task Scheduler task "%s"' % TASK if code == 0 else 'schtasks failed: ' + msg.strip()[:300])
    if not shutil.which('crontab'):
        return False, 'crontab is not installed on this machine. Run `recap.py snapshot` by hand every week or two, or add it to the scheduler you use.'
    lines = _crontab_without_job() + [cron_line(out_dir)]
    code, msg = _run(['crontab', '-'], '\n'.join(lines) + '\n')
    return (code == 0, 'one line in your crontab, marked "%s"' % TAG if code == 0 else 'crontab refused the line: ' + msg.strip()[:300])


def remove():
    if sys.platform == 'darwin':
        _run(['launchctl', 'bootout', _target() + '/' + LABEL])
        try:
            os.remove(plist_path())
        except OSError:
            pass
        return True, 'launchd agent %s removed' % LABEL
    if os.name == 'nt':
        code, msg = _run(['schtasks', '/Delete', '/F', '/TN', TASK])
        return (code == 0, 'Task Scheduler task removed' if code == 0 else 'schtasks: ' + msg.strip()[:300])
    if not shutil.which('crontab'):
        return True, 'no crontab here, nothing to remove'
    lines = _crontab_without_job()
    code, msg = _run(['crontab', '-'], '\n'.join(lines) + ('\n' if lines else ''))
    return (code == 0, 'crontab line removed' if code == 0 else 'crontab: ' + msg.strip()[:300])


def installed():
    """True, False, or None when it cannot be told."""
    if sys.platform == 'darwin':
        return _run(['launchctl', 'print', _target() + '/' + LABEL])[0] == 0
    if os.name == 'nt':
        return _run(['schtasks', '/Query', '/TN', TASK])[0] == 0
    if not shutil.which('crontab'):
        return None
    code, out = _run(['crontab', '-l'])
    return code == 0 and TAG in out


def describe(out_dir):
    """What `install` would set up, in words and as the exact definition."""
    when = 'every Monday at %02d:00, local time' % HOUR
    if sys.platform == 'darwin':
        return when + ', as a launchd agent of your user (%s). A run missed while the Mac sleeps happens at wake.' % plist_path(), plist_bytes(out_dir).decode('utf-8')
    if os.name == 'nt':
        return when + ', as a task in Task Scheduler named "%s".' % TASK, ' '.join(schtasks_create(out_dir))
    return when + ', as one line in your crontab.', cron_line(out_dir)
