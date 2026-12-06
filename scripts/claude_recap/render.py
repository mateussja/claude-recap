"""Renders each card of the page to a 1080x1920 PNG with a headless Chromium-family browser."""
import html
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor


# Set after a first attempt gives no answer on Linux. The page loaded is the local file this tool wrote.
_NO_SANDBOX = False


def _base_args(browser, profile):
    args = [browser, '--headless', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1', '--window-size=1080,1920',
            '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--user-data-dir=' + profile,
            '--virtual-time-budget=8000']
    if _NO_SANDBOX or (hasattr(os, 'geteuid') and os.geteuid() == 0):
        args.append('--no-sandbox')              # needed as root and on Linux systems that block user namespaces
    return args


def _png_size(path):
    try:
        with open(path, 'rb') as fh:
            head = fh.read(24)
        if head[:8] != b'\x89PNG\r\n\x1a\n':
            return None
        return struct.unpack('>II', head[16:24])
    except (OSError, struct.error):
        return None


def probe(browser, index_path):
    """Loads the page in check mode. Returns {'fonts': bool, 'overflow': [card ids]} or None when the browser gave no answer."""
    global _NO_SANDBOX
    res = _probe(browser, index_path)
    if res is None and sys.platform.startswith('linux') and not _NO_SANDBOX:
        _NO_SANDBOX = True
        res = _probe(browser, index_path)
    return res


def _probe(browser, index_path):
    profile = tempfile.mkdtemp(prefix='claude-recap-')
    try:
        url = pathlib.Path(index_path).resolve().as_uri() + '?export=1&probe=1'
        r = subprocess.run(_base_args(browser, profile) + ['--dump-dom', url], capture_output=True, timeout=120)
        m = re.search(r'data-probe="([^"]*)"', r.stdout.decode('utf-8', 'replace'))
        return json.loads(html.unescape(m.group(1))) if m else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def render(browser, index_path, files, stories_dir=None, workers=4, log=None):
    """Writes site/cards/<file> for every card. Returns (written paths, problems)."""
    log = log or (lambda *_a: None)
    index = pathlib.Path(index_path).resolve()
    cards = index.parent / 'cards'
    cards.mkdir(parents=True, exist_ok=True)
    for old in cards.glob('*.png'):
        old.unlink()
    problems = []

    def one(item):
        i, name = item
        out = cards / name
        profile = tempfile.mkdtemp(prefix='claude-recap-')
        try:
            cmd = _base_args(browser, profile) + ['--screenshot=' + str(out), index.as_uri() + '?export=%d' % (i + 1)]
            subprocess.run(cmd, capture_output=True, timeout=180)
        except (OSError, subprocess.SubprocessError) as e:
            return name, 'browser error: %s' % e
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        size = _png_size(str(out))
        if size is None:
            return name, 'no image written'
        if tuple(size) != (1080, 1920):
            return name, 'image is %dx%d, expected 1080x1920' % tuple(size)
        return name, None

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for name, err in pool.map(one, list(enumerate(files))):
            if err:
                problems.append('%s: %s' % (name, err))
            else:
                log('  image: ' + name)
    written = [str(cards / n) for n in files if (cards / n).is_file()]
    if stories_dir:
        os.makedirs(stories_dir, exist_ok=True)
        for old in pathlib.Path(stories_dir).glob('*.png'):
            old.unlink()
        for p in written:
            shutil.copy(p, stories_dir)
    return written, problems


def contact_sheets(browser, index_path, files, out_dir, per_sheet=5):
    """Writes sheet-N.png files with the cards side by side, for a quick look at everything at once."""
    index = pathlib.Path(index_path).resolve()
    os.makedirs(out_dir, exist_ok=True)
    for old in pathlib.Path(out_dir).glob('sheet-*.png'):
        old.unlink()
    out = []
    tw, th, gap = 432, 768, 16
    for n, i in enumerate(range(0, len(files), per_sheet), 1):
        group = files[i:i + per_sheet]
        page = index.parent / '_sheet.html'
        imgs = ''.join('<img src="cards/%s" width="%d" height="%d">' % (html.escape(f), tw, th) for f in group)
        page.write_text('<!DOCTYPE html><meta charset="utf-8"><body style="margin:0;background:#0C0C0B;display:flex;gap:%dpx;padding:%dpx">%s' % (gap, gap, imgs), encoding='utf-8')
        target = os.path.join(out_dir, 'sheet-%d.png' % n)
        profile = tempfile.mkdtemp(prefix='claude-recap-')
        try:
            w = len(group) * tw + (len(group) + 1) * gap
            args = [a for a in _base_args(browser, profile) if not a.startswith('--window-size')]
            subprocess.run(args + ['--window-size=%d,%d' % (w, th + 2 * gap), '--screenshot=' + target, page.as_uri()], capture_output=True, timeout=120)
            if os.path.isfile(target):
                out.append(target)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            shutil.rmtree(profile, ignore_errors=True)
            try:
                page.unlink()
            except OSError:
                pass
    return out
